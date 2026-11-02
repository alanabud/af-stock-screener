import time

from playwright.sync_api import sync_playwright

U = "http://127.0.0.1:8765"; O = "out/v2-"
with sync_playwright() as p:
    b = p.chromium.launch()
    d = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2).new_page()
    d.goto(U + "/"); d.wait_for_selector("#tb tr[data-cik]"); time.sleep(.8); d.screenshot(path=O + "desktop-home.png")
    d.goto(U + "/#/?f=roe:15:,om:15:,cagr3:8:,de::1&p=quality"); time.sleep(1); d.screenshot(path=O + "desktop-screen-quality.png")
    d.fill("#q", "tes"); time.sleep(.6); d.screenshot(path=O + "desktop-typeahead.png"); d.keyboard.press("Escape")
    d.goto(U + "/#/c/0000320193"); d.wait_for_selector("#mainchart svg"); time.sleep(1.2); d.screenshot(path=O + "desktop-company.png", full_page=True)
    d.hover("#mainchart a >> nth=-1"); time.sleep(.3); d.screenshot(path=O + "desktop-chart-tooltip.png")
    d.goto(U + "/#/compare?c=0000320193,0000789019,0001652044,0001018724"); d.wait_for_selector(".cmp-tbl"); time.sleep(1.2); d.screenshot(path=O + "desktop-compare.png", full_page=True)
    d.goto(U + "/#/legal/disclosures"); time.sleep(.5); d.screenshot(path=O + "desktop-legal.png")
    d.goto(U + "/#/?f=g:5000:"); time.sleep(.8); d.screenshot(path=O + "desktop-empty.png")
    m = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True).new_page()
    m.goto(U + "/"); m.wait_for_selector("#cards .mcard"); time.sleep(.8); m.screenshot(path=O + "mobile-home.png")
    m.evaluate("scrollTo(0, 1400)"); time.sleep(.5); m.screenshot(path=O + "mobile-results.png")
    m.goto(U + "/#/c/0001318605"); m.wait_for_selector("#mainchart svg"); time.sleep(1.2); m.screenshot(path=O + "mobile-company.png", full_page=True)
    m.goto(U + "/#/compare?c=0000320193,0000789019"); m.wait_for_selector(".cmp-tbl"); time.sleep(1); m.screenshot(path=O + "mobile-compare.png")
    m.goto(U + "/#/c/0001018724"); m.wait_for_selector("#mainchart svg"); time.sleep(1.2); m.screenshot(path=O + "mobile-390-company-amzn.png", full_page=True)
    m.locator("[aria-labelledby=ch-h]").screenshot(path=O + "mobile-390-amzn-chart-revenue.png"); m.locator("[aria-labelledby=mg-h]").screenshot(path=O + "mobile-390-amzn-chart-margins.png")
    m.goto(U + "/"); m.wait_for_selector("#cards .mcard"); time.sleep(.8); m.screenshot(path=O + "mobile-390-home-compare-badge.png")
    m.context.set_offline(True); m.reload(); m.wait_for_selector("#cards .mcard"); time.sleep(.8); m.screenshot(path=O + "mobile-390-offline.png"); m.context.set_offline(False)
    for w in (390, 430, 1440):
        q = b.new_context(viewport={"width": w, "height": 900}, device_scale_factor=2, is_mobile=w < 800).new_page()
        for cik, nm in (("0001018724", "amzn"), ("0000034088", "xom")):
            q.goto(U + "/#/c/" + cik); q.wait_for_selector("#mainchart svg")
            for k in ("ni", "fcf", "eps"):
                q.click(f"#seg [data-k={k}]"); time.sleep(.3); q.locator("[aria-labelledby=ch-h]").screenshot(path=O + f"N2-{w}-{nm}-{k}.png")
    q = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=2).new_page()
    q.goto(U + "/"); q.wait_for_selector("#legal-n"); q.locator(".hero").screenshot(path=O + "casey-desktop-hero-notice.png")
    q.goto(U + "/#/c/0000320193"); q.wait_for_selector("#q-h"); time.sleep(.6); q.locator("[aria-labelledby=q-h]").screenshot(path=O + "casey-quality-neutral-aapl.png")
    q.goto(U + "/#/c/0000034088"); q.wait_for_selector("#q-h"); time.sleep(.6); q.locator("[aria-labelledby=q-h]").screenshot(path=O + "casey-quality-neutral-xom.png")
    q.locator("#legal-c").screenshot(path=O + "casey-company-notice.png")
    q.goto(U + "/#/legal/disclosures"); q.wait_for_selector("#legal-d"); time.sleep(.3); q.screenshot(path=O + "casey-disclosures.png")
    mm = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True, has_touch=True).new_page()
    mm.goto(U + "/"); mm.wait_for_selector("#legal-m"); time.sleep(.5); mm.screenshot(path=O + "casey-mobile-home-notice.png")
    mm.click("#legal-m summary"); time.sleep(.2); mm.locator("#legal-m").screenshot(path=O + "casey-mobile-notice-open.png")
    b.close()
