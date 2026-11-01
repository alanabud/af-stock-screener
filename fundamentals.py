"""All-filer fundamentals from SEC companyfacts (pure; no network). 45 metrics + 10+ year series with source accession."""
# ruff: noqa: E501
from __future__ import annotations

import datetime

D = datetime.date.fromisoformat
FORMS_A = ("10-K", "10-K/A", "10-KT", "10-KT/A")
FORMS_Q = FORMS_A + ("10-Q", "10-Q/A")

FLOW = {  # annual duration concepts, tags in priority order
    "rev": ["RevenuesNetOfInterestExpense", "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet", "SalesRevenueGoodsNet"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "gp": ["GrossProfit"],
    "oi": ["OperatingIncomeLoss"],
    "ni": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "pti": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "tax": ["IncomeTaxExpenseBenefit"],
    "int": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet", "Depreciation"],
    "rd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "sga": ["SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"],
    "opx": ["OperatingExpenses"],
    "ful": ["FulfillmentExpense"], "mkt": ["MarketingExpense", "SellingAndMarketingExpense", "AdvertisingExpense"],
    "tech": ["TechnologyAndInfrastructureExpense", "TechnologyAndContentExpense"], "ga": ["GeneralAndAdministrativeExpense"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsForCapitalImprovements"],
    "div": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock"],
    "buyb": ["PaymentsForRepurchaseOfCommonStock"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
}
PER_SHARE = {"eps": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"], "epsb": ["EarningsPerShareBasic", "EarningsPerShareBasicAndDiluted"]}
SHARES_FLOW = {"dsh": ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfShareOutstandingBasicAndDiluted"]}
STOCK = {
    "assets": ["Assets"], "ca": ["AssetsCurrent"], "cl": ["LiabilitiesCurrent"], "liab": ["Liabilities"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents", "Cash"],
    "sti": ["ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "ltd": ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"],
    "std": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CommercialPaper"],
    "eq": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "inv": ["InventoryNet"], "ar": ["AccountsReceivableNetCurrent"], "gw": ["Goodwill"],
}

# metric id -> (label, group, unit)   unit: usd | pct | x | ps (per share) | n | yrs
METRICS = {
    "rev": ("Revenue", "Size", "usd"), "gp": ("Gross profit", "Size", "usd"), "oi": ("Operating income", "Size", "usd"),
    "ni": ("Net income", "Size", "usd"), "ebitda": ("EBITDA", "Size", "usd"), "fcf": ("Free cash flow", "Cash flow", "usd"),
    "cfo": ("Operating cash flow", "Cash flow", "usd"), "capex": ("Capital expenditure", "Cash flow", "usd"),
    "assets": ("Total assets", "Balance sheet", "usd"), "eq": ("Shareholders' equity", "Balance sheet", "usd"),
    "cash": ("Cash & equivalents", "Balance sheet", "usd"), "debt": ("Total debt", "Balance sheet", "usd"),
    "netdebt": ("Net debt", "Balance sheet", "usd"), "ttm": ("Revenue (TTM)", "Size", "usd"),
    "gm": ("Gross margin", "Profitability", "pct"), "om": ("Operating margin", "Profitability", "pct"),
    "nm": ("Net margin", "Profitability", "pct"), "em": ("EBITDA margin", "Profitability", "pct"),
    "fm": ("FCF margin", "Profitability", "pct"), "roe": ("Return on equity", "Returns", "pct"),
    "roa": ("Return on assets", "Returns", "pct"), "roic": ("Return on invested capital", "Returns", "pct"),
    "g": ("Revenue growth YoY", "Growth", "pct"), "nig": ("Net income growth YoY", "Growth", "pct"),
    "epsg": ("EPS growth YoY", "Growth", "pct"), "fcfg": ("FCF growth YoY", "Growth", "pct"),
    "cagr3": ("Revenue CAGR 3y", "Growth", "pct"), "cagr5": ("Revenue CAGR 5y", "Growth", "pct"),
    "epscagr3": ("EPS CAGR 3y", "Growth", "pct"), "eps": ("EPS (diluted)", "Per share", "ps"),
    "epsb": ("EPS (basic)", "Per share", "ps"), "fcfps": ("FCF per share", "Per share", "ps"),
    "bvps": ("Book value per share", "Per share", "ps"), "dil": ("Share count change YoY", "Per share", "pct"),
    "de": ("Debt / equity", "Leverage", "x"), "da": ("Debt / assets", "Leverage", "pct"),
    "nde": ("Net debt / EBITDA", "Leverage", "x"), "icov": ("Interest coverage", "Leverage", "x"),
    "cr": ("Current ratio", "Liquidity", "x"), "qr": ("Quick ratio", "Liquidity", "x"),
    "cashta": ("Cash / assets", "Liquidity", "pct"), "at": ("Asset turnover", "Efficiency", "x"),
    "rdp": ("R&D / revenue", "Efficiency", "pct"), "sgap": ("SG&A / revenue", "Efficiency", "pct"),
    "capexp": ("Capex / revenue", "Efficiency", "pct"), "sbcp": ("Stock comp / revenue", "Efficiency", "pct"),
    "fcfconv": ("FCF / net income", "Efficiency", "x"), "etr": ("Effective tax rate", "Efficiency", "pct"),
    "payout": ("Dividend payout", "Shareholder returns", "pct"), "shy": ("Dividends + buybacks / FCF", "Shareholder returns", "pct"),
    "gwa": ("Goodwill / assets", "Balance sheet", "pct"), "yrs": ("Years of annual data", "Data", "yrs"),
    "pf": ("Piotroski F-score (0-9)", "Quality", "n"), "az": ("Altman Z\u2033 (book-value)", "Quality", "x"),
    "accr": ("Accruals ratio", "Quality", "pct"),
}


def _pts(facts, tag, unit):
    return facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get(unit, [])


def _durs(facts, tag, unit, lo, hi, forms):
    s = {}
    for x in _pts(facts, tag, unit):
        st = x.get("start")
        if not st or x.get("form") not in forms:
            continue
        try:
            n = (D(x["end"]) - D(st)).days
        except ValueError:
            continue
        if lo <= n <= hi:
            k = x["end"]
            if k not in s or x.get("filed", "") >= s[k][2]:
                s[k] = (x["val"], x.get("accn", ""), x.get("filed", ""), x.get("form", ""), st)
    return s


def annual(facts, tags, unit="USD"):
    """{fy_end: (val, accn, filed, form)} primary tag = freshest; gaps filled from other tags by period end."""
    found = [(t, _durs(facts, t, unit, 350, 380, FORMS_A)) for t in tags]
    found = [(t, s) for t, s in found if s]
    if not found:
        return None, {}
    latest = max(max(s) for _, s in found)
    prim = next(t for t, s in found if max(s) == latest)
    out = dict(next(s for t, s in found if t == prim))
    for t, s in found:
        for e, v in s.items():
            out.setdefault(e, v)
    # drop near-duplicate ends (52/53-week calendars) keeping one per ~year
    ends, keep = sorted(out), {}
    for e in ends:
        if keep and (D(e) - D(max(keep))).days < 300:
            del keep[max(keep)]
        keep[e] = out[e]
    return prim, keep


def stock(facts, tags):
    """{end: (val, accn, filed)} merged instants from 10-K/10-Q."""
    out = {}
    for t in tags:
        for x in _pts(facts, t, "USD"):
            if "start" in x or x.get("form") not in FORMS_Q:
                continue
            e = x["end"]
            if e not in out or (t == out[e][3] and x.get("filed", "") >= out[e][2]):
                out[e] = (x["val"], x.get("accn", ""), x.get("filed", ""), t)
    return out


def quarterly_rev(facts, tags):
    q = {}
    for t in tags:
        for e, v in _durs(facts, t, "USD", 80, 100, FORMS_Q).items():
            q.setdefault(e, v)
        if q:
            break
    return q


def _d(a, b):
    return a / b if a is not None and b not in (None, 0) else None


def _p(a, b):
    r = _d(a, b)
    return r * 100 if r is not None else None


def _g(a, b):
    return (a / b - 1) * 100 if a is not None and b is not None and b > 0 else None


def _cagr(a, b, y):
    return ((a / b) ** (1 / y) - 1) * 100 if a and b and a > 0 and b > 0 else None


def compute(facts):
    rev_tag, rev = annual(facts, FLOW["rev"])
    if not rev:
        return None
    F = {k: annual(facts, v)[1] for k, v in FLOW.items() if k != "rev"}
    F["rev"] = rev
    for k, v in PER_SHARE.items():
        F[k] = annual(facts, v, "USD/shares")[1]
    for k, v in SHARES_FLOW.items():
        F[k] = annual(facts, v, "shares")[1]
    S = {k: stock(facts, v) for k, v in STOCK.items()}
    ys = sorted(rev)
    fy = ys[-1]
    py = ys[-2] if len(ys) > 1 and (D(fy) - D(ys[-2])).days < 400 else None

    def a(k, y=fy):
        v = F[k].get(y) if y else None
        return v[0] if v else None

    def s(k, y=fy):
        if y is None:
            return None
        v = S[k].get(y)
        if v is None:  # nearest instant within 10 days of FY end
            c = [e for e in S[k] if abs((D(e) - D(y)).days) <= 10]
            v = S[k][c[0]] if c else None
        return v[0] if v else None

    def yago(n):
        tgt = D(fy) - datetime.timedelta(days=365 * n)
        c = [e for e in ys if abs((D(e) - tgt).days) <= 30]
        return c[0] if c else None

    r = a("rev")
    oi, ni, da_ = a("oi"), a("ni"), a("da")
    gp = a("gp")
    if gp is None and a("cogs") is not None:
        # Derived gross profit only when cost of revenue plausibly covers the cost base: some filers tag
        # CostOfGoodsAndServicesSold for one segment only (e.g. UNH pharmacy products vs medical claims).
        if a("opx") is not None:
            costs = a("cogs") + a("opx")
        else:
            costs = a("cogs") + (a("sga") if a("sga") is not None else (a("ga") or 0) + (a("mkt") or 0)) + sum(a(k) or 0 for k in ("rd", "ful", "tech"))
        if oi is None or r - oi <= 0 or costs >= 0.5 * (r - oi):
            gp = r - a("cogs")
    ebitda = oi + da_ if oi is not None and da_ is not None else None
    cfo, capex = a("cfo"), a("capex")
    fcf = cfo - capex if cfo is not None and capex is not None else (cfo if cfo is not None and capex is None and False else None)
    pfcf = a("cfo", py) - a("capex", py) if py and a("cfo", py) is not None and a("capex", py) is not None else None
    ltd, std = s("ltd"), s("std")
    debt = (ltd or 0) + (std or 0) if ltd is not None or std is not None else None
    cash, sti = s("cash"), s("sti")
    liquid = (cash or 0) + (sti or 0) if cash is not None else None
    eq, assets = s("eq"), s("assets")
    dsh = a("dsh")
    pdsh = a("dsh", py) if py else None
    tax, pti = a("tax"), a("pti")
    q = quarterly_rev(facts, [rev_tag] + FLOW["rev"])
    qe = sorted(q)[-4:]
    ttm = sum(q[e][0] for e in qe) if len(qe) == 4 and (D(qe[-1]) - D(qe[0])).days < 300 else None
    if ttm is not None and qe[-1] <= fy:
        ttm = r
    y3, y5 = yago(3), yago(5)
    ic = (debt or 0) + eq if eq is not None else None
    nopat = oi * (1 - min(max(_d(tax, pti) or .21, 0), .5)) if oi is not None else None
    m = {
        "rev": r, "gp": gp, "oi": oi, "ni": ni, "ebitda": ebitda, "fcf": fcf, "cfo": cfo, "capex": capex,
        "assets": assets, "eq": eq, "cash": cash, "debt": debt, "netdebt": debt - liquid if debt is not None and liquid is not None else None,
        "ttm": ttm, "gm": _p(gp, r), "om": _p(oi, r), "nm": _p(ni, r), "em": _p(ebitda, r), "fm": _p(fcf, r),
        "roe": _p(ni, eq) if eq and eq > 0 else None, "roa": _p(ni, assets), "roic": _p(nopat, ic) if ic and ic > 0 else None,
        "g": _g(r, a("rev", py)), "nig": _g(ni, a("ni", py)) if py else None, "epsg": _g(a("eps"), a("eps", py)) if py else None,
        "fcfg": _g(fcf, pfcf), "cagr3": _cagr(r, a("rev", y3), 3) if y3 else None, "cagr5": _cagr(r, a("rev", y5), 5) if y5 else None,
        "epscagr3": _cagr(a("eps"), a("eps", y3), 3) if y3 else None, "eps": a("eps"), "epsb": a("epsb"),
        "fcfps": _d(fcf, dsh), "bvps": _d(eq, dsh), "dil": _g(dsh, pdsh),
        "de": _d(debt, eq) if eq and eq > 0 else None, "da": _p(debt, assets), "nde": _d(debt - liquid, ebitda) if debt is not None and liquid is not None and ebitda and ebitda > 0 else None,
        "icov": _d(oi, a("int")) if a("int") and a("int") > 0 else None, "cr": _d(s("ca"), s("cl")),
        "qr": _d((s("ca") or 0) - (s("inv") or 0), s("cl")) if s("ca") is not None else None,
        "cashta": _p(cash, assets), "at": _d(r, assets), "rdp": _p(a("rd"), r), "sgap": _p(a("sga"), r),
        "capexp": _p(capex, r), "sbcp": _p(a("sbc"), r), "fcfconv": _d(fcf, ni) if ni and ni > 0 else None,
        "etr": _p(tax, pti) if pti and pti > 0 else None, "payout": _p(a("div"), ni) if ni and ni > 0 else None,
        "shy": _p((a("div") or 0) + (a("buyb") or 0), fcf) if fcf and fcf > 0 else None,
        "gwa": _p(s("gw"), assets), "yrs": len(ys),
    }
    # ---- quality scores (price-free) ----
    pa = s("assets", py) if py else None
    roa0, roa1 = _d(ni, assets), _d(a("ni", py), pa) if py else None
    cr0, cr1 = _d(s("ca"), s("cl")), _d(s("ca", py), s("cl", py)) if py else None
    lev0, lev1 = _d(s("ltd"), assets), _d(s("ltd", py), pa) if py else None
    gm0, gm1 = _d(gp, r), _d(a("gp", py), a("rev", py)) if py else None
    at0, at1 = _d(r, assets), _d(a("rev", py), pa) if py else None
    sig = [("Positive net income", ni is not None and ni > 0 if ni is not None else None),
           ("Positive operating cash flow", cfo > 0 if cfo is not None else None),
           ("Return on assets improved", roa0 > roa1 if roa0 is not None and roa1 is not None else None),
           ("Cash flow exceeds net income", cfo > ni if cfo is not None and ni is not None else None),
           ("Long-term debt / assets fell", lev0 <= lev1 if lev0 is not None and lev1 is not None else None),
           ("Current ratio improved", cr0 > cr1 if cr0 is not None and cr1 is not None else None),
           ("No net share issuance", dsh <= pdsh if dsh and pdsh else None),
           ("Gross margin improved", gm0 > gm1 if gm0 is not None and gm1 is not None else None),
           ("Asset turnover improved", at0 > at1 if at0 is not None and at1 is not None else None)]
    known = [v for _, v in sig if v is not None]
    pf = sum(known) if len(known) >= 7 else None
    ca, cl, liab = s("ca"), s("cl"), s("liab")
    re_ = None
    for x in _pts(facts, "RetainedEarningsAccumulatedDeficit", "USD"):
        if "start" not in x and abs((D(x["end"]) - D(fy)).days) <= 10:
            re_ = x["val"]
    if liab is None and assets is not None and eq is not None:
        liab = assets - eq
    az = None
    if assets and liab and ca is not None and cl is not None and re_ is not None and oi is not None and eq is not None:
        az = 6.56 * (ca - cl) / assets + 3.26 * re_ / assets + 6.72 * oi / assets + 1.05 * eq / liab
    accr = _p(ni - cfo, assets) if ni is not None and cfo is not None and assets else None
    m.update(pf=pf, az=az, accr=accr)
    quality = {"piotroski": [[n, v] for n, v in sig], "altman": {"z": az, "zone": None if az is None else ("Safe" if az > 2.6 else "Grey" if az >= 1.1 else "Distress"),
               "parts": {"working_capital": ca - cl if ca is not None and cl is not None else None, "retained_earnings": re_, "ebit": oi, "equity": eq, "liabilities": liab}},
               "accruals": accr}
    for k, v in m.items():
        if isinstance(v, float):
            m[k] = round(v, 2) if abs(v) < 1e6 else round(v)
    last_filed = max((v[2] for v in rev.values()), default=None)
    src = rev[fy]
    series = {}
    for k in ("rev", "gp", "oi", "ni", "cfo", "capex", "rd", "sga", "div", "buyb", "eps"):
        series[k] = [[e, v[0], v[1]] for e, v in sorted(F[k].items())[-15:]]
    series["fcf"] = [[e, F["cfo"][e][0] - F["capex"][e][0], F["cfo"][e][1]] for e in sorted(F["cfo"]) if e in F["capex"]][-15:]
    for k in ("assets", "eq", "cash", "ltd"):
        series[k] = [[e, S[k][e][0], S[k][e][1]] for e in sorted(S[k]) if any(abs((D(e) - D(y)).days) <= 10 for y in ys)][-15:]
    series["q_rev"] = [[e, q[e][0], q[e][1]] for e in sorted(q)[-12:]]
    return {"gp_src": "GrossProfit" if a("gp") is not None else ("derived" if gp is not None else None), "fy": fy, "rev_tag": rev_tag, "filed": last_filed, "src_accn": src[1], "src_form": src[3], "m": m, "series": series, "quality": quality}
