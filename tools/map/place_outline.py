"""Place the traced Somland outline on real Earth and render a check preview.

Re-runnable. Reads src/trace/outline_px.json and the Natural Earth extract,
writes src/placement.json (transform + projection) and
src/trace/placement_preview.png.

Projection (World Bible): local equirectangular, cos(lat) correction at LAT0.
Scale (World Bible): 7.5 map units = 1 km.
"""
import json
import math
from pathlib import Path

import cv2
import numpy as np
from shapely.geometry import shape, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
LAT0, LON0 = 54.4, 6.0            # projection center
KM_PER_DEG = 111.32
UNITS_PER_KM = 7.5

# Placement anchors (drawing px -> lon/lat) and drawing scale.
ANCHOR_PX = (1360, 1790)          # where the Jonsvin border meets the German neck
ANCHOR_LL = (7.25, 53.57)         # moved north 12/18/2026: south coast faces NL across a narrow channel, neck touches the East Frisian tip
KM_PER_PX = 0.165                 # drawing scale


def ll_to_km(lon, lat):
    return ((lon - LON0) * KM_PER_DEG * math.cos(math.radians(LAT0)),
            (lat - LAT0) * KM_PER_DEG)


def km_to_ll(x, y):
    return (LON0 + x / (KM_PER_DEG * math.cos(math.radians(LAT0))),
            LAT0 + y / KM_PER_DEG)


def px_to_km(px, py):
    ax, ay = ll_to_km(*ANCHOR_LL)
    return (ax + (px - ANCHOR_PX[0]) * KM_PER_PX,
            ay - (py - ANCHOR_PX[1]) * KM_PER_PX)


def main():
    trace = json.loads((ROOT / "src/trace/outline_px.json").read_text())
    polys = []
    for p in trace["polygons"]:
        if p["hole"]:
            continue
        pts = [px_to_km(x, y) for x, y in p["pts"]]
        if len(pts) >= 3:
            polys.append(Polygon(pts).buffer(0))
    som = unary_union(polys)
    area = som.area
    lons, lats = zip(*[km_to_ll(x, y) for x, y in som.envelope.exterior.coords])

    countries = json.loads((ROOT / "src/realworld/ne10m_countries_europe.geojson").read_text())
    overlap = {}
    real = []
    for f in countries["features"]:
        g = shape(f["geometry"])
        def proj(geom):
            from shapely.ops import transform
            return transform(lambda x, y, z=None: ll_to_km(x, y), geom)
        gk = proj(g)
        real.append((f["properties"].get("name", "?"), gk))
        ov = gk.intersection(som).area
        if ov > 1:
            overlap[f["properties"].get("name", "?")] = round(ov)

    out = {
        "projection": {"type": "local equirectangular", "lat0": LAT0, "lon0": LON0,
                       "units_per_km": UNITS_PER_KM},
        "drawing": {"anchor_px": ANCHOR_PX, "anchor_lonlat": ANCHOR_LL, "km_per_px": KM_PER_PX},
        "land_area_km2": round(area),
        "bbox_lonlat": [min(lons), min(lats), max(lons), max(lats)],
        "overlap_with_real_countries_km2": overlap,
    }
    (ROOT / "src/placement.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))

    # Preview: 2E..11E, 52.4N..57.2N
    W, H = 1400, 1100
    x0, y0 = ll_to_km(2.0, 57.2)
    x1, y1 = ll_to_km(11.0, 52.4)
    sx = W / (x1 - x0); sy = H / (y0 - y1)
    img = np.full((H, W, 3), (235, 220, 200), np.uint8)
    def draw(geom, fill, edge):
        gs = getattr(geom, "geoms", [geom])
        for g in gs:
            if g.is_empty or g.geom_type != "Polygon":
                continue
            pts = np.array([[(x - x0) * sx, (y0 - y) * sy] for x, y in g.exterior.coords], np.int32)
            if fill is not None:
                cv2.fillPoly(img, [pts], fill, cv2.LINE_AA)
            cv2.polylines(img, [pts], True, edge, 1, cv2.LINE_AA)
    for name, g in real:
        draw(g, (225, 232, 238), (120, 120, 120))
    draw(som, None, (0, 0, 220))
    gs = getattr(som, "geoms", [som])
    for g in gs:
        pts = np.array([[(x - x0) * sx, (y0 - y) * sy] for x, y in g.exterior.coords], np.int32)
        ov = img.copy(); cv2.fillPoly(ov, [pts], (140, 200, 140)); img[:] = cv2.addWeighted(img, 0.45, ov, 0.55, 0)
        cv2.polylines(img, [pts], True, (0, 0, 200), 2, cv2.LINE_AA)
    for lon in range(2, 12):
        x, _ = ll_to_km(lon, 54); cv2.line(img, (int((x - x0) * sx), 0), (int((x - x0) * sx), H), (200, 190, 175), 1)
        cv2.putText(img, f"{lon}E", (int((x - x0) * sx) + 3, H - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (90, 90, 90), 1, cv2.LINE_AA)
    for lat in range(53, 58):
        _, y = ll_to_km(6, lat); cv2.line(img, (0, int((y0 - y) * sy)), (W, int((y0 - y) * sy)), (200, 190, 175), 1)
        cv2.putText(img, f"{lat}N", (4, int((y0 - y) * sy) - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (90, 90, 90), 1, cv2.LINE_AA)
    for name, lon, lat in [("Netherlands", 5.8, 52.75), ("Germany", 9.0, 53.1), ("Denmark", 9.0, 56.2),
                           ("Groningen", 6.57, 53.22), ("Emden", 7.21, 53.37), ("Esbjerg", 8.45, 55.47),
                           ("Heligoland", 7.88, 54.18), ("Texel", 4.8, 53.08)]:
        x, y = ll_to_km(lon, lat); p = (int((x - x0) * sx), int((y0 - y) * sy))
        cv2.circle(img, p, 3, (40, 40, 40), -1)
        cv2.putText(img, name, (p[0] + 5, p[1] + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (40, 40, 40), 1, cv2.LINE_AA)
    cv2.imwrite(str(ROOT / "src/trace/placement_preview.png"), img)


if __name__ == "__main__":
    main()
