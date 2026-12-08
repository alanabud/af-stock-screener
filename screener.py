"""Screener: per-ticker fundamentals (fault-isolated), data.json contract, static HTML dashboards."""
from __future__ import annotations

import datetime
import json
import logging
import os
import shutil

import metrics
from config import ROOT, Settings
from edgar import Client
from logutil import ctx
from names import display_name

log = logging.getLogger("screener.build")
SCHEMA_VERSION = "1.2"
TEMPLATE_PATH = os.path.join(ROOT, "dashboard_template.html")


def build(client: Client, s: Settings) -> list[dict]:
    """One failing ticker never breaks the run: errors are captured per row and logged."""
    try:
        tmap = client.ticker_map()
    except Exception as e:  # noqa: BLE001
        log.error("ticker map unavailable", extra=ctx(error=str(e)))
        return [{"ticker": t, "status": "error", "error": "SEC ticker list unavailable"} for t in s.tickers]
    rows = []
    for t in s.tickers:
        row = {"ticker": t}
        try:
            if t not in tmap:
                raise LookupError("ticker not found in SEC company list")
            cik, name = tmap[t]
            row.update(name=name, display_name=display_name(t, name), cik=cik)
            stale_before = client.stats["stale_served"]
            used, facts = client.facts_with_fallback(t, cik, metrics.has_10k)
            m = metrics.compute(facts)
            if m is None:
                raise ValueError("no annual revenue in 10-K XBRL data")
            row.update(m, status="ok", cik_used=used)
            row["filings"] = recent_filings(client, used)
            row["stale"] = client.stats["stale_served"] > stale_before
            if used != cik:
                row["note"] = f"Financials from legacy SEC filer {int(used)}"
            log.info("ticker ok", extra=ctx(ticker=t, cik=used))
        except Exception as e:  # noqa: BLE001
            row.update(status="error", error=str(e))
            log.error("ticker failed", extra=ctx(ticker=t, error=str(e)))
        rows.append(row)
    return rows


def recent_filings(client: Client, cik: str, n: int = 5) -> list[dict]:
    """Latest 10-K/10-Q/8-K filings with sec.gov links; failures degrade to an empty list."""
    try:
        r = client.submissions(cik)["filings"]["recent"]
    except Exception as e:  # noqa: BLE001
        log.warning("filings unavailable", extra=ctx(cik=cik, error=str(e)))
        return []
    out = []
    for i, form in enumerate(r["form"]):
        if form in ("10-K", "10-Q", "8-K"):
            acc = r["accessionNumber"][i]
            out.append({"form": form, "date": r["filingDate"][i],
                        "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/"
                               f"{r['primaryDocument'][i]}"})
            if len(out) == n:
                break
    return out


def passes(r, min_margin=None, min_growth=None, min_revenue_b=None):
    if r.get("status") != "ok":
        return False
    if min_margin is not None and (r.get("margin") is None or r["margin"] < min_margin):
        return False
    if min_growth is not None and (r.get("rev_yoy") is None or r["rev_yoy"] < min_growth):
        return False
    if min_revenue_b is not None and (r.get("revenue") is None or r["revenue"] < min_revenue_b * 1e9):
        return False
    return True


CONTRACT_FIELDS = ["ticker", "name", "display_name", "cik", "cik_used", "status", "error", "note", "fy_end", "rev_tag",
                   "revenue", "net_income", "margin", "op_margin", "rev_yoy", "eps_diluted", "fcf", "de", "ttm_end",
                   "ttm_revenue", "ttm_net_income", "last_q_end", "last_q_rev", "shares", "stale", "filings", "series"]


def to_contract(rows: list[dict], generated: str) -> dict:
    """Stable, front-end-agnostic data contract (see docs/DATA_CONTRACT.md)."""
    out = []
    for r in rows:
        r = dict(r)
        r["series"] = {"annual_revenue": r.pop("series_annual", []), "quarterly_revenue": r.pop("series_q", [])}
        out.append({k: r.get(k) for k in CONTRACT_FIELDS})
    return {"schema_version": SCHEMA_VERSION, "product": "Alam Fernandez Stock Screener", "generated_at": generated,
            "source": "SEC EDGAR (data.sec.gov XBRL companyfacts, submissions)",
            "disclaimer": "Not investment advice. Figures as reported in SEC filings.",
            "units": {"money": "USD", "percent": "percent", "eps": "USD/share", "shares": "shares"},
            "companies": out}


def render(contract: dict, path: str) -> None:
    view = contract["companies"]
    gen = datetime.datetime.fromisoformat(contract["generated_at"])
    with open(TEMPLATE_PATH, encoding="utf-8") as fh:
        tpl = fh.read()
    doc = (tpl
           .replace("__DATA__", json.dumps(view).replace("</", "<\\/"))
           .replace("__GENERATED__", gen.strftime("%b %-d, %Y %-I:%M %p ET")))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(doc)
    os.replace(tmp, path)


def write_json_atomic(obj, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, path)


def run(client: Client, s: Settings) -> dict:
    rows = build(client, s)
    contract = to_contract(rows, datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    out = s.path(s.output_dir)
    write_json_atomic(contract, os.path.join(out, "data.json"))
    render(contract, os.path.join(out, "dashboard.html"))
    os.makedirs(os.path.join(out, "assets"), exist_ok=True)
    font = "Inter-subset.woff"
    shutil.copyfile(os.path.join(ROOT, "assets", font), os.path.join(out, "assets", font))
    return contract
