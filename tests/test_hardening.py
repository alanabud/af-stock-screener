"""Offline tests: config/UA validation, token bucket, retry/backoff, cache (atomic + stale-on-error), fault isolation,
data contract, and an end-to-end run against recorded SEC fixtures. No network access."""
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
import digest  # noqa: E402
import edgar  # noqa: E402
import screener  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")
UA = "Alam Fernandez Stock Screener ops@example.com"


class FakeClock:
    def __init__(self):
        self.t = 0.0
        self.slept = []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


def http_error(code, retry_after=None):
    hdrs = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError("u", code, "err", hdrs, io.BytesIO(b""))


class Opener:
    """Scripted opener: list of responses (dict -> JSON body, Exception -> raised). Records UA headers."""

    def __init__(self, script):
        self.script, self.calls = list(script), []

    def __call__(self, req, timeout):
        self.calls.append(req.get_header("User-agent"))
        r = self.script.pop(0)
        if isinstance(r, Exception):
            raise r
        return 200, json.dumps(r).encode()


def settings(tmp, **kw):
    s = config.Settings(user_agent=UA, rate_per_sec=10, max_retries=3, backoff_base_s=1, backoff_max_s=8,
                        cache_dir=os.path.join(tmp, "cache"), output_dir=os.path.join(tmp, "out"),
                        log_dir=os.path.join(tmp, "logs"), state_dir=os.path.join(tmp, "state"), tickers=["AAPL"])
    for k, v in kw.items():
        setattr(s, k, v)
    return s


class ConfigTests(unittest.TestCase):
    def test_ua_validation(self):
        self.assertEqual(config.validate_user_agent(UA), UA)
        for bad in ["", "python-urllib/3.13", "Alam Fernandez", "nobody@"]:
            with self.assertRaises(config.ConfigError):
                config.validate_user_agent(bad)

    def test_env_overrides(self):
        s = config.load(env={"SCREENER_WATCHLIST": "aapl, msft", "SCREENER_SEC_RATE_PER_SEC": "3",
                             "SCREENER_OUTPUT_DIR": "/tmp/x"})
        self.assertEqual((s.tickers, s.rate_per_sec, s.output_dir), (["AAPL", "MSFT"], 3.0, "/tmp/x"))
        self.assertEqual(s.legacy_cik["XOM"], "0000034088")

    def test_rate_cap_and_bad_ua_rejected(self):
        with self.assertRaises(config.ConfigError):
            config.load(env={"SCREENER_SEC_RATE_PER_SEC": "11"})
        with self.assertRaises(config.ConfigError):
            config.load(env={"SCREENER_SEC_USER_AGENT": "curl/8"})

    def test_no_demo_wording(self):
        root = os.path.dirname(FIX)
        for name in ["settings.toml", "docs/HOSTING.md", "pyproject.toml", "dashboard_template.html", "README.md", "run.py", "edgar.py", ".env.example"]:
            self.assertNotIn("demo", Path(root, name).read_text(encoding="utf-8").lower(), name)


class TokenBucketTests(unittest.TestCase):
    def test_rate_limited(self):
        c = FakeClock()
        b = edgar.TokenBucket(5, clock=c, sleep=c.sleep)
        for _ in range(25):
            b.acquire()
        self.assertGreaterEqual(c.t, 3.99)  # 5 burst + 20 more at 5/s = 4s

    def test_rejects_over_sec_limit(self):
        with self.assertRaises(ValueError):
            edgar.TokenBucket(11)


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.c = FakeClock()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def client(self, script, **kw):
        op = Opener(script)
        cl = edgar.Client(settings(self.tmp, **kw), opener=op, sleep=self.c.sleep,
                          bucket=edgar.TokenBucket(10, clock=self.c, sleep=self.c.sleep))
        return cl, op

    def test_backoff_jitter_bounds(self):
        for a in range(6):
            lo, hi = edgar.backoff_delay(a, 1, 30, rand=lambda: 0), edgar.backoff_delay(a, 1, 30, rand=lambda: 1)
            self.assertAlmostEqual(lo, min(30, 2 ** a) / 2)
            self.assertAlmostEqual(hi, min(30, 2 ** a))
        self.assertEqual(edgar.backoff_delay(0, 1, 30, "7"), 7.0)

    def test_429_503_retried_then_success_and_ua_sent(self):
        cl, op = self.client([http_error(429, "2"), http_error(503), {"ok": 1}])
        self.assertEqual(cl.get_json("https://data.sec.gov/x"), {"ok": 1})
        self.assertEqual(cl.stats["retries"], 2)
        self.assertIn(2.0, self.c.slept)
        self.assertEqual(set(op.calls), {UA})

    def test_retry_limit(self):
        cl, op = self.client([http_error(503)] * 10)
        with self.assertRaises(edgar.FetchError):
            cl.get_json("https://data.sec.gov/x")
        self.assertEqual(len(op.calls), 4)  # 1 + max_retries(3)

    def test_404_not_retried(self):
        cl, op = self.client([http_error(404), {"x": 1}])
        with self.assertRaises(edgar.FetchError):
            cl.get_json("https://data.sec.gov/x")
        self.assertEqual(len(op.calls), 1)

    def test_cache_atomic_fresh_and_stale_on_error(self):
        cl, op = self.client([{"v": 1}, http_error(503), http_error(503), http_error(503), http_error(503)])
        self.assertEqual(cl.cached("x.json", "https://data.sec.gov/x", 1), {"v": 1})
        self.assertEqual(cl.cached("x.json", "https://data.sec.gov/x", 1), {"v": 1})  # fresh hit, no request
        self.assertEqual(len(op.calls), 1)
        self.assertFalse([f for f in os.listdir(cl.cache_dir) if f.startswith(".tmp")])
        p = os.path.join(cl.cache_dir, "x.json")
        os.utime(p, (time.time() - 7200, time.time() - 7200))  # expire
        self.assertEqual(cl.cached("x.json", "https://data.sec.gov/x", 1), {"v": 1})  # all retries fail -> stale served
        self.assertEqual(cl.stats["stale_served"], 1)

    def test_stale_flag_on_row(self):
        tmp = self.tmp
        s = settings(tmp, tickers=["AAPL"])

        class StaleClient(FixtureClient):
            def companyfacts(self, cik):
                self.stats["stale_served"] += 1  # simulate refresh failure served from cache
                return super().companyfacts(cik)

        row = screener.build(StaleClient(s), s)[0]
        self.assertEqual(row["status"], "ok")
        self.assertTrue(row["stale"])

    def test_error_without_cache_raises(self):
        cl, _ = self.client([urllib.error.URLError("down")] * 4)
        with self.assertRaises(edgar.FetchError):
            cl.cached("y.json", "https://data.sec.gov/y", 1)


class FixtureClient(edgar.Client):
    """Serves recorded SEC JSON from fixtures/; anything else is a 404-like failure."""

    def cached(self, name, url, ttl_h):
        p = os.path.join(FIX, name)
        if not os.path.exists(p):
            raise edgar.FetchError(f"HTTP 404 for {url}")
        return json.loads(Path(p).read_text(encoding="utf-8"))


class EndToEndOffline(unittest.TestCase):
    def test_refresh_fault_isolated_and_contract(self):
        tmp = tempfile.mkdtemp()
        try:
            s = settings(tmp, tickers=["AAPL", "XOM", "ZZZZ"], legacy_cik={"XOM": "0000034088"})
            cl = FixtureClient(s)
            c = screener.run(cl, s)
            by = {r["ticker"]: r for r in c["companies"]}
            self.assertEqual(by["AAPL"]["status"], "ok")
            self.assertAlmostEqual(by["AAPL"]["revenue"] / 1e9, 416.161, places=2)  # FY2025 10-K
            self.assertEqual(by["AAPL"]["eps_diluted"], 7.46)
            self.assertEqual(by["XOM"]["status"], "error")  # no fixture -> isolated failure
            self.assertIn("not found", by["ZZZZ"]["error"])
            data = json.loads(Path(s.output_dir, "data.json").read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], "1.2")
            self.assertEqual(set(data["companies"][0]), set(screener.CONTRACT_FIELDS))
            self.assertTrue(all("period_end" in p and "value" in p for p in by["AAPL"]["series"]["annual_revenue"]))
            with open(os.path.join(s.output_dir, "dashboard.html")) as fh:
                h = fh.read()
            for must in ("Not investment advice", "SEC EDGAR", "tabular-nums", "assets/Inter-subset.woff",
                         'id="chips"', "viewport-fit=cover", "safe-area-inset-bottom", "prefers-reduced-motion",
                         '"display_name": "Apple"'):
                self.assertIn(must, h)
            for banned in ("__DATA__", "__GENERATED__", "fonts.googleapis", "demo", "#4F46E5", 'class="notice"'):
                self.assertNotIn(banned, h)
            self.assertTrue(os.path.exists(os.path.join(s.output_dir, "assets", "Inter-subset.woff")))
            self.assertFalse(os.path.exists(os.path.join(s.output_dir, "dashboard-dark.html")))
            self.assertFalse(by["AAPL"]["stale"])
            self.assertTrue(by["AAPL"]["filings"] and by["AAPL"]["filings"][0]["url"].startswith("https://www.sec.gov/"))
            n, path = digest.run(cl, s, days=3650)
            self.assertGreater(n, 0)
            self.assertIn("Could not check", Path(path).read_text(encoding="utf-8"))
            n2, _ = digest.run(cl, s, days=3650)
            self.assertEqual(n2, 0)  # seen-state
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
