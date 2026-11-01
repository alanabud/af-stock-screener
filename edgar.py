"""SEC EDGAR client: fair-access User-Agent, token-bucket rate limit, retry/backoff, atomic cache, stale-on-error."""
from __future__ import annotations

import json
import logging
import os
import random
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable

from config import SEC_MAX_RPS, Settings, validate_user_agent
from logutil import ctx

log = logging.getLogger("screener.edgar")
RETRY_STATUS = {429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    pass


class TokenBucket:
    """Allows `rate` requests/second with burst `capacity`. Clock/sleep injectable for tests."""

    def __init__(self, rate: float, capacity: float | None = None, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        if not 0 < rate <= SEC_MAX_RPS:
            raise ValueError("rate must be in (0, 10]")
        self.rate, self.capacity = rate, capacity or max(1.0, rate)
        self.tokens, self.clock, self.sleep = self.capacity, clock, sleep
        self.last = clock()
        self.lock = threading.Lock()

    def acquire(self) -> None:
        with self.lock:
            while True:
                now = self.clock()
                self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
                self.last = now
                if self.tokens >= 1 - 1e-9:
                    self.tokens = max(0.0, self.tokens - 1)
                    return
                self.sleep((1 - self.tokens) / self.rate)


def backoff_delay(attempt: int, base: float, cap: float, retry_after: str | None = None,
                  rand: Callable[[], float] = random.random) -> float:
    """Exponential backoff with full jitter; honors a numeric Retry-After header."""
    if retry_after and retry_after.strip().isdigit():
        return min(cap, float(retry_after))
    return min(cap, base * (2 ** attempt)) * (0.5 + rand() / 2)


def _urlopen(req: urllib.request.Request, timeout: float):
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


class Client:
    def __init__(self, s: Settings, opener=_urlopen, sleep=time.sleep, bucket: TokenBucket | None = None):
        self.s, self.opener, self.sleep = s, opener, sleep
        self.ua = validate_user_agent(s.user_agent)
        self.bucket = bucket or TokenBucket(s.rate_per_sec, sleep=sleep)
        self.cache_dir = s.path(s.cache_dir)
        self.stats = {"requests": 0, "cache_hits": 0, "retries": 0, "stale_served": 0}

    # ---- HTTP ----
    def get_json(self, url: str):
        last = None
        for attempt in range(self.s.max_retries + 1):
            self.bucket.acquire()
            self.stats["requests"] += 1
            req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "identity",
                                                       "Accept": "application/json"})
            try:
                _, body = self.opener(req, self.s.timeout_s)
                return json.loads(body)
            except urllib.error.HTTPError as e:
                if e.code not in RETRY_STATUS:
                    raise FetchError(f"HTTP {e.code} for {url}") from e
                last, ra = e, e.headers.get("Retry-After") if e.headers else None
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last, ra = e, None
            if attempt == self.s.max_retries:
                break
            d = backoff_delay(attempt, self.s.backoff_base_s, self.s.backoff_max_s, ra)
            self.stats["retries"] += 1
            log.warning("retrying", extra=ctx(url=url, attempt=attempt + 1, delay_s=round(d, 2), error=str(last)))
            self.sleep(d)
        raise FetchError(f"gave up after {self.s.max_retries + 1} attempts: {url}: {last}")

    # ---- cache ----
    def _write_atomic(self, path: str, data) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def cached(self, name: str, url: str, ttl_h: float):
        p = os.path.join(self.cache_dir, name)
        fresh = os.path.exists(p) and time.time() - os.path.getmtime(p) < ttl_h * 3600
        if fresh:
            try:
                self.stats["cache_hits"] += 1
                with open(p, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, json.JSONDecodeError):
                log.warning("corrupt cache entry; refetching", extra=ctx(file=name))
        try:
            data = self.get_json(url)
        except FetchError as e:
            if os.path.exists(p):
                try:
                    with open(p, encoding="utf-8") as f:
                        data = json.load(f)
                    self.stats["stale_served"] += 1
                    log.warning("serving stale cache after fetch error", extra=ctx(file=name, error=str(e)))
                    return data
                except (OSError, json.JSONDecodeError):
                    pass
            raise
        self._write_atomic(p, data)
        return data

    # ---- endpoints ----
    def ticker_map(self) -> dict[str, tuple[str, str]]:
        d = self.cached("company_tickers.json", "https://www.sec.gov/files/company_tickers.json", self.s.ttl_tickers_h)
        return {v["ticker"].upper(): (str(v["cik_str"]).zfill(10), v["title"]) for v in d.values()}

    def companyfacts(self, cik: str):
        return self.cached(f"facts_{cik}.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json",
                           self.s.ttl_facts_h)

    def submissions(self, cik: str):
        return self.cached(f"subs_{cik}.json", f"https://data.sec.gov/submissions/CIK{cik}.json",
                           self.s.ttl_submissions_h)

    def facts_with_fallback(self, ticker: str, cik: str, has_history) -> tuple[str, dict]:
        """Use the legacy CIK when the mapped CIK has no 10-K history (e.g. XOM -> 34088)."""
        f, err = None, None
        try:
            f = self.companyfacts(cik)
            if has_history(f):
                return cik, f
        except FetchError as e:
            err = e
        alt = self.s.legacy_cik.get(ticker)
        if alt and alt != cik:
            g = self.companyfacts(alt)
            if has_history(g):
                return alt, g
        if f is None:
            raise FetchError(f"companyfacts unavailable for {ticker}: {err}")
        return cik, f
