"""v2 browser end-to-end tests against dist-v2 served with the production headers (CSP included).
Requires Playwright + Chromium (SCREENER_PY venv) and a built dist-v2.
Skips with a reason when a prerequisite is absent; set SCREENER_E2E=skip to skip explicitly."""
import json
import os
import socket
import subprocess
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    from playwright.sync_api import sync_playwright
    HAVE = True
except ImportError:
    HAVE = False
SKIP = os.environ.get("SCREENER_E2E") == "skip"


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


@unittest.skipIf(SKIP, "e2e explicitly skipped")
class E2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not HAVE:
            raise unittest.SkipTest("playwright not installed")
        meta_path = os.path.join(ROOT, "dist-v2", "u", "meta.json")
        if not os.path.isfile(meta_path):
            raise unittest.SkipTest("dist-v2 not built")
        cls.port = free_port(); cls.U = f"http://127.0.0.1:{cls.port}"
        cls.srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "pwa", "serve_v2.py"), str(cls.port)])
        try:
            for _ in range(50):
                try:
                    socket.create_connection(("127.0.0.1", cls.port), .2).close(); break
                except OSError:
                    time.sleep(.1)
            else:
                raise AssertionError("serve_v2.py did not start")
            try:
                cls.pw = sync_playwright().start(); cls.b = cls.pw.chromium.launch()
            except Exception as e:
                msg = str(e).lower()
                if "executable doesn't exist" in msg or "playwright install" in msg:
                    raise unittest.SkipTest(f"playwright browser not installed: {e}") from e
                raise
            cls.meta = json.load(open(meta_path))
        except BaseException:
            cls.srv.terminate()
            raise

    @classmethod
    def tearDownClass(cls):
        cls.b.close(); cls.pw.stop(); cls.srv.terminate()

    def page(self, mobile=False):
        ctx = self.b.new_context(viewport={"width": 390, "height": 844} if mobile else {"width": 1440, "height": 900}, is_mobile=mobile, has_touch=mobile, accept_downloads=True)
        pg = ctx.new_page(); pg.errs = []
        pg.on("console", lambda m: m.type == "error" and pg.errs.append(m.text)); pg.on("pageerror", lambda e: pg.errs.append(str(e)))
        pg.add_init_script("document.addEventListener('securitypolicyviolation', e => console.error('CSP ' + e.violatedDirective + ' ' + e.blockedURI))")
        self.addCleanup(ctx.close); return pg

    def home(self, pg, qs=""):
        pg.goto(self.U + "/" + qs); pg.wait_for_selector("#tb tr[data-cik]"); return pg

    def count(self, pg):
        return int(pg.inner_text("#cnt").split()[0].replace(",", ""))

    def test_loads_all_filers_virtualized_fast(self):
        pg = self.home(self.page())
        self.assertEqual(self.count(pg), self.meta["screenable"])
        self.assertLess(pg.locator("#tb tr[data-cik]").count(), 80)
        ms = pg.evaluate("window.__screener.ms"); self.assertLess(ms, 60)
        pg.locator("#tw").evaluate("e => e.scrollTop = 58 * 2000"); time.sleep(.3)
        self.assertGreater(pg.locator("#tb tr[data-cik]").count(), 5)
        self.assertEqual(pg.errs, [])

    def test_typeahead_all_sec_tickers(self):
        pg = self.home(self.page())
        pg.fill("#q", "tesla"); pg.wait_for_selector("#omni-list li[data-c]")
        self.assertIn("TSLA", pg.inner_text("#omni-list"))
        pg.keyboard.press("Enter"); pg.wait_for_selector(".dh h1")
        self.assertIn("Tesla", pg.inner_text(".dh h1"))
        self.assertIn("#/c/0001318605", pg.url)

    def test_uncovered_filer_has_edgar_fallback(self):
        pg = self.page(); pg.goto(self.U + "/#/c/0000000001"); pg.wait_for_selector(".empty a.btn.pri")
        self.assertIn("sec.gov", pg.get_attribute(".empty a.btn.pri", "href"))

    def test_filter_builder_url_state_and_validation(self):
        pg = self.home(self.page()); n0 = self.count(pg)
        pg.select_option("#addf", "g"); pg.fill("#fmin-g", "20"); time.sleep(.4)
        n1 = self.count(pg); self.assertLess(n1, n0); self.assertIn("f=g%3A20%3A", pg.url)
        pg.select_option("#addf", "rev"); pg.fill("#fmin-rev", "1B"); time.sleep(.4)
        n2 = self.count(pg); self.assertLess(n2, n1)
        url = pg.url; pg2 = self.page(); pg2.goto(url); pg2.wait_for_selector("#cnt")
        time.sleep(.3); self.assertEqual(self.count(pg2), n2)
        pg.fill("#fmax-rev", "abc"); time.sleep(.2)
        self.assertEqual(pg.get_attribute("#fmax-rev", "aria-invalid"), "true")

    def test_presets_sectors_sort(self):
        pg = self.home(self.page())
        pg.click("[data-p=piotroski]"); time.sleep(.2)
        n = self.count(pg); self.assertGreater(n, 10); self.assertLess(n, self.meta["screenable"])
        pg.click("[data-s=Technology]"); time.sleep(.2); self.assertLess(self.count(pg), n)
        pg.click("[data-sort=om]"); time.sleep(.2)
        self.assertEqual(pg.get_attribute("th[aria-sort]", "aria-sort"), "descending")
        vals = pg.evaluate("[...document.querySelectorAll('#tb tr[data-cik]')].slice(0,5).map(r => r.dataset.cik)")
        self.assertEqual(len(vals), 5)

    def test_watchlist_persists_and_compare(self):
        pg = self.home(self.page())
        stars = pg.locator("#tb [data-wl]"); stars.nth(0).click(); stars.nth(1).click()
        self.assertEqual(pg.inner_text("#wl-count"), "2")
        pg.reload(); pg.wait_for_selector("#tb tr[data-cik]"); self.assertEqual(pg.inner_text("#wl-count"), "2")
        pg.goto(self.U + "/#/watchlist"); pg.wait_for_selector("#wl tr[data-cik]")
        self.assertEqual(pg.locator("#wl tr[data-cik]").count(), 2)
        pg.click("#wl-cmp"); pg.wait_for_selector(".cmp-tbl")
        self.assertGreaterEqual(pg.locator(".cmp-tbl tbody tr:not(.grp)").count(), 40)
        self.assertGreater(pg.locator(".cmp-tbl td.best").count(), 10)

    def test_csv_export(self):
        pg = self.home(self.page()); pg.click("[data-p=large]"); time.sleep(.2); n = self.count(pg)
        with pg.expect_download() as d:
            pg.click("#csv")
        txt = open(d.value.path(), encoding="utf-8-sig").read().splitlines()
        self.assertTrue(txt[0].startswith("Ticker,Company,CIK"))
        self.assertEqual(len([l for l in txt[1:] if l and not l.startswith(('"Source', '"For informational'))]), n)
        self.assertGreaterEqual(len(txt[0].split(",")), 47)

    def test_company_page_depth_and_reasons(self):
        pg = self.page(); self.home(pg, "#/?f=om:30:")
        pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#mainchart svg")
        self.assertGreaterEqual(pg.locator("#mainchart rect.bar[data-u*='sec.gov/Archives']").count(), 10)
        self.assertEqual(pg.locator("#mainchart svg a").count(), 0)  # v2r8: one chart control, no per-bar links
        self.assertIn("sec.gov/Archives", pg.get_attribute("#mainchart .bc-open", "href"))
        self.assertIn("Against your current screen", pg.inner_text("main"))
        self.assertEqual(pg.locator("#q-h ~ * , .checks").count() >= 1, True)
        self.assertGreaterEqual(pg.locator(".ratios .ratio").count(), 25)
        for k in ("ni", "fcf", "eps", "q_rev"):
            pg.click(f"#seg [data-k={k}]"); self.assertGreater(pg.locator("#mainchart rect.bar").count(), 3, k)
        self.assertGreater(pg.locator(".peers tr[data-cik]").count(), 2)
        self.assertIn("own-disp", pg.inner_html("main"))
        self.assertEqual(pg.errs, [])

    def test_legal_pages(self):
        pg = self.page()
        for k in ("terms", "privacy", "disclosures"):
            pg.goto(self.U + f"/#/legal/{k}"); pg.wait_for_selector(".legal h1")
            t = pg.inner_text(".legal").lower(); self.assertGreater(len(t), 600); self.assertNotIn("lorem", t)

    def test_accessibility_axe(self):
        try:
            from axe_playwright_python.sync_playwright import Axe
        except ImportError:
            self.skipTest("axe not installed")
        pg = self.home(self.page())
        for url in ("/", "/#/c/0000320193", "/#/legal/terms"):
            pg.goto(self.U + url); time.sleep(1)
            v = [x for x in Axe().run(pg).response["violations"] if x["impact"] in ("serious", "critical")]
            self.assertEqual(v, [], url + " " + "; ".join(f"{x['id']}: {x['nodes'][0]['target']}" for x in v))

    def test_keyboard_shortcut_and_combobox(self):
        pg = self.home(self.page()); pg.click("body"); pg.keyboard.press("/")
        self.assertEqual(pg.evaluate("document.activeElement.id"), "q")
        pg.keyboard.type("NVDA"); pg.wait_for_selector("#omni-list li[data-c]")
        self.assertEqual(pg.get_attribute("#omni", "aria-expanded"), "true")
        pg.keyboard.press("ArrowDown"); self.assertTrue(pg.get_attribute("#q", "aria-activedescendant"))
        pg.keyboard.press("Escape"); self.assertEqual(pg.get_attribute("#omni", "aria-expanded"), "false")

    def test_offline_reload(self):
        pg = self.home(self.page()); pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#mainchart svg")
        pg.evaluate("navigator.serviceWorker.ready"); time.sleep(1.5); pg.goto(self.U + "/"); pg.wait_for_selector("#tb tr[data-cik]"); time.sleep(.5)
        pg.context.set_offline(True)
        pg.reload(); pg.wait_for_selector("#tb tr[data-cik]", timeout=8000)
        pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#mainchart svg", timeout=8000)
        pg.context.set_offline(False)

    def test_mobile_layout(self):
        pg = self.page(mobile=True); pg.goto(self.U + "/"); pg.wait_for_selector("#cards .mcard")
        self.assertFalse(pg.evaluate("document.documentElement.scrollWidth > innerWidth + 1"))
        self.assertLess(pg.locator("#cards .mcard").count(), 60)
        for w in (360, 390, 430):
            pg.set_viewport_size({"width": w, "height": 844})
            for path, sel in self.TAP_PAGES:
                pg.goto(self.U + path); pg.wait_for_selector(sel); pg.wait_for_timeout(700)  # let view fade-in transforms settle
                pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)"); pg.wait_for_timeout(150)
                self.assertEqual(pg.evaluate(self.TAPSCAN), [], f"{path} {w}")
            pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#q-h"); pg.wait_for_timeout(700)
            z = pg.locator(".zone")
            if z.count():
                z.scroll_into_view_if_needed(); z.click(); bb = pg.locator("#zone-tip").bounding_box()
                self.assertGreaterEqual(bb["x"], 8, f"tip left {w}"); self.assertLessEqual(bb["x"] + bb["width"], w - 8, f"tip right {w}")
                pg.keyboard.press("Escape")

    TAP_PAGES = (("/", "#cards .mcard"), ("/#/c/0000320193", "#mainchart .bc-ctl"), ("/#/c/0000019617", "#mainchart .bc-ctl"),
                 ("/#/compare?c=0000320193,0000789019", ".cmp-tbl"), ("/#/legal/terms", ".legal-nav"), ("/#/legal/privacy", ".legal-nav"),
                 ("/#/legal/disclosures", ".legal-nav"))
    # Full page, every interactive target (links, buttons, fields, summaries, role=button/slider, focusable controls, chart controls, svg links).
    # WCAG 2.5.8: a target passes if >=24x24, or if a 24px circle on its centre touches no other target and no other undersized target's circle.
    TAPSCAN = """(() => { const q = 'a[href],button,input:not([type=hidden]),select,textarea,summary,[role=button],[role=slider],[role=link],[tabindex]:not([tabindex="-1"]),.bc-ctl,svg a';
      const els = [...document.querySelectorAll(q)].filter(e => e.checkVisibility() && !e.closest('[hidden],[inert]')).map(e => [e, e.getBoundingClientRect()]).filter(([e, r]) => r.width && r.height);
      const small = els.filter(([e, r]) => r.width < 24 || r.height < 24), C = r => [r.left + r.width / 2, r.top + r.height / 2];
      const dRect = ([x, y], r) => Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom));
      return small.filter(([e, r]) => { const c = C(r); return els.some(([o, q2]) => o !== e && !o.contains(e) && !e.contains(o) && (dRect(c, q2) < 12 || (small.some(s => s[0] === o) && Math.hypot(c[0] - C(q2)[0], c[1] - C(q2)[1]) < 24))); })
        .map(([e, r]) => `${e.tagName}.${e.className.baseVal ?? e.className} ${Math.round(r.width)}x${Math.round(r.height)} ${(e.textContent || '').trim().slice(0, 30)}`); })()"""

    def test_chart_control_keyboard_and_tap(self):
        for w, mobile in ((390, True), (1280, False)):
            pg = self.page(mobile=mobile); pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#mainchart .bc-ctl")
            ctl = pg.locator("#mainchart .bc-ctl"); n = int(ctl.get_attribute("data-n"))
            self.assertEqual(ctl.get_attribute("role"), "slider"); self.assertEqual(ctl.get_attribute("tabindex"), "0")
            self.assertEqual(int(ctl.get_attribute("aria-valuenow")), n)
            ctl.focus(); pg.keyboard.press("ArrowLeft"); pg.keyboard.press("ArrowLeft")
            self.assertEqual(int(ctl.get_attribute("aria-valuenow")), n - 2)
            sel = pg.locator("#mainchart rect.bar.sel"); self.assertEqual(sel.count(), 1)
            self.assertEqual(pg.get_attribute("#mainchart .bc-open", "href"), sel.get_attribute("data-u"))
            self.assertEqual(pg.inner_text("#mainchart .bc-v"), sel.get_attribute("data-l"))
            pg.keyboard.press("Home"); self.assertEqual(ctl.get_attribute("aria-valuenow"), "1")
            b = pg.locator("#mainchart rect.hit").nth(3).bounding_box(); ctl.scroll_into_view_if_needed(); b = pg.locator("#mainchart rect.hit").nth(3).bounding_box()
            pg.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            self.assertEqual(ctl.get_attribute("aria-valuenow"), "4")
            ob = pg.locator("#mainchart .bc-open").bounding_box(); self.assertGreaterEqual(ob["height"], 44)
            self.assertEqual(pg.errs, [])

    def test_keyboard_jk_enter_escape(self):
        pg = self.home(self.page()); pg.click("h1")
        pg.keyboard.press("j"); pg.keyboard.press("j"); pg.keyboard.press("k")
        first = pg.evaluate("window.__screener.rows[window.__screener.view[0]][0]")
        self.assertEqual(pg.get_attribute("#tb tr.kb", "data-cik"), first)
        pg.keyboard.press("Enter"); pg.wait_for_selector(".dh h1"); self.assertIn(f"#/c/{first}", pg.url)
        pg.keyboard.press("Escape"); pg.wait_for_selector("#tb tr[data-cik]"); self.assertNotIn("/c/", pg.url)
        pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector(".dh h1"); pg.keyboard.press("Escape")
        pg.wait_for_selector("#tb tr[data-cik]")

    def test_density_frozen_column_sparkline(self):
        pg = self.home(self.page())
        h0 = pg.locator("#tb tr[data-cik]").first.bounding_box()["height"]
        pg.click(".dens [data-d=compact]"); time.sleep(.2)
        h1 = pg.locator("#tb tr[data-cik]").first.bounding_box()["height"]; self.assertLess(h1, h0)
        self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('#tb td.fz')).position"), "sticky")
        self.assertGreater(pg.locator("#tb svg.spark").count(), 5)
        pg.reload(); pg.wait_for_selector("#tb tr[data-cik]"); self.assertTrue(pg.evaluate("document.body.classList.contains('compact')"))


    def test_morgan_rereview(self):
        pg = self.home(self.page())
        self.assertEqual(pg.evaluate("document.querySelectorAll('#th th')[1].textContent.trim()"), "Revenue trend")
        self.assertEqual(pg.evaluate("document.querySelector('#tb tr[data-cik]').children[1].querySelector('svg.spark') !== null"), True)
        pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector(".dh h1")
        st = pg.evaluate("document.querySelector('[aria-labelledby=mg-h]').innerHTML.toUpperCase()")
        for c in ("#0F172A", "#2563EB", "#9CA3AF"): self.assertIn(c.upper(), st)
        m = self.page(mobile=True); m.goto(self.U + "/"); m.wait_for_selector(".eyebrow .chip-m")
        chip = m.locator(".eyebrow").first
        self.assertRegex(chip.inner_text().strip(), r"^SEC data · [A-Z][a-z]{2} \d{1,2}, \d{4}$")
        self.assertIn("newest 10-K filed", chip.get_attribute("title"))

    OVER = """[...document.querySelectorAll('main *')].filter(e => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.right > innerWidth + 1 || r.left < -1) && !e.closest('.seg, .tbl-wrap, .kpis, .vt, .cmp-tbl') }).map(e => e.tagName + '.' + e.className).slice(0, 5)"""

    def test_parker_d1_no_overflow_390(self):
        for path, sel in (("/#/c/0001018724", "#mainchart svg"), ("/#/c/0000320193", "#mainchart svg"), ("/", "#cards .mcard"), ("/#/compare?c=0000320193,0000789019", ".cmp-tbl")):
            pg = self.page(mobile=True); pg.goto(self.U + path); pg.wait_for_selector(sel); time.sleep(.4)
            self.assertEqual(pg.evaluate(self.OVER), [], path)
            if "/c/" in path:
                self.assertLessEqual(pg.evaluate("document.querySelector('.d-grid .span2').getBoundingClientRect().right"), 390)
                self.assertLessEqual(pg.evaluate("document.querySelector('#mainchart svg').getBoundingClientRect().width"), 352)
                sg = pg.evaluate("(s => [getComputedStyle(s).overflowX, s.scrollWidth > s.clientWidth])(document.querySelector('#seg'))")
                self.assertEqual(sg, ["auto", True])
                self.assertNotEqual(pg.evaluate("getComputedStyle(document.querySelector('.seg-sc'), '::after').content"), "none")
                pg.evaluate("(s => s.scrollLeft = s.scrollWidth)(document.querySelector('#seg'))"); time.sleep(.2)
                self.assertTrue(pg.evaluate("document.querySelector('.seg-sc').classList.contains('end')"))

    def test_parker_d2_kpi_padding_390(self):
        pg = self.page(mobile=True); pg.goto(self.U + "/#/c/0001018724"); pg.wait_for_selector(".d-kpis .kpi")
        gap = pg.evaluate("(c => document.querySelector('.d-kpis .kpi .l').getBoundingClientRect().left - c.getBoundingClientRect().left)(document.querySelector('.d-kpis').closest('.panel'))")
        self.assertGreaterEqual(gap, 16)

    def test_parker_d3_header_single_row_with_badge(self):
        for w in (390, 360):
            ctx = self.b.new_context(viewport={"width": w, "height": 844}, is_mobile=True, has_touch=True); self.addCleanup(ctx.close); pg = ctx.new_page()
            pg.goto(self.U + "/#/compare?c=0000320193,0000789019"); pg.wait_for_selector(".cmp-tbl"); pg.goto(self.U + "/#/"); pg.wait_for_selector("#cards .mcard")
            self.assertTrue(pg.is_visible("#cmp-count"))
            a, n = pg.evaluate("[document.querySelector('#acct').getBoundingClientRect().top, document.querySelector('.nav').getBoundingClientRect().top]")
            self.assertLess(abs(a - n), 8, w)
            self.assertLessEqual(pg.evaluate("document.querySelector('.top').getBoundingClientRect().height"), 120, w)

    def test_parker_d4_watchlist_one_line_390(self):
        pg = self.page(mobile=True); pg.goto(self.U + "/#/c/0001018724"); pg.wait_for_selector("#d-wl")
        self.assertLessEqual(pg.evaluate("document.querySelector('#d-wl').getBoundingClientRect().height"), 44)
        self.assertIn("watchlist", pg.locator("#d-wl").evaluate("b => b.textContent").lower())
        pg.click("#d-wl"); self.assertLessEqual(pg.evaluate("document.querySelector('#d-wl').getBoundingClientRect().height"), 44)

    def test_parker_d5_offline_label_on_reload(self):
        ctx = self.b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True); self.addCleanup(ctx.close); pg = ctx.new_page()
        pg.goto(self.U + "/"); pg.wait_for_selector("#cards .mcard"); pg.evaluate("navigator.serviceWorker.ready.then(() => 1)"); pg.reload(); pg.wait_for_selector("#cards .mcard"); pg.wait_for_function("!!navigator.serviceWorker.controller", timeout=15000); time.sleep(.5)
        self.assertFalse(pg.is_visible("#netst"))
        ctx.set_offline(True); pg.reload(); pg.wait_for_selector("#cards .mcard")
        self.assertTrue(pg.evaluate("document.body.classList.contains('offline') && !document.querySelector('#netst').hidden"))
        self.assertIn("Offline", pg.evaluate("getComputedStyle(document.querySelector('.chip-m'), '::after').content"))
        self.assertLessEqual(pg.evaluate("document.querySelector('.top').getBoundingClientRect().height"), 120)
        ctx.set_offline(False); pg.evaluate("dispatchEvent(new Event('online'))"); time.sleep(.2); self.assertFalse(pg.evaluate("document.body.classList.contains('offline')"))
        d = self.page(); d.context.set_offline(False); d.goto(self.U + "/"); d.wait_for_selector("#tb tr[data-cik]"); d.evaluate("navigator.serviceWorker.ready.then(() => 1)"); d.reload(); d.wait_for_function("!!navigator.serviceWorker.controller", timeout=15000)
        d.context.set_offline(True); d.reload(); d.wait_for_selector("#tb tr[data-cik]"); self.assertTrue(d.is_visible("#netst")); self.assertIn("Offline", d.inner_text("#netst"))

    LBL = """sel => { const box = document.querySelector(sel); const ts = [...box.querySelectorAll('svg text')].filter(t => t.getBoundingClientRect().height > 0); const rs = ts.map(t => t.getBoundingClientRect());
      let ov = 0; for (let i = 0; i < rs.length; i++) for (let j = i + 1; j < rs.length; j++) { const a = rs[i], b = rs[j]; if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) ov++; }
      return { n: ts.length, min: Math.min(...rs.map(r => r.height)), fs: Math.min(...ts.map(t => parseFloat(getComputedStyle(t).fontSize) * t.getBoundingClientRect().height / t.getBBox().height)), ov, w: box.querySelector('svg').getBoundingClientRect().width, cw: box.querySelector('.rchart').clientWidth } }"""

    def test_parker_n1_chart_labels_readable_on_phones(self):
        for w in (360, 390, 430):
            ctx = self.b.new_context(viewport={"width": w, "height": 900}, is_mobile=True, has_touch=True); self.addCleanup(ctx.close); pg = ctx.new_page()
            for cik in ("0001018724", "0000320193"):
                pg.goto(self.U + "/#/c/" + cik); pg.wait_for_selector("#mainchart svg text"); pg.wait_for_selector("[aria-labelledby=mg-h] svg text"); time.sleep(.3)
                for sel in ("#mainchart", "[aria-labelledby=mg-h]"):
                    r = pg.evaluate(self.LBL, sel); tag = f"{w} {cik} {sel}"
                    self.assertGreater(r["n"], 4, tag); self.assertGreaterEqual(r["min"], 10, tag); self.assertGreaterEqual(r["fs"], 10, tag)
                    self.assertEqual(r["ov"], 0, tag); self.assertLess(abs(r["w"] - r["cw"]), 2, tag)
                pg.click("#seg [data-k=q_rev]"); time.sleep(.2)
                r = pg.evaluate(self.LBL, "#mainchart"); self.assertGreaterEqual(r["min"], 10); self.assertEqual(r["ov"], 0, f"{w} {cik} quarterly")

    VLC = """() => { const box = document.querySelector('#mainchart'); const ts = [...box.querySelectorAll('svg text')].filter(t => t.getBoundingClientRect().height > 0).map(t => [t.classList.contains('vl'), t.getBoundingClientRect(), t.textContent]);
 const bad = []; ts.forEach(([v, a, ta], i) => { if (!v) return; ts.forEach(([v2, b, tb], j) => { if (i === j || (v2 && j < i)) return; if (a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5) bad.push(ta + '×' + tb); }); });
 const svg = box.querySelector('svg').getBoundingClientRect(); return { n: ts.filter(t => t[0]).length, bad, out: ts.filter(t => t[0] && (t[1].bottom > svg.bottom + .5 || t[1].top < svg.top - .5)).length, neg: [...box.querySelectorAll('rect.bar')].length }; }"""

    def test_parker_n2_value_labels_never_collide(self):
        for w in (360, 390, 430, 1440):
            ctx = self.b.new_context(viewport={"width": w, "height": 900}, is_mobile=w < 800, has_touch=w < 800); self.addCleanup(ctx.close); pg = ctx.new_page()
            for cik in ("0001018724", "0000034088"):
                pg.goto(self.U + "/#/c/" + cik); pg.wait_for_selector("#mainchart svg text")
                for k in ("rev", "ni", "fcf", "eps"):
                    pg.click(f"#seg [data-k={k}]"); time.sleep(.12)
                    r = pg.evaluate(self.VLC); tag = f"{w} {cik} {k}"
                    self.assertGreaterEqual(r["n"], 1, tag); self.assertEqual(r["bad"], [], tag); self.assertEqual(r["out"], 0, tag)
                    self.assertIsNotNone(pg.query_selector("#mainchart text.vl.last"), tag)

    def test_casey_notice_and_neutral_scores(self):
        from test_v2 import NOTICE
        pg = self.home(self.page())
        self.assertEqual(pg.inner_text("#legal-n").strip(), NOTICE); self.assertTrue(pg.is_visible("#legal-n"))
        self.assertGreaterEqual(float(pg.evaluate("getComputedStyle(document.querySelector('#legal-n')).fontSize")[:-2]), 14)
        with pg.expect_download() as dl: pg.click("#csv")
        self.assertIn(NOTICE, open(dl.value.path(), encoding="utf-8").read())
        for cik in ("0000320193", "0000034088"):
            pg.goto(self.U + "/#/c/" + cik); pg.wait_for_selector("#q-h")
            self.assertEqual(pg.inner_text("#legal-c").strip(), NOTICE)
            pill = pg.locator("[aria-labelledby=q-h] .pill").first
            self.assertEqual(pill.evaluate("e => getComputedStyle(e).backgroundColor"), "rgb(242, 243, 245)")
            self.assertEqual(pg.locator("[aria-labelledby=q-h] .up, [aria-labelledby=q-h] .down").count(), 0)
            cols = set(pg.evaluate("[...document.querySelectorAll('[aria-labelledby=q-h] li, [aria-labelledby=q-h] li svg, [aria-labelledby=q-h] .ratio b')].map(e => getComputedStyle(e).color)"))
            for c in cols:
                r, g, b = [int(x) for x in c[c.index("(") + 1:c.index(")")].split(",")[:3]]
                self.assertLess(max(r, g, b) - min(r, g, b), 40, c)  # greys only, no green/red coding
        pg.goto(self.U + "/#/legal/disclosures"); pg.wait_for_selector("#legal-d"); self.assertEqual(pg.inner_text("#legal-d").strip(), NOTICE)
        m = self.page(mobile=True); m.goto(self.U + "/"); m.wait_for_selector("#legal-m summary")
        self.assertEqual(m.inner_text("#legal-m summary").strip(), "For informational purposes only. Not investment advice and not a recommendation to buy, sell or hold any security.")
        self.assertGreaterEqual(m.locator("#legal-m summary").bounding_box()["height"], 44)
        self.assertIn("Not investment advice", m.inner_text(".hero details.notice-m:not(#legal-m) summary"))
        m.click("#legal-m summary"); self.assertEqual(" ".join(m.inner_text("#legal-m").split()), NOTICE)

    def test_waitlist_flag_off_renders_nothing(self):
        for mob in (False, True):
            pg = self.page(mobile=mob); pg.goto(self.U + "/"); pg.wait_for_selector("#tb tr[data-cik], #cards .mcard")
            self.assertEqual(pg.locator(".pro, #pro-f, #pro-e").count(), 0)
            self.assertFalse(pg.evaluate("[...document.scripts].some(s => s.src.includes('waitlist'))"))
            self.assertNotIn("waitlist", pg.content().lower())

    def test_altman_zone_tooltip_and_neutral(self):
        Z = "Altman Z-score zone, a statistical model from filed financials, not a prediction, rating or recommendation."
        pg = self.page(); seen = 0
        for cik in ("0000320193", "0001018724", "0000789019", "0000104169"):
            pg.goto(self.U + "/#/c/" + cik); pg.wait_for_selector("#q-h")
            if pg.locator(".zone").count():
                seen += 1
                self.assertEqual(pg.inner_text("#zone-tip").strip(), Z); self.assertFalse(pg.is_visible("#zone-tip"))
                self.assertEqual(pg.evaluate("document.querySelector('.zone').tagName"), "BUTTON")
                pg.click(".zone"); self.assertTrue(pg.is_visible("#zone-tip")); self.assertEqual(pg.get_attribute(".zone", "aria-expanded"), "true")
                pg.keyboard.press("Escape"); self.assertFalse(pg.is_visible("#zone-tip"))
                pg.focus(".zone"); pg.keyboard.press("Enter"); self.assertTrue(pg.is_visible("#zone-tip")); pg.keyboard.press("Escape")
                self.assertEqual(pg.inner_text("#zone-fn").strip(), "* " + Z)
                c = pg.evaluate("getComputedStyle(document.querySelector('.zone')).color")
                r, g, b = [int(x) for x in c[c.index("(") + 1:c.index(")")].split(",")[:3]]; self.assertLess(max(r, g, b) - min(r, g, b), 40, c)
        self.assertGreater(seen, 0)
        pg.goto(self.U + "/"); pg.wait_for_selector("#tb tr[data-cik]")
        self.assertNotIn("zone", pg.inner_text("#th").lower()); self.assertNotIn("zone", pg.inner_text("#addf").lower())

    def test_design_tokens(self):
        pg = self.home(self.page())
        self.assertEqual(pg.evaluate("getComputedStyle(document.body).backgroundColor"), "rgb(255, 255, 255)")
        self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('.top')).backgroundColor"), "rgb(255, 255, 255)")
        self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('#tb .logo')).backgroundColor"), "rgb(242, 243, 245)")
        self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('.hero')).backgroundImage"), "none")
        self.assertEqual(pg.evaluate("getComputedStyle(document.querySelector('.hero'), '::after').display"), "none")
        self.assertTrue(pg.evaluate("document.getElementById('acct-av').hidden"))

    def test_neutral_pill_for_zero(self):
        pg = self.page(mobile=True); pg.goto(self.U + "/"); pg.wait_for_selector("#cards .mcard")
        bad = pg.evaluate("[...document.querySelectorAll('#cards .pill')].filter(p => /^(0\\.0%|—)$/.test(p.textContent.trim()) && (p.classList.contains('up') || p.classList.contains('down'))).length")
        self.assertEqual(bad, 0)

    def test_mobile_results_above_fold(self):
        pg = self.page(mobile=True); pg.goto(self.U + "/"); pg.wait_for_selector("#cards .mcard")
        self.assertLess(pg.locator("#cards .mcard").first.bounding_box()["y"], 844)
        self.assertFalse(pg.evaluate("document.getElementById('fdet').open"))
        self.assertTrue(pg.locator(".notice-m summary").first.is_visible())
        pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#mainchart svg")
        self.assertEqual(pg.evaluate("[...document.querySelectorAll('.fold')].filter(d => d.open).length"), 0)

    def test_chart_latest_bar_accent(self):
        pg = self.page(); pg.goto(self.U + "/#/c/0000320193"); pg.wait_for_selector("#mainchart svg")
        fills = pg.evaluate("[...document.querySelectorAll('#mainchart rect.bar')].map(r => r.getAttribute('fill'))")
        self.assertEqual(set(fills[:-1]), {"#D9DCE1"}); self.assertNotEqual(fills[-1], "#D9DCE1")
        self.assertGreater(pg.locator("#mainchart text.vl").count(), 5)

    def test_account_dialog_device_mode(self):
        pg = self.home(self.page()); pg.click("#acct"); pg.wait_for_selector("#auth[open]")
        self.assertIn("This device", pg.inner_text("#auth"))


if __name__ == "__main__":
    unittest.main()
