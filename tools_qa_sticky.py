"""Headless browser QA (Playwright, optional): sticky header, collapsed-header overlap, medians, tap target.

Run: /workspace/qa-screener/v/bin/python tools_qa_sticky.py
"""
import json
import sys

from playwright.sync_api import sync_playwright

BASE = "file:///workspace/projects/edgar-screener/out/"
fails = []

RECTS = """()=>{const bar=document.getElementById('bar'),r=e=>{const b=e.getBoundingClientRect();
 return {l:b.left,r:b.right,t:b.top,b:b.bottom,w:b.width,h:b.height}};
 const vis=e=>{const s=getComputedStyle(e);return s.display!=='none'&&s.visibility!=='hidden'&&+s.opacity>0&&e.getBoundingClientRect().width>0};
 const title=document.querySelector('.small-title'),stamp=document.getElementById('upd'),dot=document.getElementById('dot');
 return {sy:scrollY,compact:bar.classList.contains('compact'),bar:r(bar),tools:r(document.querySelector('.tools')),
  title:vis(title)?r(title):null,stamp:vis(stamp)?r(stamp):null,dot:vis(dot)?r(dot):null,
  titleClipped:title.scrollWidth>title.clientWidth,bg:getComputedStyle(bar).backgroundColor}}"""


def overlap(a, b):
    return a and b and a["l"] < b["r"] and b["l"] < a["r"] and a["t"] < b["b"] and b["t"] < a["b"]


with sync_playwright() as p:
    br = p.chromium.launch()
    for page, w, h, mobile, scheme in [(pg, w, h, m, sc) for pg in ("dashboard.html", "dashboard-stale.html")
                                       for (w, h, m) in [(390, 844, True), (430, 932, True), (1440, 1000, False)]
                                       for sc in ("light", "dark")]:  # "dark" = OS preference; page must stay light
        c = br.new_context(viewport={"width": w, "height": h}, device_scale_factor=3 if mobile else 1,
                           is_mobile=mobile, has_touch=mobile, color_scheme=scheme)
        pg = c.new_page()
        pg.goto(BASE + page)
        pg.wait_for_timeout(350)
        tag = f"{page}@{w}/{scheme}"
        if pg.evaluate("getComputedStyle(document.body).backgroundColor") != "rgb(255, 255, 255)":
            fails.append(f"{tag}: page not light")
        n = pg.evaluate("""(()=>{const d=document.getElementById('legal-more'),s=d.querySelector('summary'),
          r=s.getBoundingClientRect(),t=document.querySelector('.legal-2'),f=document.querySelector('.legal-1');
          return {open:d.open,sum:getComputedStyle(s).display!=='none'?r.height:0,
          full:t.checkVisibility(),first:f.getBoundingClientRect().height>0,
          fs:getComputedStyle(f).fontSize,dom:document.getElementById('legal').textContent}})()""")
        if not n["first"] or n["fs"] != "14px":
            fails.append(f"{tag}: first notice sentence not visible at 14px")
        if "licensed financial advisor before making investment decisions." not in n["dom"]:
            fails.append(f"{tag}: full notice missing from DOM")
        if w <= 600:
            if n["open"] or n["full"] or n["sum"] < 44:
                fails.append(f"{tag}: phone notice should be collapsed with >=44px summary ({n})")
            pg.click("#legal-more summary")
            if not pg.evaluate("document.querySelector('.legal-2').checkVisibility()"):
                fails.append(f"{tag}: Read full notice does not reveal text")
            pg.evaluate("document.getElementById('legal-more').open=false")
        elif not n["open"] or not n["full"] or n["sum"]:
            fails.append(f"{tag}: desktop must show the full notice with no toggle ({n})")
        top = pg.evaluate(RECTS)
        if top["compact"] or not top["stamp"]:
            fails.append(f"{tag}: expanded header should show the timestamp")
        for y in (30, 300, 800):
            pg.evaluate(f"scrollTo(0,{y})")
            pg.wait_for_timeout(250)
            r = pg.evaluate(RECTS)
            if r["bar"]["t"] != 0:
                fails.append(f"{tag}: bar not sticky at {y}")
            if mobile and r["tools"]["t"] < r["bar"]["h"] - 1:  # desktop toolbar scrolls by design
                fails.append(f"{tag}: tools slid under the bar at {y}")
            if mobile and y >= 800 and abs(r["tools"]["t"] - r["bar"]["h"]) > 2:
                fails.append(f"{tag}: tools not pinned under bar at {y}")
            # always assert no overlap (both states); collapsed-state rules apply once the large title is gone
            for other in ("stamp", "dot"):
                if overlap(r["title"], r[other]):
                    fails.append(f"{tag}: title overlaps {other} at {y}: {r['title']} vs {r[other]}")
            if y == 30 and mobile and not r["compact"]:
                fails.append(f"{tag}: header should collapse at 30px on phones")
            if not r["compact"]:
                continue
            if r["stamp"]:
                fails.append(f"{tag}: timestamp should be hidden when collapsed")
            stale = page == "dashboard-stale.html"
            if stale != bool(r["dot"]):
                fails.append(f"{tag}: stale dot visibility wrong when collapsed (stale={stale})")
            if r["title"] and r["title"]["r"] > w:
                fails.append(f"{tag}: title runs off screen")
        if page == "dashboard.html" and w == 390 and scheme == "light":
            print("stats", pg.evaluate("[...document.querySelectorAll('.stat .v')].map(s=>s.innerText)"))
            link = pg.evaluate("(()=>{const r=document.querySelector('.disc a').getBoundingClientRect();"
                               "return [r.width,r.height]})()")
            if link[1] < 44:
                fails.append("disc link < 44px")
            if pg.evaluate("document.documentElement.scrollWidth-document.documentElement.clientWidth"):
                fails.append("horizontal overflow")
        print(tag, "ok" if not [f for f in fails if f.startswith(tag)] else "FAIL", json.dumps(r["bg"]))
        c.close()
    br.close()
print("FAIL" if fails else "PASS", fails)
sys.exit(1 if fails else 0)
