"""v2 (all-filer) data pipeline, bundle, hosting config and rules: static checks. No network."""
import glob
import gzip
import hashlib
import json
import os
import re
import sys
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import fundamentals as F  # noqa: E402

U = os.path.join(ROOT, "out", "u")
DIST = os.path.join(ROOT, "dist-v2")
BULK = os.environ.get("SCREENER_BULK_DIR", "/workspace/sec-bulk")


def fact(val, start, end, filed, form="10-K", accn="0000000000-24-000001"):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form, "accn": accn}


def inst(val, end, filed, form="10-K"):
    return {"end": end, "val": val, "filed": filed, "form": form, "accn": "0000000000-24-000001"}


def facts(**tags):
    return {"facts": {"us-gaap": {k: {"units": {"USD/shares" if k.startswith("EarningsPerShare") else "shares" if k.startswith("Weighted") else "USD": v}} for k, v in tags.items()}}}


Y = [("2021-01-01", "2021-12-31", "2022-02-01"), ("2022-01-01", "2022-12-31", "2023-02-01"), ("2023-01-01", "2023-12-31", "2024-02-01"), ("2024-01-01", "2024-12-31", "2025-02-01")]
SYN = facts(
    Revenues=[fact(v, s, e, f) for v, (s, e, f) in zip([100, 110, 121, 150], Y)],
    GrossProfit=[fact(v, s, e, f) for v, (s, e, f) in zip([40, 45, 50, 66], Y)],
    OperatingIncomeLoss=[fact(v, s, e, f) for v, (s, e, f) in zip([10, 12, 14, 30], Y)],
    NetIncomeLoss=[fact(v, s, e, f) for v, (s, e, f) in zip([8, 9, 10, 20], Y)],
    NetCashProvidedByUsedInOperatingActivities=[fact(v, s, e, f) for v, (s, e, f) in zip([12, 13, 15, 30], Y)],
    PaymentsToAcquirePropertyPlantAndEquipment=[fact(v, s, e, f) for v, (s, e, f) in zip([2, 3, 3, 5], Y)],
    EarningsPerShareDiluted=[fact(v, s, e, f) for v, (s, e, f) in zip([1.0, 1.1, 1.2, 2.0], Y)],
    WeightedAverageNumberOfDilutedSharesOutstanding=[fact(v, s, e, f) for v, (s, e, f) in zip([10, 10, 10, 9], Y)],
    Assets=[inst(200, "2023-12-31", "2024-02-01"), inst(220, "2024-12-31", "2025-02-01")],
    AssetsCurrent=[inst(80, "2023-12-31", "2024-02-01"), inst(100, "2024-12-31", "2025-02-01")],
    LiabilitiesCurrent=[inst(50, "2023-12-31", "2024-02-01"), inst(50, "2024-12-31", "2025-02-01")],
    Liabilities=[inst(120, "2024-12-31", "2025-02-01")],
    LongTermDebtNoncurrent=[inst(60, "2023-12-31", "2024-02-01"), inst(50, "2024-12-31", "2025-02-01")],
    StockholdersEquity=[inst(100, "2024-12-31", "2025-02-01")],
    CashAndCashEquivalentsAtCarryingValue=[inst(30, "2024-12-31", "2025-02-01")],
    RetainedEarningsAccumulatedDeficit=[inst(70, "2024-12-31", "2025-02-01")],
)


class Fundamentals(unittest.TestCase):
    def test_metric_dictionary_has_40_plus(self):
        self.assertGreaterEqual(len(F.METRICS), 40)
        for k, (lab, grp, unit) in F.METRICS.items():
            self.assertIn(unit, {"usd", "pct", "x", "ps", "n", "yrs"}, k)
            self.assertTrue(lab and grp)

    def test_core_values(self):
        m = F.compute(SYN)["m"]
        self.assertEqual(m["rev"], 150); self.assertEqual(m["fcf"], 25)
        self.assertAlmostEqual(m["g"], (150 / 121 - 1) * 100, places=1)
        self.assertAlmostEqual(m["gm"], 44.0, places=1); self.assertAlmostEqual(m["om"], 20.0, places=1)
        self.assertAlmostEqual(m["cagr3"], ((150 / 100) ** (1 / 3) - 1) * 100, places=1)
        self.assertAlmostEqual(m["cr"], 2.0); self.assertAlmostEqual(m["de"], 0.5)
        self.assertAlmostEqual(m["roe"], 20.0); self.assertEqual(m["yrs"], 4)
        self.assertAlmostEqual(m["dil"], -10.0)

    def test_quality_scores_with_reasons(self):
        r = F.compute(SYN)
        names = [n for n, _ in r["quality"]["piotroski"]]
        self.assertEqual(len(names), 9)
        self.assertEqual(r["m"]["pf"], sum(1 for _, v in r["quality"]["piotroski"] if v))
        z = 6.56 * 50 / 220 + 3.26 * 70 / 220 + 6.72 * 30 / 220 + 1.05 * 100 / 120
        self.assertAlmostEqual(r["m"]["az"], round(z, 2), places=2)
        self.assertEqual(r["quality"]["altman"]["zone"], "Safe")
        self.assertAlmostEqual(r["m"]["accr"], (20 - 30) / 220 * 100, places=1)

    def test_restatement_latest_filed_wins(self):
        f = facts(Revenues=[fact(100, "2024-01-01", "2024-12-31", "2025-02-01"), fact(95, "2024-01-01", "2024-12-31", "2026-02-01", accn="0000000000-26-000009")])
        r = F.compute(f)
        self.assertEqual(r["m"]["rev"], 95); self.assertEqual(r["series"]["rev"][-1][2], "0000000000-26-000009")

    def test_52_53_week_duplicate_years_collapse(self):
        f = facts(Revenues=[fact(100, "2023-01-01", "2023-12-30", "2024-02-01"), fact(101, "2023-01-02", "2023-12-31", "2024-02-02"), fact(120, "2024-01-01", "2024-12-28", "2025-02-01")])
        self.assertEqual(len(F.compute(f)["series"]["rev"]), 2)

    def test_segment_only_cogs_is_not_used_for_gross_margin(self):
        f = facts(Revenues=[fact(v, s, e, fl) for v, (s, e, fl) in zip([100, 100], Y)],
                  CostOfGoodsAndServicesSold=[fact(10, s, e, fl) for (s, e, fl) in Y[:2]],
                  OperatingIncomeLoss=[fact(5, s, e, fl) for (s, e, fl) in Y[:2]])
        self.assertIsNone(F.compute(f)["m"]["gm"])  # cogs covers 10 of 95 in costs: one segment only

    def test_full_cogs_gives_derived_gross_margin(self):
        f = facts(Revenues=[fact(100, *Y[0])], CostOfRevenue=[fact(60, *Y[0])], OperatingIncomeLoss=[fact(10, *Y[0])],
                  SellingGeneralAndAdministrativeExpense=[fact(30, *Y[0])])
        r = F.compute(f); self.assertAlmostEqual(r["m"]["gm"], 40.0); self.assertEqual(r["gp_src"], "derived")

    def test_financial_sic_suppresses_gross_margin(self):
        import bulk
        self.assertTrue(bulk.suppress_gm("6324")); self.assertTrue(bulk.suppress_gm("6021")); self.assertFalse(bulk.suppress_gm("3571")); self.assertFalse(bulk.suppress_gm(""))
        r = F.compute(SYN); bulk.not_meaningful(r)
        self.assertIsNone(r["m"]["gm"]); self.assertIsNone(dict(r["quality"]["piotroski"])["Gross margin improved"])

    def test_display_names(self):
        from names import display_name
        self.assertEqual(display_name("UNH", "UNITEDHEALTH GROUP INC"), "UnitedHealth")
        self.assertEqual(display_name("ZZZ", "MCKESSON CORP"), "McKesson")
        self.assertEqual(display_name("ZZZ", "ACME HOLDINGS INC"), "Acme")

    def test_no_revenue_returns_none(self):
        self.assertIsNone(F.compute(facts(NetIncomeLoss=[fact(1, *Y[0])])))

    def test_missing_inputs_give_none_not_zero(self):
        m = F.compute(facts(Revenues=[fact(v, s, e, f) for v, (s, e, f) in zip([1, 2], Y)]))["m"]
        for k in ("fcf", "de", "roe", "gm", "pf", "az"):
            self.assertIsNone(m[k], k)


@unittest.skipUnless(os.path.isfile(os.path.join(U, "index.json")), "universe not built")
class Universe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = json.load(open(os.path.join(U, "meta.json")))
        cls.idx = json.load(open(os.path.join(U, "index.json")))
        cls.tick = json.load(open(os.path.join(U, "tickers.json")))
        cls.col = {c: i for i, c in enumerate(cls.idx["cols"])}

    def test_coverage_all_filers(self):
        self.assertGreater(self.meta["filers_in_bulk"], 15000)
        self.assertGreater(self.meta["screenable"], 3500)
        self.assertGreater(len(self.tick), 9000)
        self.assertEqual(len(self.idx["rows"]), self.meta["screenable"])

    def test_columns_match_metric_dictionary(self):
        self.assertEqual(self.idx["cols"][7:-1], list(self.meta["metrics"])); self.assertEqual(self.idx["cols"][-1], "spark")
        self.assertGreaterEqual(len(self.meta["metrics"]), 40)

    def test_rows_wellformed(self):
        seen = set()
        for r in self.idx["rows"]:
            self.assertRegex(r[0], r"^\d{10}$"); self.assertNotIn(r[0], seen); seen.add(r[0])
            self.assertRegex(r[5], r"^\d{4}-\d\d-\d\d$")
            self.assertTrue(isinstance(r[-1], list) and all(-100 <= x <= 100 for x in r[-1]))
            for v in r[7:-1]:
                self.assertTrue(v is None or isinstance(v, (int, float)))

    def test_every_row_has_a_shard_and_tickers_flag_it(self):
        cov = {t[2] for t in self.tick if t[3]}
        for r in self.idx["rows"]:
            self.assertTrue(os.path.isfile(os.path.join(U, "c", r[0] + ".json")), r[0])
        self.assertTrue(cov <= {r[0] for r in self.idx["rows"]})

    def test_shard_schema_and_source_links(self):
        d = json.load(open(os.path.join(U, "c", "0000320193.json")))
        for k in ("cik", "t", "n", "fy", "filed", "m", "s", "q", "fl", "src"):
            self.assertIn(k, d)
        self.assertGreaterEqual(len(d["s"]["rev"]), 10, "10+ years of revenue")
        for e, v, accn in d["s"]["rev"]:
            self.assertRegex(accn, r"^\d{10}-\d\d-\d{6}$")
        self.assertEqual(len(d["q"]["piotroski"]), 9)

    def test_sizes_fit_spark(self):
        total = sum(os.path.getsize(p) for p in glob.glob(os.path.join(U, "**", "*.json"), recursive=True))
        self.assertLess(total, 300e6)
        self.assertLess(max(os.path.getsize(p) for p in glob.glob(os.path.join(U, "c", "*.json"))), 64e3)
        self.assertLess(len(gzip.compress(open(os.path.join(U, "index.json"), "rb").read())), 1.5e6)

    def test_insurers_and_banks_have_no_gross_margin(self):
        rows = {r[1]: r for r in self.idx["rows"]}
        for t in ("UNH", "CI", "ELV", "JPM", "BAC"):
            if t in rows:
                self.assertIsNone(rows[t][self.col["gm"]], t)
        for t in ("AAPL", "AMZN", "WMT", "COST", "KO"):
            self.assertIsNotNone(rows[t][self.col["gm"]], t)

    def test_freshness_dates_present(self):
        for k in ("generated_at", "source_snapshot", "latest_filing"):
            self.assertTrue(self.meta.get(k), k)
        self.assertIn("No market prices", self.meta["disclaimer"])

    @unittest.skipUnless(os.path.isfile(os.path.join(BULK, "companyfacts.zip")), "bulk zip absent")
    def test_accuracy_vs_raw_sec_facts(self):
        """Independent re-read of the SEC companyfacts JSON for 5 large filers."""
        zf = zipfile.ZipFile(os.path.join(BULK, "companyfacts.zip"))
        rows = {r[0]: r for r in self.idx["rows"]}
        for cik in ("0000320193", "0000789019", "0001045810", "0000019617", "0000104169"):
            raw = json.loads(zf.read(f"CIK{cik}.json"))["facts"]["us-gaap"]
            r = rows[cik]; fy = r[self.col["fy"]]
            ni = [x for x in raw["NetIncomeLoss"]["units"]["USD"] if x["end"] == fy and x.get("form", "").startswith("10-K") and 350 <= (__import__("datetime").date.fromisoformat(x["end"]) - __import__("datetime").date.fromisoformat(x["start"])).days <= 380]
            self.assertIn(r[self.col["ni"]], {x["val"] for x in ni}, cik)
            revs = set()
            for t in F.FLOW["rev"]:
                revs |= {x["val"] for x in raw.get(t, {}).get("units", {}).get("USD", []) if x["end"] == fy and x.get("form", "").startswith("10-K") and "start" in x}
            self.assertIn(r[self.col["rev"]], revs, cik)


@unittest.skipUnless(os.path.isfile(os.path.join(DIST, "index.html")), "dist-v2 not built")
class Bundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = open(os.path.join(DIST, "index.html")).read()
        cls.fb = json.load(open(os.path.join(ROOT, "firebase.v2.json")))
        cls.hdr = {h["key"]: h["value"] for h in cls.fb["hosting"]["headers"][0]["headers"]}

    def test_no_inline_code(self):
        self.assertNotRegex(self.html, r"<script>|<style>|\sstyle=|\son[a-z]+=")

    def test_csp_strict(self):
        c = self.hdr["Content-Security-Policy"]
        self.assertNotIn("unsafe-inline", c); self.assertNotIn("unsafe-eval", c); self.assertIn("default-src 'none'", c)
        self.assertIn("frame-ancestors 'none'", c); self.assertIn("object-src 'none'", c)
        origins = set(re.findall(r"https://[^\s;]+", c))
        allowed = {"https://identitytoolkit.googleapis.com", "https://securetoken.googleapis.com", "https://firestore.googleapis.com", "https://af-stock-screener.firebaseapp.com", "https://apis.google.com"}
        self.assertTrue(origins <= allowed, origins - allowed)

    def test_security_headers(self):
        for k in ("X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy", "X-Frame-Options"):
            self.assertIn(k, self.hdr)

    def test_sw_precache_exists(self):
        sw = open(os.path.join(DIST, "sw.js")).read()
        pre = json.loads(re.search(r"const PRECACHE = (\[.*?\]);", sw).group(1))
        for u in pre:
            self.assertTrue(os.path.isfile(os.path.join(DIST, "index.html" if u == "/" else u.split("?")[0].lstrip("/"))), u)
        self.assertNotIn("cloud", " ".join(pre))

    def test_firebase_sdk_only_in_lazy_chunk(self):
        self.assertNotIn("identitytoolkit", open(os.path.join(DIST, "app.js")).read())

    def test_accounts_off_config(self):
        self.assertEqual(json.load(open(os.path.join(DIST, "firebase-config.json"))), {"enabled": False})

    def test_no_demo_or_placeholder_copy(self):
        txt = (self.html + open(os.path.join(ROOT, "web", "src", "app.js")).read()).lower()
        for w in ("lorem", "demo", "coming soon", "todo", "placeholder text", "sample data"):
            self.assertNotIn(w, txt.replace("demo-af-screener", ""), w)

    def test_deployable_is_non_cloud_v2(self):
        # replaces the build-6-frozen check (v2 is live since 2026-11-01); holds in staged daily runs too
        self.assertEqual(json.load(open(os.path.join(DIST, "firebase-config.json"))), {"enabled": False})
        cfg = json.load(open(os.path.join(ROOT, "firebase.v2.json")))["hosting"]
        self.assertEqual((cfg["public"], cfg["target"]), ("dist-v2", "screener"))


    def test_rollback_build6_untouched(self):
        # v1 build 6 (Hosting version d7a598a8812bc71e) is the rollback target; its local folder must stay byte-identical
        p = os.path.join(ROOT, "dist", "index.html")
        self.assertTrue(os.path.isfile(p), "rollback build 6 missing locally: " + p)  # missing = FAIL, never a silent pass
        self.assertEqual(hashlib.sha256(open(p, "rb").read()).hexdigest(), "c7e64e474c02131cf066a3f29671a64d4afea27a232026ad90040cd11a5d2ddc")


NOTICE = ("For informational purposes only. Not investment advice and not a recommendation to buy, sell or hold any security. "
          "Figures are taken from company filings on SEC EDGAR and may be delayed, incomplete or inaccurate. AF Strategic Technologies "
          "is not affiliated with or endorsed by the U.S. SEC. Do your own research and consult a licensed financial advisor before making investment decisions.")


class Compliance(unittest.TestCase):
    """Casey v2r3 LIVE notes: approved notice verbatim, neutral scores, no advice/alert language, SEC fair access in bulk.py."""
    SRC = open(os.path.join(ROOT, "web", "src", "app.js")).read()

    def test_notice_verbatim_in_source(self):
        self.assertIn("const NOTICE = '" + NOTICE + "';", self.SRC)

    def test_scores_have_no_good_bad_colors(self):
        self.assertNotIn("m.pf >= 7 ? 'up'", self.SRC); self.assertNotIn("az.zone === 'Safe' ? 'up'", self.SRC)
        self.assertNotIn("v ? 'up' : 'down'", self.SRC)

    def test_no_advice_alert_or_signal_language(self):
        import re as _re
        html = open(os.path.join(ROOT, "web", "src", "index.html")).read()
        txt = _re.sub(r"\b(NOTICE|ZONE_NOTE) = '[^']*'", "", self.SRC + html)  # approved legal strings only
        txt = txt.replace("a recommendation to buy, sell or hold any security", "")  # legal disclaimer phrasing itself
        txt = _re.sub(r'role="alert"', "", txt)
        for w in (r"\bbuy\b", r"\bsell\b", r"strong buy", r"\bsignals?\b", r"\balerts?\b", r"price target", r"outperform", r"undervalued",
                  r"overvalued", r"\brecommend", r"\brating\b", r"bullish", r"bearish", r"top picks?"):
            self.assertIsNone(_re.search(w, txt, _re.I), w)

    def test_bulk_uses_shared_ua_and_token_bucket(self):
        import bulk
        import config
        import edgar
        self.assertEqual(bulk.UA, config.load().user_agent); config.validate_user_agent(bulk.UA)
        self.assertIsInstance(bulk.BUCKET, edgar.TokenBucket); self.assertLessEqual(bulk.BUCKET.rate, config.SEC_MAX_RPS)
        src = open(os.path.join(ROOT, "bulk.py")).read()
        self.assertLess(src.index("BUCKET.acquire()"), src.index("urllib.request.urlopen"))
        self.assertEqual(src.count("urlopen("), 1)

    def test_bulk_download_throttled(self):
        import bulk
        calls = []
        class FakeBucket:
            def acquire(self): calls.append("acquire")
        class Resp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self, n): return b""
        def fake_open(req, timeout=0):
            calls.append(("open", req.get_header("User-agent"))); return Resp()
        import tempfile
        import unittest.mock as M
        with tempfile.TemporaryDirectory() as d, M.patch.object(bulk, "BULK", d), M.patch.object(bulk, "BUCKET", FakeBucket()), \
                M.patch("urllib.request.urlopen", fake_open), M.patch("zipfile.ZipFile"), M.patch("os.replace"):
            bulk.download()
        self.assertEqual([c if c == "acquire" else c[0] for c in calls], ["acquire", "open", "acquire", "open"])
        self.assertTrue(all(c[1] == bulk.UA for c in calls if c != "acquire"))

    def test_altman_zone_neutral_footnoted_never_ranked(self):
        Z = "Altman Z-score zone, a statistical model from filed financials, not a prediction, rating or recommendation."
        self.assertIn("const ZONE_NOTE = '" + Z + "';", self.SRC)
        self.assertIn('<button type="button" class="zone" aria-expanded="false" aria-controls="zone-tip" aria-describedby="zone-fn">', self.SRC)
        self.assertIn('<span class="zone-tip" id="zone-tip" role="tooltip" hidden>${esc(ZONE_NOTE)}</span>', self.SRC)
        self.assertNotIn("az.zone === ", self.SRC)                    # no colour/logic keyed on the zone
        self.assertEqual(self.SRC.count("az.zone"), 3)                # display + footnote guard only
        self.assertNotIn("['az', 2.6", self.SRC)                      # no preset screen keyed to the Safe threshold
        idx_path = os.path.join(ROOT, "dist-v2", "u", "index.json")
        if not os.path.isfile(idx_path):
            self.skipTest("dist-v2 universe index not built")
        idx = json.load(open(idx_path))
        self.assertFalse([c for c in idx.get("cols", []) if "zone" in c.lower()])  # zone not in the screenable/sortable index

    def test_daily_gate_requires_every_test(self):
        src = open(os.path.join(ROOT, "scripts", "daily_refresh.py")).read()
        m = re.search(r"EXPECT_PASS, EXPECT_SKIP_MAX = (\d+), (\d+)", src); self.assertEqual(m.group(2), "0")
        self.assertGreaterEqual(int(m.group(1)), 138)
        self.assertIn("sk != 0", src)


class Rules(unittest.TestCase):
    def test_rules_isolate_tenants(self):
        r = open(os.path.join(ROOT, "firestore.rules")).read()
        self.assertIn("match /{path=**} { allow read, write: if false; }", r)
        self.assertIn("tenants/$(t)/members/$(request.auth.uid)", r)
        for coll in ("watchlists", "screens", "settings"):
            self.assertRegex(r, rf"match /{coll}/\{{id\}} \{{[^}}]*isMember\(t\)", coll)
        self.assertIn("stamped(t)", r)


if __name__ == "__main__":
    unittest.main()
