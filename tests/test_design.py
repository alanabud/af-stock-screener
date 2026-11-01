"""Design-system and UI-logic tests: tokens (Morgan spec), light-only theme, sign colors, chart math, names, font subset."""
import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import names  # noqa: E402

with open(os.path.join(ROOT, "dashboard_template.html"), encoding="utf-8") as fh:
    TPL = fh.read()


def block(selector_start: str) -> str:
    i = TPL.index(selector_start)
    depth, j = 0, TPL.index("{", i)
    for k in range(j, len(TPL)):
        depth += {"{": 1, "}": -1}.get(TPL[k], 0)
        if depth == 0:
            return TPL[j:k]
    raise AssertionError(selector_start)


class Tokens(unittest.TestCase):
    def test_light_tokens(self):
        root = block(":root{")
        for tok in ("--bg:#FFFFFF", "--line:#EEF0F4", "--muted:#6B7280", "--up:#00C805", "--down:#FF5000",
                    "--accent:#00C805", "--radius:12px", "--shadow:0 1px 2px rgba(0,0,0,.04)", "--ease:150ms ease"):
            self.assertIn(tok, root)

    def test_light_only(self):
        self.assertNotIn("dark", TPL)
        self.assertNotIn("prefers-color-scheme", TPL)
        self.assertIn('<meta name="color-scheme" content="light">', TPL)
        self.assertIn(":root{color-scheme:light;--bg:#FFFFFF;", TPL)
        self.assertIn('<meta name="theme-color" content="#FFFFFF">', TPL)

    def test_top_notice_plain_text_and_footer_line(self):
        rule = re.search(r"\.legal\{([^}]*)\}", TPL).group(1)
        for bad in ("border", "background", "box-shadow"):
            self.assertNotIn(bad, rule)  # plain text, no bordered box
        self.assertIn("font-size:14px", rule)
        self.assertIn("color:var(--ink-2)", rule)
        self.assertLess(TPL.index('id="stats"'), TPL.index('id="legal"'))
        self.assertLess(TPL.index('id="legal"'), TPL.index('id="list"'))
        m = re.search(r'<p class="disc">(.*?)</p>', TPL, re.S)
        self.assertTrue(m and "Not investment advice" in m.group(1) and "SEC EDGAR" in m.group(1))
        self.assertIn(".disc{margin:24px 0 0;font-size:12px;color:var(--muted)", TPL)
        self.assertLess(TPL.index('class="disc"'), TPL.index("<script>"))
        self.assertGreater(TPL.index('class="disc"'), TPL.index('id="list"'))

    def test_typography_and_targets(self):
        self.assertIn("font-size:40px;font-weight:700;letter-spacing:-.02em", TPL)
        self.assertIn(".hero{font-size:44px;font-weight:700;letter-spacing:-.02em", TPL)
        self.assertIn(".lbl{font-size:12px;font-weight:500;color:var(--muted)}", TPL)
        self.assertIn("min-height:64px", TPL)
        self.assertNotIn("text-transform:uppercase", TPL)
        self.assertIn("-webkit-tap-highlight-color:transparent", TPL)

    def test_no_emoji(self):
        self.assertFalse(re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50]", TPL))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ChartLogic(unittest.TestCase):
    def run_js(self, expr):
        lib = TPL[TPL.index("/*LIB*/"):TPL.index("/*ENDLIB*/")]
        out = subprocess.run(["node", "-e", lib + f";console.log(JSON.stringify({expr}))"], capture_output=True,
                             text=True, check=True)
        return json.loads(out.stdout)

    def test_sign_colors(self):
        self.assertEqual(self.run_js("[SIGN(5),SIGN(-0.1),SIGN(0),SIGN(null)]"), ["up", "down", "flat", "flat"])
        self.assertEqual(self.run_js("[seriesDir([1,3,2]),seriesDir([3,1,2]),seriesDir([1])]"), ["up", "down", "flat"])

    AMZN_Q = [187.8, 155.7, 167.7, 180.2, 213.4, 181.5, 200.6, 201.9]  # seasonal, $B

    def sample(self, d, steps=50):
        """Evaluate every cubic segment of an SVG path; return per-segment (y0, y1, sampled ys)."""
        nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
        if "L" in d:  # two points: straight line, cannot overshoot
            return [(nums[1], nums[3], [nums[1], nums[3]])]
        y = nums[1]
        segs, rest = [], nums[2:]
        for k in range(0, len(rest), 6):
            _c1x, c1y, _c2x, c2y, _ex, ey = rest[k:k + 6]
            ys = []
            for s in range(steps + 1):
                u = s / steps
                ys.append((1 - u) ** 3 * y + 3 * (1 - u) ** 2 * u * c1y + 3 * (1 - u) * u ** 2 * c2y + u ** 3 * ey)
            segs.append((y, ey, ys))
            y = ey
        return segs

    def assert_no_overshoot(self, vals, top=4):
        d = self.run_js(f"monotonePath(scale({json.dumps(vals)},400,160,4,{top}))")
        self.assertNotIn("NaN", d)
        segs = self.sample(d)
        self.assertEqual(len(segs), len(vals) - 1)
        for y0, y1, ys in segs:
            lo, hi = min(y0, y1) - 0.02, max(y0, y1) + 0.02  # 0.02px = path rounding
            self.assertTrue(all(lo <= v <= hi for v in ys), (y0, y1, min(ys), max(ys)))

    def test_monotone_no_overshoot_amzn_seasonal(self):
        self.assert_no_overshoot(self.AMZN_Q, top=24)

    def test_monotone_no_overshoot_edge_cases(self):
        for vals in ([1, 5, 5, 2, 8], [10, 1, 10, 1, 10], [3, 3, 3], [1, 2], [5, 4, 9, 9, 9, 1], [1, 100, 2, 99]):
            self.assert_no_overshoot(vals)

    def test_median_even_and_odd(self):
        self.assertEqual(self.run_js("[median([3,1,2]),median([4,1,3,2]),median([]),median([null,5,null])]"),
                         [2, 2.5, None, 5])
        growth = [12.4, 4.7, 6.4, 15.1, -5.0, 17.8, 65.5, 22.2, 2.8, 6.0]
        margin = [10.8, 3.1, 26.9, 32.8, 8.7, 40.3, 55.6, 30.1, 31.3, 28.5]
        g, m = self.run_js(f"[median({growth}),median({margin})]")
        self.assertAlmostEqual(g, 9.4, places=6)  # Parker F4 expected values
        self.assertAlmostEqual(m, 29.3, places=6)
        self.assertNotIn("Math.floor(a.length/2)", TPL)

    def test_gaps_break_line_and_time_spacing(self):
        q = [{"period_end": e, "value": v} for e, v in
             [("2024-03-31", 1), ("2024-06-30", 2), ("2024-09-30", 3), ("2025-03-31", 5), ("2025-06-30", 4)]]
        segs = self.run_js(f"segments({json.dumps(q)},100)")
        self.assertEqual(segs, [[0, 1, 2], [3, 4]])  # Dec 2024 missing -> two segments, no bridge
        xs = [p[0] for p in self.run_js(f"layoutSeries({json.dumps(q)},400,160)")]
        self.assertGreater(xs[3] - xs[2], 1.8 * (xs[2] - xs[1]))  # gap-aware x spacing
        self.assertIn("data-segments", TPL)

    def test_range_labels_gutter_and_no_overlap(self):
        q = [{"period_end": f"2025-{m:02d}-28", "value": v} for m, v in [(1, 100), (4, 100.5), (7, 101), (10, 99)]]
        pts = self.run_js(f"layoutSeries({json.dumps(q)},400,160,{{top:24,padR:64}})")
        labels = self.run_js(f"rangeLabels({json.dumps(q)},{json.dumps(pts)},160)")
        self.assertEqual([x["kind"] for x in labels], ["max", "min"])
        self.assertEqual((labels[0]["value"], labels[1]["value"]), (101, 99))
        self.assertGreaterEqual(labels[1]["y"] - labels[0]["y"], 14)
        self.assertTrue(all(7 <= x["y"] <= 153 for x in labels))
        self.assertLessEqual(max(p[0] for p in pts), 400 - 64)  # last dot stays left of the label gutter
        # gutter at the narrowest sheet (358px chart) fits "$999.9B" at 12px (~7.2px/char tabular)
        self.assertGreaterEqual(64 / 400 * 358, 7 * 7.2)
        for must in ("CHART_PADR=64", ".rl{position:absolute;right:0", "font-size:12px;font-weight:500;color:var(--muted)",
                     ".scrub .rl{opacity:0}", "font-variant-numeric:tabular-nums"):
            self.assertIn(must, TPL)

    def test_chart_top_padding(self):
        ys = [p[1] for p in self.run_js("scale([1,5,3],400,160,4,24)")]
        self.assertEqual(min(ys), 24)
        self.assertIn("CHART_TOP=24", TPL)
        self.assertIn("below=pts[i][1]<48", TPL)  # tooltip flips below the point near the top edge


def _hex(s):
    s = s.lstrip("#")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def _lum(c):
    c = [x / 255 for x in c]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = sorted([_lum(a), _lum(b)], reverse=True)
    return (la + 0.05) / (lb + 0.05)


def tokens(css_block):
    out = {}
    for k, v in re.findall(r"(--[\w-]+):([^;}]+)", css_block):
        out[k] = v.strip()
    return out


def color(v, over):
    m = re.match(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", v)
    if m:
        r, g, b, a = int(m[1]), int(m[2]), int(m[3]), float(m[4])
        return tuple(round(f * a + o * (1 - a)) for f, o in zip((r, g, b), over, strict=True))
    return _hex(v)


class Contrast(unittest.TestCase):
    def themes(self):
        return {"light": tokens(block(":root{"))}

    def test_pills_meet_aa(self):
        for name, tk in self.themes().items():
            for surface in ("--bg", "--surface", "--sheet"):
                base = _hex(tk[surface])
                for kind in ("up", "down"):
                    bg = color(tk[f"--{kind}-bg"], base)
                    cr = contrast(_hex(tk[f"--{kind}-ink"]), bg)
                    self.assertGreaterEqual(cr, 4.5, f"{name} {kind} pill on {surface}: {cr:.2f}")

    def test_all_muted_text_meets_aa(self):
        for name, tk in self.themes().items():
            pairs = [(fg, s) for fg in ("--muted", "--faint") for s in ("--bg", "--surface", "--sheet")]
            pairs += [("--ink-2", s) for s in ("--bg", "--surface", "--sheet", "--skel")]  # pills/form tags on --skel
            pairs += [("--ink", "--av-bg")]
            for fg, surface in pairs:
                cr = contrast(_hex(tk[fg]), _hex(tk[surface]))
                self.assertGreaterEqual(cr, 4.5, f"{name} {fg} on {surface}: {cr:.2f}")
            # stale tag: down-ink on page/surface
            for surface in ("--bg", "--surface"):
                self.assertGreaterEqual(contrast(_hex(tk["--down-ink"]), _hex(tk[surface])), 4.5, name)
            # pressed chip count: bg color at 80% over ink
            ink, bg = _hex(tk["--ink"]), _hex(tk["--bg"])
            badge = tuple(round(b * .8 + i * .2) for b, i in zip(bg, ink, strict=True))
            self.assertGreaterEqual(contrast(badge, ink), 4.5, f"{name} pressed chip badge")
        self.assertIn(".pill.flat{color:var(--ink-2);background:var(--skel)}", TPL)
        for sel in (".chip .n{margin-left:6px;color:var(--muted)", ".stat .s{font-size:12px;color:var(--muted)"):
            self.assertIn(sel, TPL)

    def test_disclaimer_link_tap_target(self):
        self.assertIn(".disc a{text-decoration:underline;display:inline-block;padding:15px 4px;margin:-15px -4px;"
                      "line-height:14px}", TPL)  # 14 + 2*15 = 44px hit area, visual line unchanged

    def test_sticky_not_broken_by_overflow(self):
        self.assertIn("html,body{overflow-x:clip}", TPL)
        self.assertNotIn("overflow-x:hidden", TPL)

    def test_brand_colors_unchanged_and_avatars_neutral(self):
        th = self.themes()
        for tk in th.values():
            self.assertEqual((tk["--up"], tk["--down"], tk["--accent"]), ("#00C805", "#FF5000", "#00C805"))
        self.assertEqual(th["light"]["--av-bg"], "#F2F3F5")
        self.assertIn("background:var(--av-bg);color:var(--ink)", TPL)
        self.assertNotIn("avc(", TPL)
        self.assertIn(".pill.down{color:var(--down-ink);background:var(--down-bg)}", TPL)


class Names(unittest.TestCase):
    def test_curated(self):
        exp = {"AMZN": "Amazon.com", "AAPL": "Apple", "GOOGL": "Alphabet", "MSFT": "Microsoft", "NVDA": "NVIDIA",
               "META": "Meta Platforms", "JPM": "JPMorgan Chase", "JNJ": "Johnson & Johnson", "XOM": "Exxon Mobil",
               "WMT": "Walmart"}
        for t, n in exp.items():
            self.assertEqual(names.display_name(t, "IGNORED CORP"), n)

    def test_generic_fallback(self):
        cases = {"AMAZON COM INC": "Amazon.com", "INTERNATIONAL BUSINESS MACHINES CORP": "International Business Machines",
                 "BANK OF AMERICA CORP /DE/": "Bank of America", "AT&T INC.": "AT&T", "COCA COLA CO": "Coca Cola",
                 "3M CO": "3M", "Meta Platforms, Inc.": "Meta Platforms", "ADVANCED MICRO DEVICES INC": "Advanced Micro Devices"}
        for raw, n in cases.items():
            self.assertEqual(names.clean_title(raw), n)
        self.assertEqual(names.display_name("ZZZZ", "ACME WIDGETS HOLDINGS INC"), "Acme Widgets")


class Font(unittest.TestCase):
    def test_subset_small_and_covers_ui_text(self):
        p = os.path.join(ROOT, "assets", "Inter-subset.woff")
        self.assertLess(os.path.getsize(p), 120_000)
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            self.skipTest("fontTools not installed")
        cmap = TTFont(p).getBestCmap()
        for ch in "AF Strategic $0.9B −—·%":
            self.assertIn(ord(ch), cmap, ch)



class StaleFixture(unittest.TestCase):
    def test_stale_fixture_renders_tag(self):
        import tempfile

        import screener
        with open(os.path.join(ROOT, "fixtures", "stale_contract.json"), encoding="utf-8") as fh:
            c = json.load(fh)
        stale = sorted(r["ticker"] for r in c["companies"] if r.get("stale"))
        self.assertEqual(stale, ["JPM", "XOM"])
        out = os.path.join(tempfile.mkdtemp(), "d.html")
        screener.render(c, out)
        with open(out, encoding="utf-8") as fh:
            h = fh.read()
        self.assertIn('"stale": true', h)
        self.assertIn("r.stale?'<span class=\"tag stale\">Stale</span>'", h)
        self.assertIn("some data stale", h)


if __name__ == "__main__":
    unittest.main()


class CollapsedHeaderTest(unittest.TestCase):
    def setUp(self):
        self.t = Path(ROOT, "dashboard_template.html").read_text(encoding="utf-8")

    def test_collapsed_rules(self):
        t = self.t.replace(" ", "")
        self.assertIn(".compact#upd{display:none}", t)
        self.assertIn(".compact.dot:not(.stale){display:none}", t)
        self.assertRegex(t, r"\.small-title\{[^}]*text-overflow:ellipsis")
        self.assertRegex(t, r"\.small-title\{[^}]*min-width:0")

    def test_bar_solid_fallback(self):
        t = self.t.replace(" ", "")
        self.assertRegex(t, r"\.bar\{[^}]*background:var\(--bg\)")
        self.assertNotIn("backdrop-filter", t)

    def test_large_title_outside_header(self):
        head = self.t.split("<header", 1)[1].split("</header>", 1)[0]
        self.assertNotIn('id="large"', head)
        self.assertIn('id="large"', self.t)


LEGAL = (
    "For informational purposes only. Not investment advice and not a recommendation to buy, sell or hold any "
    "security. Figures are taken from company filings on SEC EDGAR and may be delayed, incomplete or inaccurate. "
    "AF Strategic Technologies is not affiliated with or endorsed by the U.S. SEC. Do your own research and "
    "consult a licensed financial advisor before making investment decisions."
)
KEY_PHRASES = ("For informational purposes only", "Not investment advice", "not a recommendation to buy, sell or hold",
               "SEC EDGAR", "not affiliated with or endorsed by the U.S. SEC", "licensed financial advisor")


def legal_text(html):
    """Full notice text as it sits in the DOM: both paragraphs, summary label excluded."""
    block = re.search(r'<div class="legal" id="legal">(.*?)</div>', html, re.S).group(1)
    block = re.sub(r"<summary>.*?</summary>", "", block)
    return " ".join(re.sub(r"<[^>]+>", " ", block).split())


class ComplianceNoticeTest(unittest.TestCase):
    def test_phone_collapse_keeps_text_and_tap_target(self):
        self.assertIn('<details class="legal-more" id="legal-more" open><summary>Read full notice</summary>', TPL)
        self.assertIn("For informational purposes only. Not investment advice", re.search(
            r'<p class="legal-1">(.*?)</p>', TPL).group(1))
        mq = TPL[TPL.index("@media (max-width:600px){.legal p"):]
        mq = mq[:mq.index("}}") + 2]
        self.assertIn(".legal-more summary{display:flex;align-items:center;min-height:44px", mq)
        self.assertIn(".legal-more summary{display:none}", TPL)  # desktop: no toggle, full text shown
        self.assertIn("matchMedia('(max-width:600px)').matches&&!P.has('notice'))$('legal-more').open=false", TPL)

    def test_exact_text_and_contrast(self):
        self.assertEqual(legal_text(TPL), LEGAL)
        self.assertGreaterEqual(contrast(_hex("#374151"), _hex("#FFFFFF")), 4.5)

    def test_rendered_pages_contain_phrases(self):
        sys.path.insert(0, ROOT)
        import tempfile

        import screener
        for fx in ("stale_contract.json", "edgecase_contract.json", None):
            path = os.path.join(ROOT, "fixtures", fx) if fx else os.path.join(ROOT, "out", "data.json")
            if not os.path.exists(path):
                continue
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            with tempfile.TemporaryDirectory() as d:
                out = os.path.join(d, "p.html")
                screener.render(data, out)
                html = Path(out).read_text(encoding="utf-8")
            self.assertEqual(legal_text(html), LEGAL, fx)
            for ph in KEY_PHRASES:
                self.assertIn(ph, html, f"{ph!r} missing in {fx or 'dashboard'}")
            self.assertIn('class="disc">Not investment advice', html)
