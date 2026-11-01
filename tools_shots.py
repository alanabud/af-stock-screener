"""Regenerate dashboard screenshots (light theme only; local files only).

PWA shots start their own preview server for dist/ on a free port (so a stale server can't be reused).
"""
import socket
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).parent / "out"
_s = socket.socket()
_s.bind(("127.0.0.1", 0))
PORT = _s.getsockname()[1]
_s.close()
PWA = f"http://127.0.0.1:{PORT}/"


def shot(b, page, name, w, h, scroll=0, click=None, full=False, notice=False, url=None, offline=False, mobile=False):
    ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme="light",
                        device_scale_factor=3 if mobile else 1, is_mobile=mobile, has_touch=mobile)
    p = ctx.new_page()
    p.goto(url or (OUT / page).as_uri())
    p.wait_for_timeout(1500)
    if offline:
        p.evaluate("navigator.serviceWorker.ready")
        p.reload()
        p.wait_for_timeout(800)
        ctx.set_offline(True)
        p.reload()
        p.wait_for_timeout(1500)
    if notice:
        p.click("#legal-more summary")
        p.wait_for_timeout(300)
    if click:
        p.locator(f'.row:has-text("{click}")').first.click()
        p.wait_for_timeout(1500)
    if scroll:
        p.mouse.wheel(0, scroll)
        p.wait_for_timeout(800)
    p.screenshot(path=str(OUT / name), full_page=full)
    ctx.close()


srv = subprocess.Popen([sys.executable, str(Path(__file__).parent / "pwa" / "serve.py"), str(PORT)])
time.sleep(1)
with sync_playwright() as pw:
    b = pw.chromium.launch()
    shot(b, "dashboard.html", "dashboard-desktop.png", 1440, 1000, full=True)
    shot(b, "dashboard.html", "dashboard-mobile.png", 390, 844, full=True)
    shot(b, "dashboard.html", "dashboard-mobile-430.png", 430, 932, full=True)
    shot(b, "dashboard.html", "dashboard-mobile-expanded.png", 390, 844, click="AAPL")
    shot(b, "dashboard.html", "dashboard-mobile-scrolled.png", 390, 844, scroll=600)
    shot(b, "dashboard.html", "dashboard-notice-collapsed.png", 390, 844)
    shot(b, "dashboard.html", "dashboard-notice-expanded.png", 390, 844, notice=True)
    shot(b, "dashboard-stale.html", "dashboard-stale.png", 390, 844, full=True)
    shot(b, "dashboard-edgecases.html", "dashboard-pill-neutral.png", 390, 844)
    shot(b, "dashboard-edgecases.html", "dashboard-gap.png", 390, 844, click="MSFT")
    shot(b, None, "pwa-offline.png", 390, 844, url=PWA, offline=True)
    # iPhone 15 standalone-style: no browser chrome, status-bar safe area shown by the 393x852 frame
    shot(b, None, "pwa-iphone-standalone.png", 393, 852, url=PWA, mobile=True)
    b.close()
srv.terminate()
