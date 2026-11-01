"""Display names: curated map for the watchlist plus a generic SEC-title cleaner."""
from __future__ import annotations

import re

CURATED = {
    "AMZN": "Amazon.com", "AAPL": "Apple", "GOOGL": "Alphabet", "GOOG": "Alphabet", "MSFT": "Microsoft",
    "NVDA": "NVIDIA", "META": "Meta Platforms", "JPM": "JPMorgan Chase", "JNJ": "Johnson & Johnson",
    "XOM": "Exxon Mobil", "WMT": "Walmart",
    # overrides where mechanical title-casing is wrong
    "UNH": "UnitedHealth", "MCK": "McKesson", "BRK-B": "Berkshire Hathaway", "BRK-A": "Berkshire Hathaway", "COR": "Cencora",
    "CI": "Cigna", "CAH": "Cardinal Health", "ELV": "Elevance Health", "HCA": "HCA Healthcare", "BAC": "Bank of America",
    "WFC": "Wells Fargo", "GS": "Goldman Sachs", "ABBV": "AbbVie", "PEP": "PepsiCo", "KO": "Coca-Cola", "PG": "Procter & Gamble",
    "HD": "Home Depot", "COST": "Costco", "CVS": "CVS Health", "T": "AT&T", "VZ": "Verizon", "CMCSA": "Comcast",
    "ORCL": "Oracle", "ADBE": "Adobe", "CRM": "Salesforce", "NFLX": "Netflix", "TSLA": "Tesla", "AVGO": "Broadcom",
    "LLY": "Eli Lilly", "MRK": "Merck", "PFE": "Pfizer", "TMO": "Thermo Fisher Scientific", "DIS": "Disney",
    "MCD": "McDonald's", "NKE": "Nike", "INTC": "Intel", "CSCO": "Cisco", "QCOM": "Qualcomm", "TXN": "Texas Instruments",
    "AMGN": "Amgen", "GE": "GE Aerospace", "CAT": "Caterpillar", "DE": "Deere & Company", "BA": "Boeing",
    "LMT": "Lockheed Martin", "RTX": "RTX", "UPS": "UPS", "FDX": "FedEx", "MS": "Morgan Stanley", "C": "Citigroup",
    "AXP": "American Express", "V": "Visa", "MA": "Mastercard", "PYPL": "PayPal", "F": "Ford Motor", "GM": "General Motors",
    "CVX": "Chevron", "COP": "ConocoPhillips", "MPC": "Marathon Petroleum", "PSX": "Phillips 66", "VLO": "Valero Energy",
    "KR": "Kroger", "TGT": "Target", "LOW": "Lowe's", "WBA": "Walgreens", "ADM": "Archer-Daniels-Midland",
    "DELL": "Dell Technologies", "HPQ": "HP", "HPE": "Hewlett Packard Enterprise", "IBM": "IBM", "AMD": "AMD",
    "MU": "Micron Technology", "LRCX": "Lam Research", "KLAC": "KLA", "ADP": "ADP", "SBUX": "Starbucks", "UBER": "Uber",
    "ABNB": "Airbnb", "BKNG": "Booking Holdings", "CHTR": "Charter Communications", "TMUS": "T-Mobile US", "PM": "Philip Morris",
    "MO": "Altria", "MDLZ": "Mondelez", "LIN": "Linde", "DHR": "Danaher", "ABT": "Abbott", "BMY": "Bristol-Myers Squibb",
    "GILD": "Gilead Sciences", "ISRG": "Intuitive Surgical", "NOW": "ServiceNow", "INTU": "Intuit", "PANW": "Palo Alto Networks",
    "CRWD": "CrowdStrike", "PLTR": "Palantir", "SNOW": "Snowflake", "SPGI": "S&P Global", "BLK": "BlackRock", "SCHW": "Charles Schwab",
    "HUM": "Humana", "CNC": "Centene", "MOH": "Molina Healthcare", "CI.": "Cigna",
}
SUFFIX = re.compile(r"[\s,]+(inc|incorporated|corp|corporation|co|company|ltd|limited|plc|llc|lp|holdings|"
                    r"holding|group|n\.?v|s\.?a|ag|se)\.?$", re.I)
SMALL = {"and", "of", "the", "for", "in", "on", "at", "by", "to", "a", "an"}
ACRONYMS = {"ibm", "amd", "hp", "usa", "us", "ups", "at&t", "3m", "csx", "cvs", "nxp", "asml", "tsmc", "ge", "bp",
            "kla", "nvidia"}


def _word(w: str, first: bool) -> str:
    lw = w.lower()
    if lw in ACRONYMS or (len(w) <= 3 and w.isupper() and not w.isalpha()):
        return w.upper()
    if lw in SMALL and not first:
        return lw
    if "&" in w and len(w) <= 4:
        return w.upper()
    out = "-".join(p[:1].upper() + p[1:].lower() for p in w.split("-"))
    out = re.sub(r"^Mc([a-z])", lambda m: "Mc" + m.group(1).upper(), out)  # Mckesson -> McKesson
    return re.sub(r"'S$", "'s", out)


def clean_title(title: str) -> str:
    """'JOHNSON & JOHNSON' -> 'Johnson & Johnson'; 'AMAZON COM INC' -> 'Amazon.com'; keeps acronyms."""
    t = re.sub(r"\s+", " ", (title or "").strip()).rstrip(".")
    t = re.sub(r"/[A-Z]{2}/?$", "", t).strip()  # SEC state suffix like /DE/
    for _ in range(2):
        t = SUFFIX.sub("", t).strip().rstrip(",")
    if t != t.upper() and t != t.lower():  # already human-cased by the filer; keep it
        out = t
    else:
        out = " ".join(_word(w, i == 0) for i, w in enumerate(t.split(" ")))
    out = re.sub(r"\s+com$", ".com", out, flags=re.I)  # 'Amazon Com' -> 'Amazon.com'
    return out or title


def display_name(ticker: str, sec_title: str) -> str:
    return CURATED.get(ticker.upper()) or clean_title(sec_title)
