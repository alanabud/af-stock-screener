"""Build the v2 app (all-filer screener) into dist-v2/ atomically. Nothing is deployed.

  python3 pwa/build_v2.py [data_dir=out/u] [--cloud]

--cloud adds the Firebase Auth/Firestore origins to the CSP and copies firebase-config.json (only after
Auth + Firestore are enabled in the project with Alam's go). Without it the app runs in device-workspace mode.
Hosting config is written to firebase.v2.json (the live firebase.json for build 6 is left untouched).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pwa"))
from build_dist import MANIFEST, check_bundle  # noqa: E402

WEB = os.path.join(ROOT, "web")
PROJECT = "af-stock-screener"
FIREBASE_ORIGINS = {
    "connect": ["https://identitytoolkit.googleapis.com", "https://securetoken.googleapis.com", "https://firestore.googleapis.com"],
    "frame": [f"https://{PROJECT}.firebaseapp.com"],
    "script": ["https://apis.google.com"],
}


def csp(cloud: bool) -> str:
    c = FIREBASE_ORIGINS if cloud else {"connect": [], "frame": [], "script": []}
    return ("default-src 'none'; script-src 'self' " + " ".join(c["script"]) + "; style-src 'self'; font-src 'self'; img-src 'self' data:; "
            "connect-src 'self' " + " ".join(c["connect"]) + "; frame-src " + (" ".join(c["frame"]) or "'none'") +
            "; manifest-src 'self'; worker-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'; object-src 'none'").replace("  ", " ").replace(" ;", ";")


SW = """/* AF Strategic Stock Screener v2 service worker. VERSION changes whenever shipped files change. */
const VERSION = '__VERSION__', SHELL = 'shell-' + VERSION, DATA = 'data-v2', SHARDS = 'shards-v2';
const PRECACHE = __PRECACHE__;
self.addEventListener('install', e => e.waitUntil(caches.open(SHELL).then(c => c.addAll(PRECACHE)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('shell-') && k !== SHELL || k.startsWith('data-') && k !== DATA).map(k => caches.delete(k)))).then(() => self.clients.claim())));
const put = (name, req, res) => { if (res.ok) { const c = res.clone(); caches.open(name).then(x => x.put(req, c)); } return res; };
async function trimShards() { const c = await caches.open(SHARDS), ks = await c.keys(); for (const k of ks.slice(0, Math.max(0, ks.length - 300))) await c.delete(k); }
self.addEventListener('fetch', e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  if (/^\\/u\\/(index|meta|tickers)\\.json$/.test(url.pathname)) {   // network-first: daily data
    e.respondWith(fetch(req).then(r => put(DATA, url.pathname, r)).catch(() => caches.match(url.pathname, { cacheName: DATA }).then(r => r || Response.error())));
    return;
  }
  if (url.pathname.startsWith('/u/c/')) {                            // stale-while-revalidate: company pages
    e.respondWith(caches.open(SHARDS).then(async c => { const hit = await c.match(url.pathname);
      const net = fetch(req).then(r => { if (r.ok) { c.put(url.pathname, r.clone()); trimShards(); } return r; });
      return hit || net; }));
    return;
  }
  if (url.pathname === '/firebase-config.json') return;
  if (req.mode === 'navigate') { e.respondWith(fetch(req).then(r => put(SHELL, '/', r)).catch(() => caches.match('/', { ignoreSearch: true }))); return; }
  e.respondWith(caches.match(req, { ignoreSearch: false }).then(r => r || fetch(req)));
});
"""


def build(data_dir: str, out: str, cloud: bool = False) -> dict:
    work = out + ".tmp-build"
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.join(work, "assets"))
    r = subprocess.run(["npx", "esbuild", "src/app.js", "--bundle", "--splitting", "--format=esm", "--minify", "--target=es2020",
                        "--legal-comments=none", f"--outdir={work}", "--chunk-names=chunks/[name]-[hash]"], cwd=WEB, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("esbuild failed: " + r.stderr[-800:])
    css = open(os.path.join(WEB, "src", "app.css"), encoding="utf-8").read()
    with open(os.path.join(work, "app.css"), "w", encoding="utf-8") as f:
        f.write(re.sub(r"\s*\n\s*", "", css))
    h = hashlib.sha256()
    for p in ("app.js", "app.css"):
        h.update(open(os.path.join(work, p), "rb").read())
    v = h.hexdigest()[:10]
    html = open(os.path.join(WEB, "src", "index.html"), encoding="utf-8").read().replace("__V__", v)
    if re.search(r"<script>|<style>|\sstyle=|\son[a-z]+=", html):
        raise SystemExit("inline script/style/handler in index.html; CSP forbids it")
    with open(os.path.join(work, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    shutil.copy(os.path.join(ROOT, "assets", "Inter-subset.woff"), os.path.join(work, "assets"))
    shutil.copytree(os.path.join(ROOT, "pwa", "icons"), os.path.join(work, "icons"))
    shutil.copytree(data_dir, os.path.join(work, "u"))
    man = dict(MANIFEST, description="Screen, compare and track US public companies with fundamentals from SEC EDGAR filings. Not investment advice.",
               theme_color="#FFFFFF", background_color="#F7F8FA")
    json.dump(man, open(os.path.join(work, "manifest.webmanifest"), "w"), indent=2)
    if cloud:
        shutil.copy(os.path.join(ROOT, "firebase-config.json"), os.path.join(work, "firebase-config.json"))
    else:  # accounts off: app runs in device-workspace mode
        json.dump({"enabled": False}, open(os.path.join(work, "firebase-config.json"), "w"))
    chunks = ["/chunks/" + c for c in sorted(os.listdir(os.path.join(work, "chunks")))] if os.path.isdir(os.path.join(work, "chunks")) else []
    precache = ["/", f"/app.js?v={v}", f"/app.css?v={v}", "/manifest.webmanifest", "/assets/Inter-subset.woff"] + \
               ["/icons/" + f for f in sorted(os.listdir(os.path.join(work, "icons")))] + [c for c in chunks if "cloud" not in c and "waitlist" not in c]
    hv = hashlib.sha256((v + json.dumps(precache)).encode()).hexdigest()[:12]
    with open(os.path.join(work, "sw.js"), "w", encoding="utf-8") as f:
        f.write(SW.replace("__VERSION__", hv).replace("__PRECACHE__", json.dumps(precache)))
    # app.js must be at /app.js for precache entries with ?v=
    probs = [p for p in check_bundle_v2(work, precache)]
    if probs:
        shutil.rmtree(work)
        raise SystemExit("dist-v2 check failed: " + "; ".join(probs))
    hosting = {"hosting": {
        "target": "screener", "public": os.path.basename(out), "cleanUrls": True, "trailingSlash": False, "ignore": ["firebase.json", "**/.*"],
        "headers": [
            {"source": "**", "headers": [{"key": "Content-Security-Policy", "value": csp(cloud)}, {"key": "Referrer-Policy", "value": "strict-origin-when-cross-origin"},
                                         {"key": "X-Content-Type-Options", "value": "nosniff"}, {"key": "Permissions-Policy", "value": "camera=(), microphone=(), geolocation=(), payment=()"},
                                         {"key": "Cross-Origin-Opener-Policy", "value": "same-origin-allow-popups"}, {"key": "X-Frame-Options", "value": "DENY"}]},
            {"source": "/", "headers": [{"key": "Cache-Control", "value": "no-cache"}]},
            {"source": "/index.html", "headers": [{"key": "Cache-Control", "value": "no-cache"}]},
            {"source": "/sw.js", "headers": [{"key": "Cache-Control", "value": "no-cache"}]},
            {"source": "/u/*.json", "headers": [{"key": "Cache-Control", "value": "public, max-age=300, must-revalidate"}]},
            {"source": "/u/c/**", "headers": [{"key": "Cache-Control", "value": "public, max-age=3600"}]},
            {"source": "/manifest.webmanifest", "headers": [{"key": "Content-Type", "value": "application/manifest+json"}, {"key": "Cache-Control", "value": "no-cache"}]},
            {"source": "/@(app.js|app.css|chunks/**|assets/**|icons/**)", "headers": [{"key": "Cache-Control", "value": "public, max-age=31536000, immutable"}]},
        ]},
        "firestore": {"rules": "firestore.rules", "indexes": "firestore.indexes.json"},
        "emulators": {"firestore": {"port": 8085}, "auth": {"port": 9099}, "ui": {"enabled": False}}}
    shutil.rmtree(out + ".old", ignore_errors=True)
    if os.path.isdir(out):
        os.rename(out, out + ".old")
    os.rename(work, out)
    shutil.rmtree(out + ".old", ignore_errors=True)
    json.dump(hosting, open(os.path.join(ROOT, "firebase.v2.json"), "w"), indent=2)
    return {"version": v, "csp": csp(cloud)}


def check_bundle_v2(d, precache):
    probs = []
    for u in precache:
        rel = "index.html" if u == "/" else u.split("?")[0].lstrip("/")
        if not os.path.isfile(os.path.join(d, rel)):
            probs.append(f"precache {u} missing")
    for need in ("u/index.json", "u/meta.json", "u/tickers.json"):
        if not os.path.isfile(os.path.join(d, need)):
            probs.append(f"{need} missing")
    probs += [p for p in check_bundle_icons(d)]
    return probs


def check_bundle_icons(d):
    man = json.load(open(os.path.join(d, "manifest.webmanifest")))
    return [f"icon {i['src']} missing" for i in man["icons"] if not os.path.isfile(os.path.join(d, i["src"].lstrip("/")))]


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    print(json.dumps(build(args[0] if args else os.path.join(ROOT, "out", "u"), os.path.join(ROOT, "dist-v2"), "--cloud" in sys.argv)))
