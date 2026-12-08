"""Lighthouse-style PWA checks against the local preview server (python pwa/serve.py 8765)."""
import json
import sys

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8765"
fails, notes = [], []


def check(cond, msg):
    (notes if cond else fails).append(msg)


with sync_playwright() as pw:
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")  # OS dark: page must stay light
    page = ctx.new_page()
    console = []
    page.on("console", lambda m: console.append(f"{m.type}: {m.text}"))
    page.goto(BASE + "/")
    # Wait for the worker's own lifecycle: install failure (e.g. a precache 404) ends in state "redundant"
    # and leaves registration.active null, so this fails instead of passing on register() alone.
    sw = page.evaluate("""(async()=>{const reg=await navigator.serviceWorker.getRegistration('/')
        || await new Promise(r=>setTimeout(async()=>r(await navigator.serviceWorker.getRegistration('/')),1500));
      if(!reg){  // page registration already rolled back (install failed): re-register to observe why
        const r2=await navigator.serviceWorker.register('/sw.js');const w2=r2.installing||r2.waiting||r2.active;
        const st=await new Promise(res=>{if(!w2)return res('none');if(w2.state==='activated')return res('activated');
          const t=setTimeout(()=>res('timeout:'+w2.state),10000);
          w2.addEventListener('statechange',()=>{if(w2.state==='activated'||w2.state==='redundant'){clearTimeout(t);res(w2.state)}})});
        return {state:st==='activated'?'activated-late':st,note:'no registration after page load',active:!!r2.active}}
      const w=reg.installing||reg.waiting||reg.active;
      const end=await new Promise(res=>{if(!w)return res('none');if(w.state==='activated')return res('activated');
        const t=setTimeout(()=>res('timeout:'+w.state),10000);
        w.addEventListener('statechange',()=>{if(w.state==='activated'||w.state==='redundant'){clearTimeout(t);res(w.state)}})});
      return {state:end,active:!!reg.active,activeState:reg.active&&reg.active.state,scope:reg.scope}})()""")
    check(sw.get("state") == "activated" and sw.get("activeState") == "activated" and sw.get("scope") == BASE + "/",
          f"service worker installed and activated (registration.active.state): {sw}")
    if sw.get("state") != "activated":
        print("FAIL", fails[-1])
        print("FAIL")
        sys.exit(1)
    cache = page.evaluate("""(async()=>{const ks=await caches.keys();const out={};
      for(const k of ks){out[k]=(await (await caches.open(k)).keys()).map(r=>new URL(r.url).pathname)}return out})()""")
    shell = [v for k, v in cache.items() if k.startswith("shell-")]
    check(shell and all(p in shell[0] for p in ("/", "/icons/icon-512.png", "/icons/icon-maskable-512.png",
                                                 "/assets/Inter-subset.woff", "/manifest.webmanifest")),
          f"precache populated: {sorted(shell[0]) if shell else cache}")
    page.reload()
    page.wait_for_timeout(800)
    check(page.evaluate("!!navigator.serviceWorker.controller"), "page controlled by service worker after reload")
    cdp = ctx.new_cdp_session(page)
    man = cdp.send("Page.getAppManifest")
    check(not man.get("errors"), f"manifest parses without errors ({man.get('errors')})")
    data = json.loads(man["data"])
    for k, v in {"name": "Alam Fernandez Stock Screener", "short_name": "AF Screener", "start_url": "/",
                 "display": "standalone", "theme_color": "#FFFFFF", "background_color": "#FFFFFF"}.items():
        check(data.get(k) == v, f"manifest {k} = {data.get(k)!r}")
    inst = cdp.send("Page.getInstallabilityErrors")
    check(not inst["installabilityErrors"], f"installability errors: {inst['installabilityErrors']}")
    for ic in data["icons"]:
        r = page.request.get(BASE + ic["src"])
        ok = r.ok and r.headers["content-type"] == "image/png"
        check(ok, f"icon {ic['src']} {ic['sizes']} {ic['purpose']} ok")
    for path in ("/icons/apple-touch-icon.png", "/icons/favicon.ico",
                 "/icons/favicon.svg", "/assets/Inter-subset.woff"):
        check(page.request.get(BASE + path).ok, f"{path} served")
    bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
    check(bg == "rgb(255, 255, 255)", f"light theme with OS dark: body bg {bg}")
    check(page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light", "color-scheme: light")
    check(page.evaluate("document.querySelectorAll('.tag.stale').length") == 0, "online: no stale tags")
    font = page.evaluate("document.fonts.check('16px Inter')")
    check(font, "Inter font loads under CSP")
    # offline reload
    ctx.set_offline(True)
    page.reload()
    page.wait_for_timeout(1200)
    check(page.evaluate("document.querySelectorAll('.row').length") >= 10, "offline reload renders the list")
    off = page.evaluate("document.documentElement.dataset.offline")
    check(off == "1", "offline detected (data.json cache fallback)")
    check(page.evaluate("document.querySelectorAll('.tag.stale').length") >= 10, "offline: every row tagged Stale")
    check("Offline" in page.evaluate("document.getElementById('upd').textContent"), "offline: header says Offline")
    ctx.set_offline(False)
    csp = [c for c in console if "Content Security Policy" in c or "Refused" in c]
    check(not csp, f"no CSP violations ({csp[:2]})")
    b.close()

for n in notes:
    print("ok  ", n)
for f in fails:
    print("FAIL", f)
print("PASS" if not fails else "FAIL")
sys.exit(1 if fails else 0)
