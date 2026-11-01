"""Universe build: top-N SEC filers (company_tickers.json order, which SEC sorts by size) -> compact static shards.

out/universe/
  tickers.json   every SEC ticker: [[ticker, name, cik10, covered(0/1)], ...]  (typeahead over ALL filers)
  index.json     one compact row per covered company (screening/sorting/filtering/CSV)
  c/<TICKER>.json  per-company detail shard (multi-year series, ratios, filings) loaded on demand
"""
from __future__ import annotations

import datetime
import json
import logging
import os
import re

import metrics
from config import Settings
from edgar import Client
from logutil import ctx
from names import display_name

log = logging.getLogger("screener.universe")
SCHEMA = "2.0"
SAFE = re.compile(r"^[A-Z0-9.\-]{1,10}$")


def _r(v, nd=2):
    return None if v is None else round(v, nd)


def series(facts, tags, unit="USD", n=10):
    _, s = metrics.annual(facts, tags, unit)
    return [[e, s[e]] for e in sorted(s)[-n:]]


def detail(facts):
    m = metrics.compute(facts)
    if m is None:
        return None
    rev = series(facts, metrics.REV_TAGS)
    ni = series(facts, metrics.NI_TAGS)
    opi = series(facts, metrics.OPI_TAGS)
    cfo = dict(series(facts, metrics.CFO_TAGS))
    cap = dict(series(facts, metrics.CAPEX_TAGS))
    eps = series(facts, metrics.EPS_TAGS, "USD/shares")
    fcf = [[e, cfo[e] - cap[e]] for e in sorted(cfo) if e in cap]
    _, assets = metrics.instant(facts, ["Assets"])
    _, cash = metrics.instant(facts, ["CashAndCashEquivalentsAtCarryingValue"])
    _, eq = metrics.instant(facts, metrics.EQ_TAGS)
    _, debt = metrics.instant(facts, metrics.DEBT_TAGS)
    revs = [v for _, v in rev]
    cagr = None
    if len(revs) >= 4 and revs[-4] and revs[-4] > 0 and revs[-1] > 0:
        cagr = ((revs[-1] / revs[-4]) ** (1 / 3) - 1) * 100
    ratios = {
        "roe": metrics.pct(m["net_income"], eq) if eq and eq > 0 else None,
        "roa": metrics.pct(m["net_income"], assets),
        "fcf_margin": metrics.pct(m["fcf"], m["revenue"]),
        "rev_cagr3": cagr,
        "assets": assets, "cash": cash, "equity": eq, "debt": debt,
    }
    return m, {"revenue": rev, "net_income": ni, "op_income": opi, "fcf": fcf, "eps": eps,
               "q_revenue": [[x["period_end"], x["value"]] for x in m["series_q"]]}, ratios


def filings(client, cik, n=8):
    try:
        r = client.submissions(cik)
    except Exception:  # noqa: BLE001
        return [], None, None
    rec, out = r["filings"]["recent"], []
    for i, form in enumerate(rec["form"]):
        if form in ("10-K", "10-Q", "8-K", "20-F", "40-F", "6-K"):
            acc = rec["accessionNumber"][i]
            out.append([form, rec["filingDate"][i],
                        f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{rec['primaryDocument'][i]}"])
            if len(out) == n:
                break
    return out, r.get("sicDescription") or None, (r.get("exchanges") or [None])[0]


def pick_universe(raw: dict, n: int, extra: list[str]) -> list[tuple[str, str, str]]:
    seen, out = set(), []
    rows = [(v["ticker"].upper(), str(v["cik_str"]).zfill(10), v["title"]) for v in raw.values()]
    byt = {t: (t, c, nm) for t, c, nm in rows}
    for t in extra:
        if t in byt and byt[t][1] not in seen:
            seen.add(byt[t][1]); out.append(byt[t])
    for t, c, nm in rows:
        if len(out) >= n:
            break
        if c in seen or not SAFE.match(t):
            continue
        seen.add(c); out.append((t, c, nm))
    return out


def build(client: Client, s: Settings, outdir: str, n: int = 500) -> dict:
    raw = client.cached("company_tickers.json", "https://www.sec.gov/files/company_tickers.json", s.ttl_tickers_h)
    uni = pick_universe(raw, n, s.tickers)
    os.makedirs(os.path.join(outdir, "c"), exist_ok=True)
    index, ok, failed = [], set(), []
    for t, cik, name in uni:
        try:
            used, facts = client.facts_with_fallback(t, cik, metrics.has_10k)
            d = detail(facts)
            if d is None:
                raise ValueError("no annual revenue in 10-K XBRL data")
            m, ser, rat = d
            fl, sector, exch = filings(client, used)
            mc = None
            row = {"t": t, "n": display_name(t, name), "cik": cik, "sec": sector, "x": exch,
                   "fy": m["fy_end"], "rev": m["revenue"], "ni": m["net_income"], "mg": _r(m["margin"]),
                   "om": _r(m["op_margin"]), "g": _r(m["rev_yoy"]), "eps": m["eps_diluted"], "fcf": m["fcf"],
                   "de": _r(m["de"]), "ttm": m["ttm_revenue"], "roe": _r(rat["roe"]), "cagr": _r(rat["rev_cagr3"]),
                   "fm": _r(rat["fcf_margin"])}
            del mc
            shard = {"schema": SCHEMA, **row, "legal": name, "cik_used": used, "rev_tag": m["rev_tag"],
                     "ttm_end": m["ttm_end"], "ttm_ni": m["ttm_net_income"], "last_q_end": m["last_q_end"],
                     "last_q_rev": m["last_q_rev"], "shares": m["shares"], "ratios": {k: _r(v) if k in ("roe", "roa", "fcf_margin", "rev_cagr3") else v for k, v in rat.items()},
                     "series": ser, "filings": fl}
            with open(os.path.join(outdir, "c", f"{t}.json"), "w", encoding="utf-8") as f:
                json.dump(shard, f, separators=(",", ":"))
            index.append(row); ok.add(t)
        except Exception as e:  # noqa: BLE001
            failed.append(t)
            log.warning("universe ticker failed", extra=ctx(ticker=t, error=str(e)[:160]))
    gen = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    allt = sorted({(v["ticker"].upper(), v["title"], str(v["cik_str"]).zfill(10)) for v in raw.values()})
    with open(os.path.join(outdir, "tickers.json"), "w", encoding="utf-8") as f:
        json.dump([[t, nm, c, 1 if t in ok else 0] for t, nm, c in allt], f, separators=(",", ":"))
    meta = {"schema": SCHEMA, "generated_at": gen, "covered": len(index), "attempted": len(uni),
            "filers": len(allt), "source": "SEC EDGAR XBRL companyfacts + submissions",
            "disclaimer": "Not investment advice. Figures as reported in SEC filings.", "companies": index}
    with open(os.path.join(outdir, "index.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, separators=(",", ":"))
    log.info("universe built", extra=ctx(covered=len(index), failed=len(failed)))
    print(f"universe: {len(index)}/{len(uni)} ok; failed={failed[:20]}")
    return meta
