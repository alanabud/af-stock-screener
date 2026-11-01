"""Generate app icons from one SVG mark (green tile, white trend line — same mark as the in-app header)."""
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "icons"
GREEN = "#00C805"
LINE = '<path d="M{a}" fill="none" stroke="#fff" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"/>'


def svg(size_vb=512, rounded=True, safe=1.0):
    # trend mark scaled into the centre; safe<1 keeps art inside the maskable safe zone
    s = size_vb * safe
    o = (size_vb - s) / 2
    pts = [(4, 16), (9, 11), (13, 14), (20, 7)]  # same geometry as header mark (24-unit grid)
    k = s / 24
    d = " L".join(f"{o + x * k:.1f} {o + y * k:.1f}" for x, y in pts)
    rx = size_vb * 0.22 if rounded else 0
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size_vb} {size_vb}">'
            f'<rect width="{size_vb}" height="{size_vb}" rx="{rx:.0f}" fill="{GREEN}"/>'
            + LINE.format(a=d, w=f"{3 * k:.1f}") + "</svg>")


def main():
    OUT.mkdir(exist_ok=True)
    jobs = {
        "icon-192.png": (192, svg(rounded=True, safe=0.86)),
        "icon-512.png": (512, svg(rounded=True, safe=0.86)),
        "icon-maskable-512.png": (512, svg(rounded=False, safe=0.62)),
        "apple-touch-icon.png": (180, svg(rounded=False, safe=0.80)),
        "favicon-48.png": (48, svg(rounded=True, safe=1.0)),
    }
    (OUT / "favicon.svg").write_text(svg(32 * 16, rounded=True, safe=1.0))
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for name, (px, s) in jobs.items():
            p = b.new_page(viewport={"width": px, "height": px})
            p.set_content(f'<html><body style="margin:0;background:transparent">'
                          f'{s.replace("<svg ", f"<svg width={px} height={px} ", 1)}</body></html>')
            p.screenshot(path=str(OUT / name), omit_background=True)
            p.close()
        b.close()
    img = Image.open(OUT / "favicon-48.png")
    img.save(OUT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    (OUT / "favicon-48.png").unlink()
    print(sorted(p.name for p in OUT.iterdir()))


if __name__ == "__main__":
    main()
