"""Pre-publish check: serve map/ locally, screenshot with Playwright, fail on console errors.

Re-runnable. Writes screenshots to src/checks/.
"""
import http.server
import json
import sys
import threading
from functools import partial
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import place_outline as P

OUT = ROOT / "src" / "checks"
OUT.mkdir(parents=True, exist_ok=True)


def ll(px, py):
    return P.km_to_ll(*P.px_to_km(px, py))


def main():
    class Q(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    h = partial(Q, directory=str(ROOT / "map"))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    lon_h, lat_h = ll(1020, 880)    # Halnstrein on the drawing
    lon_n, lat_n = ll(1000, 640)    # Mayerbvin
    lon_s, lat_s = ll(1360, 1790)   # German neck
    views = {
        "country": "",
        "region": f"#view={lat_n:.4f},{lon_n:.4f},90",
        "city": f"#view={lat_h:.4f},{lon_h:.4f},14",
        "neck": f"#view={lat_s:.4f},{lon_s:.4f},40",
        "continent": "#view=54.5,8,2600",
        "place": "#place=Mayerbvin",
    }
    errors = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        for dev, size in {"desktop": (1280, 800), "iphone": (390, 844)}.items():
            for theme in ("light", "dark"):
                ctx = b.new_context(viewport={"width": size[0], "height": size[1]},
                                    device_scale_factor=2 if dev == "iphone" else 1,
                                    color_scheme=theme)
                pg = ctx.new_page()
                pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
                pg.on("pageerror", lambda e: errors.append(str(e)))
                pg.on("requestfailed", lambda r: errors.append("failed " + r.url))
                for name, h_ in views.items():
                    if theme == "dark" and name not in ("country", "city"):
                        continue
                    pg.goto(f"http://127.0.0.1:8765/index.html{h_}")
                    pg.reload()
                    pg.wait_for_timeout(250)
                    pg.screenshot(path=str(OUT / f"{dev}_{theme}_{name}.png"))
                if theme == "light":
                    # search: typos and missing accents must still find places
                    pg.goto("http://127.0.0.1:8765/index.html"); pg.reload(); pg.wait_for_timeout(200)
                    for q, want in [("malkur", "Malkür"), ("mayerbrin", "Mayerbvin"), ("jons", "Jonsvin"), ("helnstrein", "Halnstrein"), ("north", "North Sea")]:
                        pg.fill("#q", q); pg.wait_for_timeout(60)
                        first = pg.locator("#results li").first.inner_text().split("\n")[0]
                        if first != want:
                            errors.append(f"search {q!r} -> {first!r}, wanted {want!r}")
                    pg.fill("#q", "kvinst"); pg.wait_for_timeout(60)
                    pg.screenshot(path=str(OUT / f"{dev}_{theme}_search.png"))
                    pg.keyboard.press("Enter"); pg.wait_for_timeout(700)
                    if pg.locator("#pcard").is_hidden():
                        errors.append("search Enter did not open a place card")
                    pg.click("#lbtn"); pg.wait_for_timeout(100)
                    pg.screenshot(path=str(OUT / f"{dev}_{theme}_layers.png"))
                # sideways scroll check on phone
                if dev == "iphone":
                    sw = pg.evaluate("document.documentElement.scrollWidth")
                    if sw > size[0]:
                        errors.append(f"horizontal overflow {sw}px")
                ctx.close()
        b.close()
    srv.shutdown()
    print(json.dumps({"errors": errors, "shots": sorted(p.name for p in OUT.glob('*.png'))}, indent=1))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
