"""Flag-ON waitlist check against the LOCAL Firestore emulator only (project demo-af-screener; touches no real project).
Run via: firebase emulators:exec --only firestore --project demo-af-screener --config firebase.v2.json "python tools/waitlist_emu_check.py [shots_dir]"
Copies dist-v2 to a temp dir, sets firebase-config.json {waitlist:true, accounts:false, emulator}, serves it with the real
firebase.v2.json headers plus the emulator origin in connect-src, then drives it with Playwright. Prints JSON results."""
import hashlib
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMU = os.environ.get("FIRESTORE_EMULATOR_HOST", "127.0.0.1:8085")
SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
pub = tempfile.mkdtemp(prefix="dist-wl-"); shutil.rmtree(pub); shutil.copytree(os.path.join(ROOT, "dist-v2"), pub)
json.dump({"apiKey": "demo-key", "projectId": "demo-af-screener", "appId": "demo", "accounts": False, "waitlist": True, "emulator": EMU},
          open(os.path.join(pub, "firebase-config.json"), "w"))
CFG = json.load(open(os.path.join(ROOT, "firebase.v2.json")))["hosting"]
CSP = next(kv["value"] for kv in CFG["headers"][0]["headers"] if kv["key"] == "Content-Security-Policy").replace("connect-src 'self'", f"connect-src 'self' http://{EMU}")
class H(http.server.SimpleHTTPRequestHandler):
    def __init__(s, *a, **k): super().__init__(*a, directory=pub, **k)
    def end_headers(s): s.send_header("Content-Security-Policy", CSP); s.send_header("Cache-Control", "no-store"); super().end_headers()
    def log_message(s, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
U = f"http://127.0.0.1:{srv.server_address[1]}"
def docs():
    req = urllib.request.Request(f"http://{EMU}/v1/projects/demo-af-screener/databases/(default)/documents/waitlist", headers={"Authorization": "Bearer owner"})
    return json.load(urllib.request.urlopen(req)).get("documents", [])
def clear():
    urllib.request.urlopen(urllib.request.Request(f"http://{EMU}/emulator/v1/projects/demo-af-screener/databases/(default)/documents", method="DELETE"))
R = {}
clear()
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, vp, mob in (("desktop", {"width": 1440, "height": 900}, False), ("mobile", {"width": 390, "height": 844}, True)):
        ctx = b.new_context(viewport=vp, is_mobile=mob, has_touch=mob, device_scale_factor=2, service_workers="block"); pg = ctx.new_page(); errs = []
        pg.on("console", lambda m, errs=errs: m.type == "error" and errs.append(m.text)); pg.on("pageerror", lambda e, errs=errs: errs.append(str(e)))
        pg.goto(U + "/"); pg.wait_for_selector("#pro-f"); pg.locator("#pro-h").scroll_into_view_if_needed(); time.sleep(.4)
        r = R[name] = {"form": True, "label": pg.evaluate("document.querySelector('label[for=pro-e]').textContent"),
                       "honeypot_hidden": pg.evaluate("(r => r.right <= 0 && r.width <= 1)(document.querySelector('.hp').getBoundingClientRect())"), "hp_tabindex": pg.get_attribute("#pro-w", "tabindex")}
        if SHOTS: pg.locator(".pro").screenshot(path=f"{SHOTS}/waitlist-emu-{name}-1-empty.png")
        pg.fill("#pro-e", "not-an-email"); pg.click("#pro-b"); time.sleep(.2)
        r["invalid"] = [pg.get_attribute("#pro-e", "aria-invalid"), pg.inner_text("#pro-msg"), pg.evaluate("document.activeElement.id")]
        if SHOTS: pg.locator(".pro").screenshot(path=f"{SHOTS}/waitlist-emu-{name}-2-error.png")
        n0 = len(docs())
        if name == "desktop":  # honeypot: shows success, writes nothing
            pg.evaluate("document.querySelector('#pro-w').value = 'http://spam'"); pg.fill("#pro-e", "bot@example.com"); pg.click("#pro-b"); time.sleep(.6)
            r["honeypot"] = [pg.is_visible(".pro-done"), len(docs()) - n0]; pg.reload(); pg.wait_for_selector("#pro-f")
        email = f"Ana.{name}@Example.com"
        pg.fill("#pro-e", email); pg.click("#pro-b"); pg.wait_for_selector(".pro-done", timeout=10000); time.sleep(.3)
        ds = docs(); want = hashlib.sha256(email.lower().encode()).hexdigest()
        mine = [d for d in ds if d["name"].endswith("/" + want)]
        r["success"] = {"done": pg.inner_text(".pro-done"), "focused": pg.evaluate("document.activeElement.className"), "written": len(mine) == 1,
                        "fields": sorted(mine[0]["fields"]) if mine else None, "email": mine[0]["fields"]["email"]["stringValue"] if mine else None}
        if SHOTS: pg.locator(".pro").screenshot(path=f"{SHOTS}/waitlist-emu-{name}-3-success.png")
        pg.evaluate("sessionStorage.clear()"); pg.reload(); pg.wait_for_selector("#pro-f")
        pg.fill("#pro-e", email); pg.click("#pro-b"); pg.wait_for_selector(".pro-done", timeout=10000)
        r["duplicate"] = [pg.is_visible(".pro-done"), len([d for d in docs() if d["name"].endswith("/" + want)])]
        if SHOTS and name == "desktop":
            pg.evaluate("sessionStorage.clear()"); pg.reload(); pg.wait_for_selector("#pro-f"); time.sleep(.3); pg.screenshot(path=f"{SHOTS}/waitlist-emu-desktop-home.png", full_page=False)
            pg.locator("#pro-h").scroll_into_view_if_needed(); time.sleep(.3); pg.screenshot(path=f"{SHOTS}/waitlist-emu-desktop-section.png")
        r["errors"] = [e for e in errs if "favicon" not in e]
        ctx.close()
    b.close()
srv.shutdown(); shutil.rmtree(pub, ignore_errors=True)
print("WAITLIST_RESULT " + json.dumps(R))
