"""Configuration: settings.toml + optional .env file + SCREENER_* environment overrides."""
from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.abspath(__file__))
UA_RE = re.compile(r"^\S.*\s[\w.+-]+@[\w-]+\.[\w.-]+$")
SEC_MAX_RPS = 10.0


class ConfigError(ValueError):
    pass


@dataclass
class Settings:
    user_agent: str
    rate_per_sec: float = 5.0
    max_retries: int = 5
    backoff_base_s: float = 1.0
    backoff_max_s: float = 60.0
    timeout_s: float = 30.0
    cache_dir: str = "cache"
    ttl_facts_h: float = 24
    ttl_submissions_h: float = 6
    ttl_tickers_h: float = 168
    output_dir: str = "out"
    log_dir: str = "logs"
    log_level: str = "INFO"
    state_dir: str = "state"
    tickers: list[str] = field(default_factory=list)
    legacy_cik: dict[str, str] = field(default_factory=dict)
    digest_days: int = 7
    digest_forms: list[str] = field(default_factory=lambda: ["8-K", "10-Q", "10-K", "4"])

    def path(self, p: str) -> str:
        return p if os.path.isabs(p) else os.path.join(ROOT, p)


def validate_user_agent(ua: str) -> str:
    """SEC fair access requires a descriptive UA with a contact email (e.g. 'Org Name admin@org.com')."""
    if not ua or not UA_RE.match(ua.strip()):
        raise ConfigError(f"Invalid SEC User-Agent {ua!r}: must be '<organization/app> <contact email>'")
    return ua.strip()


def _load_dotenv(path: str) -> dict[str, str]:
    env: dict[str, str] = {}
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def load(path: str | None = None, env: dict[str, str] | None = None) -> Settings:
    with open(path or os.path.join(ROOT, "settings.toml"), "rb") as f:
        t = tomllib.load(f)
    e = {**_load_dotenv(os.path.join(ROOT, ".env")), **(os.environ if env is None else env)}
    sec, cache, out, wl, dg = (t.get(k, {}) for k in ("sec", "cache", "output", "watchlist", "digest"))

    def g(key, default, cast=str):
        v = e.get("SCREENER_" + key)
        return cast(v) if v not in (None, "") else default

    s = Settings(
        user_agent=g("SEC_USER_AGENT", sec.get("user_agent", "")),
        rate_per_sec=g("SEC_RATE_PER_SEC", float(sec.get("rate_per_sec", 5)), float),
        max_retries=g("SEC_MAX_RETRIES", int(sec.get("max_retries", 5)), int),
        backoff_base_s=float(sec.get("backoff_base_s", 1.0)),
        backoff_max_s=float(sec.get("backoff_max_s", 60.0)),
        timeout_s=float(sec.get("timeout_s", 30)),
        cache_dir=g("CACHE_DIR", cache.get("dir", "cache")),
        ttl_facts_h=float(cache.get("ttl_facts_h", 24)),
        ttl_submissions_h=float(cache.get("ttl_submissions_h", 6)),
        ttl_tickers_h=float(cache.get("ttl_tickers_h", 168)),
        output_dir=g("OUTPUT_DIR", out.get("dir", "out")),
        log_dir=g("LOG_DIR", out.get("log_dir", "logs")),
        log_level=g("LOG_LEVEL", out.get("log_level", "INFO")).upper(),
        tickers=[x.strip().upper() for x in g("WATCHLIST", ",".join(wl.get("tickers", []))).split(",") if x.strip()],
        legacy_cik={k.upper(): str(v).zfill(10) for k, v in wl.get("legacy_cik", {}).items()},
        digest_days=g("DIGEST_DAYS", int(dg.get("days", 7)), int),
        digest_forms=list(dg.get("forms", ["8-K", "10-Q", "10-K", "4"])),
    )
    validate_user_agent(s.user_agent)
    if not 0 < s.rate_per_sec <= SEC_MAX_RPS:
        raise ConfigError(f"rate_per_sec must be in (0, {SEC_MAX_RPS}]")
    if not s.tickers:
        raise ConfigError("watchlist is empty")
    return s
