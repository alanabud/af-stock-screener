"""Pure metric extraction from SEC companyfacts JSON (no network)."""
# ruff: noqa: E501
import datetime

D = datetime.date.fromisoformat
# Bank net revenue first so JPM-style filers use "total net revenue" when it is current.
REV_TAGS = ["RevenuesNetOfInterestExpense", "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]
NI_TAGS = ["NetIncomeLoss", "ProfitLoss"]
OPI_TAGS = ["OperatingIncomeLoss"]
CFO_TAGS = ["NetCashProvidedByUsedInOperatingActivities"]
CAPEX_TAGS = ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"]
EPS_TAGS = ["EarningsPerShareDiluted"]
DEBT_TAGS = ["LongTermDebt", "LongTermDebtNoncurrent"]
EQ_TAGS = ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]

def _pts(facts, tag, unit):
    return facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get(unit, [])

def _days(x): return (D(x["end"]) - D(x["start"])).days

def durations(facts, tag, unit, lo, hi):
    s = {}
    for x in _pts(facts, tag, unit):
        if "start" in x and lo <= _days(x) <= hi and x.get("form") in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
            s[(x["start"], x["end"])] = x["val"]  # later filings overwrite earlier (restatements)
    return s

def pick(facts, tags, unit="USD", lo=350, hi=380):
    """First tag in priority order whose latest period is the most recent across tags. Returns (tag, {(start,end):val})."""
    found = [(t, durations(facts, t, unit, lo, hi)) for t in tags]
    found = [(t, s) for t, s in found if s]
    if not found: return None, {}
    latest = max(max(e for _, e in s) for _, s in found)
    for t, s in found:
        if max(e for _, e in s) == latest: return t, s

def merged_durations(facts, tags, unit="USD", lo=350, hi=380):
    """Primary tag (see pick) plus periods it lacks filled from the other tags, matched by period end."""
    tag, primary = pick(facts, tags, unit, lo, hi)
    if not tag:
        return None, {}
    out = dict(primary)
    have = {e for _, e in out}
    for t in tags:
        if t == tag:
            continue
        for (st, e), v in durations(facts, t, unit, lo, hi).items():
            if e not in have:
                out[(st, e)] = v
                have.add(e)
    return tag, out


def annual(facts, tags, unit="USD"):
    t, s = merged_durations(facts, tags, unit)
    return t, {e: v for (_, e), v in sorted(s.items(), key=lambda kv: kv[0][1])}


def quarter_facts(facts, tag):
    """{end: (start, val)} for discrete ~90-day quarters only (80-100 day span; YTD 6/9-month facts excluded).
    When several facts share an end date, a calendar-frame-tagged one (CYxxxxQx) wins, then the latest filed."""
    best = {}
    for x in _pts(facts, tag, "USD"):
        if "start" not in x or not 80 <= _days(x) <= 100:
            continue
        if not x.get("form", "").startswith(("10-K", "10-Q")):
            continue
        fr = str(x.get("frame", ""))
        rank = (1 if fr.startswith("CY") and "Q" in fr else 0, x.get("filed", ""))
        if x["end"] not in best or rank > best[x["end"]][0]:
            best[x["end"]] = (rank, x["start"], x["val"])
    return {e: (st, v) for e, (_, st, v) in best.items()}


def quarterly(facts, tags):
    """{end: val} discrete quarters merged across revenue tags (primary first). Missing Q4 is derived as
    FY - 9-month YTD when a 9M fact exists, else FY - (Q1+Q2+Q3)."""
    tag, fy = merged_durations(facts, tags)
    if not tag:
        return {}
    qf = {}
    for t in [tag] + [x for x in tags if x != tag]:
        for e, sv in quarter_facts(facts, t).items():
            qf.setdefault(e, sv)
    ytd9 = {}
    for t in [tag] + [x for x in tags if x != tag]:
        for k, v in durations(facts, t, "USD", 260, 285).items():
            ytd9.setdefault(k, v)
    q = {e: v for e, (_, v) in qf.items()}
    for (fs, fe), fv in fy.items():
        if fe in q:
            continue
        nine = [v for (s9, _), v in ytd9.items() if s9 == fs]
        inside = [v for e, (st, v) in qf.items() if st >= fs and e < fe]
        if nine:
            q[fe] = fv - nine[0]
        elif len(inside) == 3:
            q[fe] = fv - sum(inside)
    return dict(sorted(q.items()))


def ttm(q):
    ends = sorted(q)[-4:]
    if len(ends) < 4 or (D(ends[-1]) - D(ends[0])).days > 300: return None, None
    return ends[-1], sum(q[e] for e in ends)

def instant(facts, tags, unit="USD"):
    for t in tags:
        pts = [x for x in _pts(facts, t, unit) if "start" not in x and x.get("form", "").startswith(("10-K", "10-Q"))]
        if pts:
            x = max(pts, key=lambda x: (x["end"], x.get("filed", "")))
            return x["end"], x["val"]
    return None, None

def shares(facts):
    pts = facts.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
    if not pts: return None
    last = max(p["end"] for p in pts)
    latest = [p for p in pts if p["end"] == last]
    accn = max(p.get("accn", "") for p in latest)
    return sum(p["val"] for p in latest if p.get("accn", "") == accn)

def has_10k(facts):
    _, s = annual(facts, REV_TAGS)
    return bool(s)

def pct(a, b): return a / b * 100 if a is not None and b else None

def compute(facts):
    rev_tag, rev = annual(facts, REV_TAGS)
    if not rev: return None
    _, ni = annual(facts, NI_TAGS); _, opi = annual(facts, OPI_TAGS)
    _, cfo = annual(facts, CFO_TAGS); _, capex = annual(facts, CAPEX_TAGS)
    _, eps = annual(facts, EPS_TAGS, "USD/shares")
    ys = sorted(rev); fy = ys[-1]; prev = ys[-2] if len(ys) > 1 else None
    r = rev[fy]
    qr, qn = quarterly(facts, REV_TAGS), quarterly(facts, NI_TAGS)
    ttm_end, ttm_rev = ttm(qr); _, ttm_ni = ttm(qn)
    debt_end, debt = instant(facts, DEBT_TAGS); _, eq = instant(facts, EQ_TAGS)
    fcf = cfo[fy] - capex[fy] if fy in cfo and fy in capex else None
    return {"fy_end": fy, "rev_tag": rev_tag, "revenue": r, "net_income": ni.get(fy),
            "margin": pct(ni.get(fy), r), "op_margin": pct(opi.get(fy), r),
            "rev_yoy": (r / rev[prev] - 1) * 100 if prev and rev[prev] else None,
            "eps_diluted": eps.get(fy), "fcf": fcf,
            "de": debt / eq if debt is not None and eq else None,
            "ttm_end": ttm_end, "ttm_revenue": ttm_rev, "ttm_net_income": ttm_ni,
            "last_q_end": max(qr) if qr else None, "last_q_rev": qr[max(qr)] if qr else None,
            "series_annual": [{"period_end": y, "value": rev[y]} for y in ys[-6:]],
            "series_q": [{"period_end": e, "value": qr[e]} for e in sorted(qr)[-8:]],
            "shares": shares(facts)}
