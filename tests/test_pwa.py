"""PWA bundle: manifest, icons, service worker, CSP hashes match the shipped inline script."""
import base64
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pwa"))
DIST = None  # set per test class: a private temp build, never the shared dist/


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    return struct.unpack(">II", head[16:24])


@unittest.skipUnless(os.path.exists(os.path.join(ROOT, "out", "data.json")), "needs out/data.json")
class PWABundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global DIST
        import build_dist
        cls.tmp = tempfile.mkdtemp()
        DIST = os.path.join(cls.tmp, "dist")
        cls.info = build_dist.build(os.path.join(ROOT, "out", "data.json"), dist=DIST, write_root_config=False)
        cls.html = Path(DIST, "index.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_every_precache_url_and_icon_exists_with_size(self):
        import build_dist
        self.assertEqual(build_dist.check_bundle(DIST), [])
        sw = Path(DIST, "sw.js").read_text(encoding="utf-8")
        pre = json.loads(re.search(r"const PRECACHE = (\[.*?\]);", sw).group(1))
        self.assertIn("/icons/icon-512.png", pre)
        self.assertIn("/icons/icon-maskable-512.png", pre)
        for url in pre:
            self.assertTrue(os.path.isfile(os.path.join(DIST, "index.html" if url == "/" else url.lstrip("/"))), url)

    def test_check_bundle_catches_missing_icon(self):
        import build_dist
        broken = os.path.join(self.tmp, "broken")
        shutil.copytree(DIST, broken)
        os.remove(os.path.join(broken, "icons", "icon-maskable-512.png"))
        problems = build_dist.check_bundle(broken)
        self.assertTrue(any("icon-maskable-512.png" in p for p in problems), problems)

    def test_shared_dist_is_complete_if_built(self):
        import build_dist
        shared = os.path.join(ROOT, "dist")
        if os.path.isdir(shared):
            self.assertEqual(build_dist.check_bundle(shared), [])

    def test_no_inline_style_attributes(self):
        self.assertIsNone(re.search(r"\sstyle=", self.html))
        self.assertNotIn("setAttribute('style'", self.html)
        self.assertNotIn("cssText", self.html)

    def test_files(self):
        for rel in ("index.html", "data.json", "manifest.webmanifest", "sw.js", "assets/Inter-subset.woff",
                    "icons/icon-192.png", "icons/icon-512.png", "icons/icon-maskable-512.png",
                    "icons/apple-touch-icon.png", "icons/favicon.ico", "icons/favicon.svg"):
            self.assertTrue(os.path.isfile(os.path.join(DIST, rel)), rel)

    def test_manifest_and_icons(self):
        m = json.loads(Path(DIST, "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual((m["name"], m["short_name"], m["start_url"], m["display"]),
                         ("Alam Fernandez Stock Screener", "AF Screener", "/", "standalone"))
        self.assertEqual((m["theme_color"], m["background_color"]), ("#FFFFFF", "#FFFFFF"))
        self.assertTrue(any(i["purpose"] == "maskable" for i in m["icons"]))
        for i in m["icons"]:
            w, h = png_size(os.path.join(DIST, i["src"].lstrip("/")))
            self.assertEqual(f"{w}x{h}", i["sizes"])
        self.assertEqual(png_size(os.path.join(DIST, "icons/apple-touch-icon.png")), (180, 180))

    def test_head_tags(self):
        for tag in ('<link rel="manifest" href="/manifest.webmanifest">', 'rel="apple-touch-icon"',
                    'name="apple-mobile-web-app-capable" content="yes"', 'name="apple-mobile-web-app-title"',
                    '<meta name="color-scheme" content="light">', "const PWA=true;"):
            self.assertIn(tag, self.html)
        self.assertNotIn("data:image/svg+xml", self.html.split("</head>")[0].split("<style>")[0])

    def test_sw_versioned_network_first_data(self):
        sw = Path(DIST, "sw.js").read_text(encoding="utf-8")
        self.assertIn(f"const VERSION = '{self.info['version']}'", sw)
        self.assertIn("'x-sw-cache': 'fallback'", sw)
        self.assertIn("url.pathname === '/data.json'", sw)

    def test_csp_hashes_match_inline_scripts(self):
        fb = self.info["firebase"]["hosting"]
        hdrs = {h["key"]: h["value"] for r in fb["headers"] if r["source"] == "**" for h in r["headers"]}
        csp = hdrs["Content-Security-Policy"]
        self.assertNotIn("unsafe-inline", csp)
        self.assertNotIn("unsafe-hashes", csp)
        for tag in ("script", "style"):
            directive = csp.split(f"{tag}-src")[1].split(";")[0]
            for s in re.findall(rf"<{tag}>(.*?)</{tag}>", self.html, re.S):
                digest = base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
                self.assertIn(f"'sha256-{digest}'", directive)
        root_rule = [r for r in fb["headers"] if r["source"] == "/"][0]
        self.assertEqual(root_rule["headers"], [{"key": "Cache-Control", "value": "no-cache"}])
        self.assertEqual(hdrs["Referrer-Policy"], "no-referrer")
        self.assertEqual(hdrs["X-Content-Type-Options"], "nosniff")
        sw_rule = [r for r in fb["headers"] if r["source"] == "/sw.js"][0]
        self.assertEqual(sw_rule["headers"][0], {"key": "Cache-Control", "value": "no-cache"})

    def test_notice_full_text_in_dist(self):
        from test_design import LEGAL, legal_text
        self.assertEqual(legal_text(self.html), LEGAL)
