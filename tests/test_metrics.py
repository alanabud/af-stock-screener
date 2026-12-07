import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import digest
import metrics  # noqa: E401,F401
import screener


def d(start, end, val, form="10-K"): return {"start": start, "end": end, "val": val, "form": form}
def gaap(**tags): return {"facts": {"us-gaap": {k: {"units": v} for k, v in tags.items()},
    "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
        {"end": "2025-01-20", "val": 5, "accn": "b"}, {"end": "2025-01-20", "val": 7, "accn": "b"},
        {"end": "2025-01-20", "val": 99, "accn": "a"}]}}}}}

FACTS = gaap(
    Revenues={"USD": [d("2023-01-01","2023-12-31",100), d("2024-01-01","2024-12-31",120),
                      d("2024-01-01","2024-03-31",25,"10-Q"), d("2024-04-01","2024-06-30",30,"10-Q"),
                      d("2024-07-01","2024-09-30",30,"10-Q")]},
    NetIncomeLoss={"USD": [d("2024-01-01","2024-12-31",30)]},
    OperatingIncomeLoss={"USD": [d("2024-01-01","2024-12-31",36)]},
    NetCashProvidedByUsedInOperatingActivities={"USD": [d("2024-01-01","2024-12-31",50)]},
    PaymentsToAcquirePropertyPlantAndEquipment={"USD": [d("2024-01-01","2024-12-31",20)]},
    EarningsPerShareDiluted={"USD/shares": [d("2024-01-01","2024-12-31",2.5)]},
    LongTermDebt={"USD": [{"end": "2024-12-31", "val": 40, "form": "10-K"}]},
    StockholdersEquity={"USD": [{"end": "2024-12-31", "val": 80, "form": "10-K"}]})

class Metrics(unittest.TestCase):
    def test_core(self):
        m = metrics.compute(FACTS)
        self.assertEqual(m["revenue"], 120); self.assertAlmostEqual(m["rev_yoy"], 20.0)
        self.assertAlmostEqual(m["margin"], 25.0); self.assertAlmostEqual(m["op_margin"], 30.0)
        self.assertEqual(m["fcf"], 30); self.assertAlmostEqual(m["de"], 0.5); self.assertEqual(m["eps_diluted"], 2.5)
        self.assertEqual(m["shares"], 12)  # classes summed from latest filing only
    def test_q4_derived_and_ttm(self):
        q = metrics.quarterly(FACTS, ["Revenues"])
        self.assertEqual(q["2024-12-31"], 35)  # 120 - (25+30+30)
        self.assertEqual(metrics.ttm(q), ("2024-12-31", 120))
    def test_ttm_needs_contiguous(self):
        self.assertEqual(metrics.ttm({"2023-03-31": 1, "2024-03-31": 1, "2024-06-30": 1, "2024-09-30": 1}), (None, None))
    def test_bank_tag_preferred(self):
        f = gaap(Revenues={"USD": [d("2024-01-01","2024-12-31",300)]},
                 RevenuesNetOfInterestExpense={"USD": [d("2024-01-01","2024-12-31",180)]})
        self.assertEqual(metrics.compute(f)["rev_tag"], "RevenuesNetOfInterestExpense")
    def test_stale_tag_not_preferred(self):
        f = gaap(RevenuesNetOfInterestExpense={"USD": [d("2019-01-01","2019-12-31",1)]},
                 Revenues={"USD": [d("2024-01-01","2024-12-31",9)]})
        self.assertEqual(metrics.compute(f)["revenue"], 9)

class SeriesCompleteness(unittest.TestCase):
    """Parker F6: GOOGL lacked FY2022 under the primary tag and Q4 2024 as a discrete quarter."""
    def test_fy_filled_from_fallback_tag(self):
        f = gaap(Revenues={"USD": [d("2021-01-01","2021-12-31",257), d("2023-01-01","2023-12-31",307),
                                   d("2024-01-01","2024-12-31",350)]},
                 RevenueFromContractWithCustomerExcludingAssessedTax={"USD": [d("2022-01-01","2022-12-31",282),
                                   d("2023-01-01","2023-12-31",999)]})
        tag, s = metrics.annual(f, metrics.REV_TAGS)
        self.assertEqual(tag, "Revenues")
        self.assertEqual(s, {"2021-12-31": 257, "2022-12-31": 282, "2023-12-31": 307, "2024-12-31": 350})  # primary wins 2023

    def test_q4_from_nine_month_ytd(self):
        f = gaap(Revenues={"USD": [d("2024-01-01","2024-12-31",350),
            dict(d("2024-01-01","2024-09-30",253.5,"10-Q")), dict(d("2024-07-01","2024-09-30",88,"10-Q"), frame="CY2024Q3"),
            dict(d("2025-01-01","2025-03-31",90,"10-Q"), frame="CY2025Q1")]})
        q = metrics.quarterly(f, metrics.REV_TAGS)
        self.assertEqual(q["2024-12-31"], 96.5)  # 350 - 253.5 (no Q1/Q2 facts needed)
        self.assertEqual(list(q), ["2024-09-30", "2024-12-31", "2025-03-31"])

    def test_quarters_merged_across_tags(self):
        f = gaap(Revenues={"USD": [d("2025-01-01","2025-12-31",400), dict(d("2025-04-01","2025-06-30",100,"10-Q"))]},
                 RevenueFromContractWithCustomerExcludingAssessedTax={"USD": [dict(d("2025-01-01","2025-03-31",95,"10-Q")),
                                                                               dict(d("2025-04-01","2025-06-30",777,"10-Q"))]})
        q = metrics.quarterly(f, metrics.REV_TAGS)
        self.assertEqual((q["2025-03-31"], q["2025-06-30"]), (95, 100))


class QuarterRegression(unittest.TestCase):
    """Regression for the GOOGL TTM QA: YTD (6/9-month) facts must never be treated as quarters,
    and a frame-tagged quarter beats an untagged duplicate for the same period end."""
    def test_ytd_excluded_and_frame_preferred(self):
        f = gaap(NetIncomeLoss={"USD": [
            d("2025-01-01","2025-12-31",100),
            dict(d("2026-01-01","2026-03-31",10,"10-Q"), frame="CY2026Q1", filed="2026-04-30"),
            dict(d("2026-01-01","2026-06-30",30,"10-Q"), filed="2026-07-30"),            # 6-month YTD: ignore
            dict(d("2026-04-01","2026-06-30",99,"10-Q"), filed="2026-07-30"),            # untagged duplicate
            dict(d("2026-04-01","2026-06-30",20,"10-Q"), frame="CY2026Q2", filed="2026-07-29"),
            dict(d("2026-01-01","2026-09-30",60,"10-Q"), filed="2026-10-30"),            # 9-month YTD: ignore
            dict(d("2026-07-01","2026-09-30",30,"10-Q"), frame="CY2026Q3", filed="2026-10-30"),
            dict(d("2025-10-01","2025-12-31",25,"10-K"), frame="CY2025Q4", filed="2026-02-01")]})
        q = metrics.quarterly(f, ["NetIncomeLoss"])
        self.assertEqual(q, {"2025-12-31": 25, "2026-03-31": 10, "2026-06-30": 20, "2026-09-30": 30})
        self.assertEqual(metrics.ttm(q), ("2026-09-30", 85))
    def test_googl_q2_2026_as_filed(self):
        # Values from GOOGL 10-Q filed 2026-07-23 (goog-20260630.htm): Q2 NI 112,193; 6-mo 174,771; Q1 62,578.
        f = gaap(NetIncomeLoss={"USD": [d("2025-01-01","2025-12-31",132170e6),
            dict(d("2026-01-01","2026-03-31",62578e6,"10-Q"), frame="CY2026Q1"),
            d("2026-01-01","2026-06-30",174771e6,"10-Q"),
            dict(d("2026-04-01","2026-06-30",112193e6,"10-Q"), frame="CY2026Q2")]})
        self.assertEqual(metrics.quarterly(f, ["NetIncomeLoss"])["2026-06-30"], 112193e6)

class Screener(unittest.TestCase):
    def test_filter(self):
        self.assertFalse(screener.passes({"status": "ok", "margin": 25, "rev_yoy": 1, "revenue": 1}, min_margin=30))
        self.assertFalse(screener.passes({"status": "error"}))
        # Missing or null inputs must fail the matching floor, not raise (margin/growth already did; revenue did not).
        self.assertFalse(screener.passes({"status": "ok", "margin": None, "rev_yoy": 1, "revenue": 2e9}, min_margin=10))
        self.assertFalse(screener.passes({"status": "ok", "margin": 25, "rev_yoy": None, "revenue": 2e9}, min_growth=5))
        self.assertFalse(screener.passes({"status": "ok", "margin": 25, "rev_yoy": 1, "revenue": None}, min_revenue_b=1))
        self.assertFalse(screener.passes({"status": "ok", "margin": 25, "rev_yoy": 1}, min_revenue_b=1))
        self.assertFalse(screener.passes({"status": "ok", "margin": 25, "rev_yoy": 1, "revenue": 0.5e9}, min_revenue_b=1))
        self.assertTrue(screener.passes({"status": "ok", "margin": 25, "rev_yoy": 1, "revenue": 1e9}, min_revenue_b=1))
        self.assertTrue(screener.passes({"status": "ok", "margin": 25, "rev_yoy": 1, "revenue": 2e9}, min_revenue_b=1))

class Digest(unittest.TestCase):
    F = {"8-K", "10-Q", "10-K", "4"}
    SUBS = {"cik": "0000000001", "filings": {"recent": {"form": ["8-K", "S-8", "4"],
            "filingDate": ["2026-10-30", "2026-10-30", "2026-01-01"], "accessionNumber": ["A", "B", "C"],
            "primaryDocument": ["a.htm"] * 3, "items": ["2.02,9.01", "", ""]}}}
    def test_forms(self): self.assertEqual([f["form"] for f in digest.recent(self.SUBS, "2026-10-01", self.F)], ["8-K"])
    def test_labels(self): self.assertEqual(digest.label_items("2.02,9.01"), "2.02 Results of operations, 9.01 Financial statements/exhibits")
    def test_seen_roundtrip(self):
        p = os.path.join(tempfile.mkdtemp(), "s.json"); digest.save_seen({"A"}, p)
        self.assertEqual(digest.only_new(digest.recent(self.SUBS, "2026-01-01", self.F), digest.load_seen(p))[0]["accn"], "C")

if __name__ == "__main__": unittest.main()
