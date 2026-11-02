"""All-US-filer build from SEC bulk archives (companyfacts.zip + submissions.zip) -> compact static data.

out/u/
  meta.json      generated_at, source freshness, coverage counts, metric dictionary
  tickers.json   every SEC ticker: [[ticker, name, cik, covered]]
  index.json     columnar: {"cols": [...], "rows": [[cik, ticker, name, sector, exch, fy, filed, ...45 metrics]]}
  c/<CIK>.json   company page shard (15y series with source accession numbers, filings, ratios)
"""
from __future__ import annotations

import datetime
import json
import os
import sys
import time
import urllib.request
import zipfile
from multiprocessing import Pool

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import fundamentals as F  # noqa: E402
from names import clean_title, display_name  # noqa: E402

BULK = os.environ.get("SCREENER_BULK_DIR", "/workspace/sec-bulk")
import config as C  # noqa: E402
from edgar import TokenBucket  # noqa: E402

_S = C.load()                      # validated SEC fair-access User-Agent + rate from settings.toml/.env (shared with edgar.py)
UA = _S.user_agent
BUCKET = TokenBucket(min(_S.rate_per_sec, C.SEC_MAX_RPS))  # same <=10 req/s limiter as edgar.Client
URLS = {"companyfacts.zip": "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip",
        "submissions.zip": "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"}
MCOLS = list(F.METRICS)


def download(max_age_h=20):
    os.makedirs(BULK, exist_ok=True)
    for name, url in URLS.items():
        p = os.path.join(BULK, name)
        if os.path.exists(p) and time.time() - os.path.getmtime(p) < max_age_h * 3600:
            continue
        BUCKET.acquire()  # SEC fair access: every request goes through the shared token bucket
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
        with urllib.request.urlopen(req, timeout=600) as r, open(p + ".part", "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        zipfile.ZipFile(p + ".part").testzip  # noqa: B018  (open validates central directory)
        os.replace(p + ".part", p)


def _work(names):
    zf = zipfile.ZipFile(os.path.join(BULK, "companyfacts.zip"))
    out = []
    for n in names:
        try:
            facts = json.loads(zf.read(n))
            r = F.compute(facts)
            if r:
                out.append((n[3:13], facts.get("entityName", ""), r))
        except Exception:  # noqa: BLE001
            pass
    return out


def _subs(ciks):
    zf = zipfile.ZipFile(os.path.join(BULK, "submissions.zip"))
    out = {}
    for c in ciks:
        try:
            d = json.loads(zf.read(f"CIK{c}.json"))
        except KeyError:
            continue
        rec = d.get("filings", {}).get("recent", {})
        fl = []
        for i, form in enumerate(rec.get("form", [])):
            if form in ("10-K", "10-Q", "8-K", "10-K/A", "DEF 14A", "S-1"):
                fl.append([form, rec["filingDate"][i], rec["accessionNumber"][i], rec["primaryDocument"][i]])
                if len(fl) == 12:
                    break
        out[c] = {"sicc": str(d.get("sic") or ""), "sic": d.get("sicDescription") or "", "ex": (d.get("exchanges") or [""])[0] or "",
                  "tk": d.get("tickers") or [], "state": (d.get("addresses", {}).get("business", {}) or {}).get("stateOrCountry") or "",
                  "fye": d.get("fiscalYearEnd") or "", "fl": fl, "name": d.get("name", "")}
    return out


SECTORS = [("Technology", ("comput", "software", "semiconductor", "electronic", "prepackaged", "data processing", "services-computer", "telephone", "communications")),
           ("Healthcare", ("pharma", "medical", "biolog", "health", "surgical", "diagnos", "hospital")),
           ("Financials", ("bank", "insur", "finance", "credit", "securit", "invest", "real estate investment", "savings")),
           ("Energy", ("petroleum", "crude", "oil", "gas", "coal", "drilling")),
           ("Consumer", ("retail", "food", "beverage", "apparel", "restaurant", "eating", "hotel", "motor vehicle", "household", "toys", "tobacco")),
           ("Industrials", ("aircraft", "machinery", "construction", "transport", "trucking", "railroad", "air courier", "engines", "industrial")),
           ("Materials", ("chemical", "metal", "mining", "steel", "paper", "plastics", "glass")),
           ("Utilities", ("electric", "water supply", "natural gas distribution", "cogeneration")),
           ("Real estate", ("real estate", "operators of"))]


def sector(sic):
    s = sic.lower()
    for name, keys in SECTORS:
        if any(k in s for k in keys):
            return name
    return "Other" if s else ""


def suppress_gm(sic: str) -> bool:
    """Gross margin is not meaningful for banks, insurers, brokers and real-estate finance (SIC 6000-6799)."""
    return sic.isdigit() and 6000 <= int(sic) <= 6799


def not_meaningful(r):
    m = r["m"]
    m["gp"] = m["gm"] = None
    sig = r["quality"]["piotroski"]
    for s in sig:
        if s[0] == "Gross margin improved":
            s[1] = None
    known = [v for _, v in sig if v is not None]
    m["pf"] = sum(known) if len(known) >= 7 else None
    r["series"]["gp"] = []
    r["gp_src"] = "not meaningful for financial companies"


def build(outdir, procs=6, limit=None, fetch=True):
    if fetch:
        download()
    t0 = time.time()
    zf = zipfile.ZipFile(os.path.join(BULK, "companyfacts.zip"))
    names = sorted(n for n in zf.namelist() if n.startswith("CIK") and n.endswith(".json"))[:limit]
    chunks = [names[i:i + 200] for i in range(0, len(names), 200)]
    rows = []
    with Pool(procs) as p:
        for part in p.imap_unordered(_work, chunks):
            rows.extend(part)
    ciks = [c for c, _, _ in rows]
    subs = {}
    with Pool(procs) as p:
        for part in p.imap_unordered(_subs, [ciks[i:i + 300] for i in range(0, len(ciks), 300)]):
            subs.update(part)
    tick = json.load(open(os.path.join(BULK, "company_tickers.json"))) if os.path.exists(os.path.join(BULK, "company_tickers.json")) else {}
    tmap = {}
    for v in tick.values():
        tmap.setdefault(str(v["cik_str"]).zfill(10), v["ticker"].upper())
    try:
        import tomllib
        legacy = tomllib.load(open(os.path.join(ROOT, "settings.toml"), "rb")).get("watchlist", {}).get("legacy_cik", {})
        for t, c in legacy.items():
            tmap[str(c).zfill(10)] = t.upper()
    except OSError:
        pass
    os.makedirs(os.path.join(outdir, "c"), exist_ok=True)
    index, covered = [], set()
    cutoff = (datetime.date.today() - datetime.timedelta(days=550)).isoformat()
    for cik, ename, r in rows:
        sb = subs.get(cik, {})
        tk = tmap.get(cik) or (sb.get("tk") or [""])[0]
        if r["fy"] < cutoff:  # no 10-K in ~18 months: inactive/deregistered; kept searchable, not screenable
            continue
        name = sb.get("name") or ename
        if suppress_gm(sb.get("sicc", "")):
            not_meaningful(r)
        sec = sector(sb.get("sic", ""))
        rv = [v for _, v, _ in r["series"]["rev"][-6:]]
        top = max([abs(v) for v in rv] or [0]) or 1
        index.append([cik, tk, display_name(tk, name) if tk else clean_title(name), sec, sb.get("ex", ""), r["fy"], r["filed"]] + [r["m"].get(k) for k in MCOLS]
                     + [[round(v / top * 100) for v in rv]])
        covered.add(cik)
        shard = {"cik": cik, "t": tk, "n": display_name(tk, name) if tk else clean_title(name), "legal": name, "sic": sb.get("sic", ""), "sector": sec,
                 "ex": sb.get("ex", ""), "state": sb.get("state", ""), "fye": sb.get("fye", ""), "tickers": sb.get("tk", []),
                 "fy": r["fy"], "filed": r["filed"], "gp_src": r.get("gp_src"), "rev_tag": r["rev_tag"], "src": [r["src_form"], r["src_accn"]],
                 "m": r["m"], "s": r["series"], "q": r["quality"], "fl": sb.get("fl", [])}
        with open(os.path.join(outdir, "c", f"{cik}.json"), "w") as f:
            json.dump(shard, f, separators=(",", ":"))
    index.sort(key=lambda x: -(x[7] or 0))
    gen = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    src_date = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(BULK, "companyfacts.zip"))).astimezone().isoformat(timespec="seconds")
    with open(os.path.join(outdir, "index.json"), "w") as f:
        json.dump({"cols": ["cik", "t", "n", "sector", "ex", "fy", "filed"] + MCOLS + ["spark"], "rows": index}, f, separators=(",", ":"))
    allt = []
    for v in tick.values():
        c = str(v["cik_str"]).zfill(10)
        allt.append([v["ticker"].upper(), display_name(v["ticker"], v["title"]), c, 1 if c in covered else 0])
    with open(os.path.join(outdir, "tickers.json"), "w") as f:
        json.dump(allt, f, separators=(",", ":"))
    latest_filed = max((x[6] for x in index if x[6]), default=None)
    meta = {"schema": "3.0", "generated_at": gen, "source_snapshot": src_date, "latest_filing": latest_filed,
            "filers_in_bulk": len(names), "with_annual_revenue": len(rows), "screenable": len(index), "tickers": len(allt),
            "metrics": {k: {"label": v[0], "group": v[1], "unit": v[2]} for k, v in F.METRICS.items()},
            "source": "SEC EDGAR XBRL bulk data (companyfacts.zip, submissions.zip)",
            "disclaimer": "Fundamentals as reported in SEC filings. No market prices. Not investment advice."}
    with open(os.path.join(outdir, "meta.json"), "w") as f:
        json.dump(meta, f, separators=(",", ":"))
    print(f"bulk: {len(index)} screenable / {len(rows)} with revenue / {len(names)} filers in {time.time() - t0:.0f}s")
    return meta


if __name__ == "__main__":
    pos = [a for a in sys.argv[1:] if not a.startswith("--")]
    build(pos[0] if pos else os.path.join(ROOT, "out", "u"), limit=int(pos[1]) if len(pos) > 1 else None, fetch="--no-fetch" not in sys.argv)
