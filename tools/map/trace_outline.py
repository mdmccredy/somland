"""Trace Somland's land outline from Max's hand-drawn map.

Re-runnable: reads src/hand_map.png, writes src/trace/*.json and overlay PNGs.
Method: threshold the dark ink lines, close small pen gaps, label the enclosed
regions between lines, keep the regions that are Somland land (seeded at known
inland points), fill pen-text holes, then extract and simplify contours.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "hand_map.png"
OUT = ROOT / "src" / "trace"
OUT.mkdir(parents=True, exist_ok=True)

INK_T = 115          # gray level below which a pixel is dark pen ink
CLOSE_PX = 5         # dilation to bridge pen gaps
SIMPLIFY_PX = 1.2    # Douglas-Peucker tolerance in drawing pixels

# Inland seed points (drawing pixel coords) for the mainland regions.
LAND_SEEDS = {
    "north_of_sound": (1150, 470),
    "south_main": (900, 1350),
    "west_lobe": (420, 1000),
    "southeast": (1350, 1000),
}
# Archipelago search box: islands are small closed loops in here.
ISLAND_BOX = (180, 60, 640, 960)   # x0, y0, x1, y1
STROKE_JOIN_PX = 5                # joins broken strokes within one island
ISLAND_CLOSE_PX = 9               # closes pen gaps in island loops
ISLAND_MIN_AREA = 60               # px, drops pen specks


def main():
    img = cv2.imread(str(SRC))
    if img is None:
        sys.exit(f"missing {SRC}")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ink = (gray < INK_T).astype(np.uint8) * 255
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (CLOSE_PX, CLOSE_PX))
    walls = cv2.dilate(ink, k)
    free = cv2.bitwise_not(walls)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(free, connectivity=4)

    land = np.zeros_like(gray, dtype=np.uint8)
    seed_ids = {}
    for name, (x, y) in LAND_SEEDS.items():
        cid = int(lab[y, x])
        seed_ids[name] = cid
        if cid:
            land[lab == cid] = 255

    # Islands: every ink stroke group in the archipelago box becomes the
    # filled area of its outer contour (works for loops a pen left slightly open).
    x0, y0, x1, y1 = ISLAND_BOX
    box_ink = np.zeros_like(ink)
    box_ink[y0:y1, x0:x1] = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)))[y0:y1, x0:x1]
    box_ink[land > 0] = 0
    # join strokes the pen broke (small kernel so separate islands stay separate)
    box_ink = cv2.morphologyEx(box_ink, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (STROKE_JOIN_PX, STROKE_JOIN_PX)))
    box_ink[land > 0] = 0
    ck = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (ISLAND_CLOSE_PX, ISLAND_CLOSE_PX))
    nc, clab, cst, _ = cv2.connectedComponentsWithStats(box_ink, connectivity=8)
    islands = 0
    for cid in range(1, nc):
        sx, sy, sw, sh, area = cst[cid]
        if area < 20:
            continue
        pad = ISLAND_CLOSE_PX
        ys, xs = max(sy - pad, 0), max(sx - pad, 0)
        one = (clab[ys:sy + sh + pad, xs:sx + sw + pad] == cid).astype(np.uint8) * 255
        one = cv2.morphologyEx(one, cv2.MORPH_CLOSE, ck)
        cc, _ = cv2.findContours(one, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        for c in cc:
            if cv2.contourArea(c) >= ISLAND_MIN_AREA:
                cv2.drawContours(land, [c + np.array([xs, ys])], -1, 255, -1)
                islands += 1

    # Region interiors stop short of the pen line; grow back over the wall,
    # then fill holes left by handwriting inside the land.
    land = cv2.dilate(land, k)
    cnts, hier = cv2.findContours(land, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    filled = np.zeros_like(land)
    for i, c in enumerate(cnts):
        if hier[0][i][3] == -1:
            cv2.drawContours(filled, cnts, i, 255, -1)
    # No lakes are drawn, so every hole is pen text or a dot: fill them all.
    land = filled

    cnts, hier = cv2.findContours(land, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
    polys = []
    for i, c in enumerate(cnts):
        a = cv2.contourArea(c)
        if a < ISLAND_MIN_AREA:
            continue
        s = cv2.approxPolyDP(c, SIMPLIFY_PX, True)[:, 0, :].tolist()
        polys.append({"hole": bool(hier[0][i][3] != -1), "area_px": float(a), "pts": s})

    cv2.imwrite(str(OUT / "land_mask.png"), land)
    (OUT / "outline_px.json").write_text(json.dumps({
        "source": "src/hand_map.png", "size": [img.shape[1], img.shape[0]],
        "ink_threshold": INK_T, "simplify_px": SIMPLIFY_PX, "polygons": polys,
    }))

    # Overlay: drawing faded, land tinted, trace in red
    ov = cv2.addWeighted(img, 0.75, np.full_like(img, 255), 0.25, 0)
    tint = ov.copy()
    tint[land > 0] = (170, 215, 140)
    ov = cv2.addWeighted(ov, 0.6, tint, 0.4, 0)
    for p in polys:
        pts = np.array(p["pts"], np.int32)
        cv2.polylines(ov, [pts], True, (255, 90, 0) if p["hole"] else (0, 0, 230), 2, cv2.LINE_AA)
    cv2.imwrite(str(OUT / "overlay.png"), ov)

    total = sum(p["area_px"] * (-1 if p["hole"] else 1) for p in polys)
    print(json.dumps({"seeds": seed_ids, "islands": islands,
                      "polygons": len(polys), "land_px": total}))


if __name__ == "__main__":
    main()
