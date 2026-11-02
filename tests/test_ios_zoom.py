"""WK-1 regression: iOS Safari zooms on focus if form controls are <16px."""
import os, re, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def rd(p): return open(os.path.join(ROOT, p), encoding="utf-8").read()
RX = re.compile(r"@media\s*\(max-width:\s*767\.98px\)\s*\{\s*input,\s*select,\s*textarea\s*\{\s*font-size:\s*(\d+)px\s*!important")
class IOSZoom(unittest.TestCase):
    def _check(self, txt):
        m = RX.search(txt); self.assertIsNotNone(m); self.assertGreaterEqual(int(m.group(1)), 16)
        self.assertEqual(txt.rstrip().count("@media"), txt.count("@media"))
    def test_app_css(self):
        css = rd("web/src/app.css"); self._check(css)
        # rule must come after every other font-size rule so it wins the cascade
        self.assertGreater(css.rfind("767.98px"), css.rfind("font-size:15px"))
    def test_template(self): self._check(rd("dashboard_template.html"))
    def test_viewport_not_locked(self):
        for p in ("web/src/index.html", "dashboard_template.html"):
            t = rd(p); self.assertNotIn("maximum-scale", t); self.assertNotIn("user-scalable", t)
if __name__ == "__main__": unittest.main()

class LightOnly(unittest.TestCase):
    def test_no_dark_styling(self):
        for p in ("web/src/app.css", "web/src/index.html", "web/src/app.js", "dashboard_template.html"):
            t = rd(p).lower()
            self.assertNotIn("prefers-color-scheme", t, p); self.assertNotIn("dark", t, p)
        self.assertIn("color-scheme:light", rd("web/src/app.css").replace(" ", ""))
