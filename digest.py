"""Filing digest: watchlist filings new since the last run, as markdown (fault-isolated per ticker)."""
from __future__ import annotations

import datetime
import json
import logging
import os

from config import Settings
from edgar import Client
from logutil import ctx

log = logging.getLogger("screener.digest")
ITEM_LABELS = {
    "1.01": "Material agreement", "1.02": "Agreement terminated", "1.05": "Cybersecurity incident",
    "2.01": "Acquisition/disposition completed", "2.02": "Results of operations",
    "2.03": "New financial obligation", "2.05": "Exit/restructuring costs", "2.06": "Material impairment",
    "3.01": "Listing notice", "3.02": "Unregistered equity sale", "3.03": "Holder rights modified",
    "4.01": "Auditor change", "4.02": "Non-reliance on prior financials", "5.01": "Change in control",
    "5.02": "Director/officer change", "5.03": "Bylaws/charter amendment", "5.07": "Shareholder vote results",
    "7.01": "Reg FD disclosure", "8.01": "Other events", "9.01": "Financial statements/exhibits"}


def label_items(items: str) -> str:
    return ", ".join(f"{i} {ITEM_LABELS.get(i, '')}".strip() for i in items.split(",") if i) if items else ""


def recent(subs, since, forms):
    r = subs["filings"]["recent"]
    out = []
    for i, form in enumerate(r["form"]):
        if form in forms and r["filingDate"][i] >= since:
            acc = r["accessionNumber"][i]
            url = (f"https://www.sec.gov/Archives/edgar/data/{int(subs['cik'])}/"
                   f"{acc.replace('-', '')}/{r['primaryDocument'][i]}")
            out.append({"accn": acc, "date": r["filingDate"][i], "form": form,
                        "items": r.get("items", [""] * len(r["form"]))[i], "url": url})
    return out


def load_seen(path):
    try:
        with open(path, encoding="utf-8") as f:
            return set(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_seen(seen, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(sorted(seen), f)
    os.replace(tmp, path)


def only_new(filings, seen):
    return [f for f in filings if f["accn"] not in seen]


def run(client: Client, s: Settings, days: int | None = None, show_all=False, dry_run=False) -> tuple[int, str]:
    days = days or s.digest_days
    state = os.path.join(s.path(s.state_dir), "seen.json")
    since = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    prior = load_seen(state)
    seen = set() if show_all else prior
    now = datetime.datetime.now()
    lines = [f"# Alam Fernandez Stock Screener · Filing digest · {now:%Y-%m-%d %H:%M} ET", "",
             f"_New since last run (window: last {days} days). Forms: {', '.join(s.digest_forms)}. "
             "Not investment advice. Data from SEC EDGAR._", ""]
    total, errors, new_seen = 0, [], set(prior)
    try:
        tmap = client.ticker_map()
    except Exception as e:  # noqa: BLE001
        tmap, errors = {}, [f"SEC ticker list unavailable: {e}"]
    for t in s.tickers if tmap else []:
        try:
            if t not in tmap:
                raise LookupError("ticker not found in SEC company list")
            cik, name = tmap[t]
            fs = recent(client.submissions(cik), since, set(s.digest_forms))
            alt = s.legacy_cik.get(t)
            if alt:
                fs += recent(client.submissions(alt), since, set(s.digest_forms))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{t}: {e}")
            log.error("digest ticker failed", extra=ctx(ticker=t, error=str(e)))
            continue
        fs = sorted(only_new(fs, seen), key=lambda x: x["date"], reverse=True)
        total += len(fs)
        new_seen |= {f["accn"] for f in fs}
        if not fs:
            continue
        lines.append(f"## {t} · {name} ({len(fs)} new)")
        for f in fs:
            it = label_items(f["items"])
            lines.append(f"- {f['date']} **{f['form']}**{' · ' + it if it else ''} · [filing]({f['url']})")
        lines.append("")
    if total == 0:
        lines.append("No new filings since the last run.")
    if errors:
        lines += ["", "### Could not check", *[f"- {e}" for e in errors]]
    path = os.path.join(s.path(s.output_dir), f"digest-{now:%Y-%m-%d-%H%M}.md")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    if not dry_run:
        save_seen(new_seen, state)
    log.info("digest written", extra=ctx(new=total, errors=len(errors), path=path))
    return total, path
