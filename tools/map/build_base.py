"""Build the Stage 1 base map data (map/data.js) from committed sources.

Re-runnable: rebuilds every key it owns from scratch.
Inputs:  src/trace/outline_px.json  (traced from Max's drawing)
         src/realworld/ne10m_countries_europe.geojson (Natural Earth 10m)
Output:  map/data.js  (window.M = {...})
Also prints measured land area (equal-area) for the Stats doc.
"""
import json
import math
import sys
from pathlib import Path

from shapely.geometry import Polygon, MultiPolygon, shape, box
from shapely.ops import unary_union
import shapely
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import place_outline as P  # projection + placement live in one place

ROOT = Path(__file__).resolve().parents[2]
U = P.UNITS_PER_KM
NEAR_BOX_LL = (1.0, 50.5, 13.0, 58.5)   # detailed neighbors here
NEAR_TOL_KM, FAR_TOL_KM, SOM_TOL_KM = 0.12, 1.5, 0.05


def km_geom_to_units(g):
    return shapely.transform(g, lambda a: a * [U, -U])


def ll_geom_to_km(g):
    def f(a):
        out = a.copy()
        lon, lat = a[:, 0], a[:, 1]
        out[:, 0] = (lon - P.LON0) * P.KM_PER_DEG * math.cos(math.radians(P.LAT0))
        out[:, 1] = (lat - P.LAT0) * P.KM_PER_DEG
        return out
    return shapely.transform(g, f)


def km_to_ll_geom(g):
    def f(a):
        out = a.copy()
        out[:, 0] = P.LON0 + a[:, 0] / (P.KM_PER_DEG * math.cos(math.radians(P.LAT0)))
        out[:, 1] = P.LAT0 + a[:, 1] / P.KM_PER_DEG
        return out
    return shapely.transform(g, f)


def equal_area_km2(g_ll):
    """Sinusoidal (equal-area) area of a lon/lat geometry, km2."""
    def f(a):
        out = a.copy()
        out[:, 0] = a[:, 0] * P.KM_PER_DEG * np.cos(np.radians(a[:, 1]))
        out[:, 1] = a[:, 1] * P.KM_PER_DEG
        return out
    return shapely.transform(g_ll, f).area


# South coast (Max, 12/18/2026): from the Ems west until the Dutch coast starts
# to round down, Somland's south coast follows the Dutch mainland coast across a
# narrow river (the Jonsvin). West of that it stays as drawn. The neck to Germany
# is widened and rounded so it blends into East Frisia instead of touching at a point.
MATCH_LON = (5.90, 7.30)      # turn-down point .. past the Ems
RIVER_KM = 2.0                # Jonsvin width along the matched stretch
TAPER_TO = (5.55, 53.64)      # where the matched coast rejoins the drawn coast
EAST_TOP = (7.30, 53.60)      # fill stays below Somland's southeast coast
NECK_BOX = (7.02, 53.40, 7.45, 53.95)
NECK_ROUND_KM = 7.0           # radius of the fillet that widens the neck
HOLE_MAX_KM2 = 60             # enclosed water smaller than this is filled
SMOOTH_SIMPLIFY_KM, SMOOTH_ITER = 0.12, 3
TICK_KM = 0.25
ARCHIPELAGO_MAX_LON = 5.6


def real_mainlands():
    feats = json.loads((ROOT / "src/realworld/ne10m_countries_europe.geojson").read_text())["features"]
    real = {f["properties"]["name"]: ll_geom_to_km(shape(f["geometry"])).buffer(0) for f in feats
            if f["properties"]["name"] in ("Netherlands", "Germany")}
    return {k: max(v.geoms, key=lambda g: g.area) for k, v in real.items()}


def match_south_coast(som):
    mains = real_mainlands()
    nl_main, de_main = mains["Netherlands"], mains["Germany"]
    w, e = MATCH_LON
    zone = ll_geom_to_km(Polygon([(w + 0.05, 52.9), (e, 52.9), EAST_TOP, (6.95, 53.85),
                                  (TAPER_TO[0] - 0.1, 53.9), (TAPER_TO[0] - 0.1, TAPER_TO[1]),
                                  TAPER_TO, (w + 0.05, 53.38)]))
    fill = zone.difference(unary_union([nl_main.buffer(RIVER_KM), de_main]))
    parts = [g for g in getattr(fill, "geoms", [fill]) if g.intersects(som.buffer(0.5))]
    som = unary_union([som, *parts]).buffer(0)
    # neck: round the junction with East Frisia (morphological closing, local)
    win = ll_geom_to_km(box(*NECK_BOX))
    both = unary_union([som, de_main]).intersection(win)
    closed = both.buffer(NECK_ROUND_KM).buffer(-NECK_ROUND_KM).intersection(win.buffer(-0.5))
    added = closed.difference(de_main).difference(nl_main.buffer(RIVER_KM))
    som = unary_union([som, added]).buffer(0)
    # fill small enclosed water left between old and new coast
    out = []
    for p in getattr(som, "geoms", [som]):
        holes = [h for h in p.interiors if Polygon(h).area > HOLE_MAX_KM2]
        out.append(Polygon(p.exterior, holes))
    return unary_union(out)


def chaikin(coords, n):
    pts = np.asarray(coords[:-1])
    for _ in range(n):
        q = 0.75 * pts + 0.25 * np.roll(pts, -1, axis=0)
        r = 0.25 * pts + 0.75 * np.roll(pts, -1, axis=0)
        pts = np.empty((len(pts) * 2, 2)); pts[0::2] = q; pts[1::2] = r
    return np.vstack([pts, pts[:1]])


def smooth(g):
    # remove pen ticks and hairline notches on the mainland only (islands stay
    # exactly as drawn); crumbs the clean-up breaks off the mainland are dropped
    parts = list(getattr(g, "geoms", [g]))
    main = max(parts, key=lambda q: q.area)
    clean = main.buffer(TICK_KM).buffer(-TICK_KM).buffer(-TICK_KM).buffer(TICK_KM)
    clean = max(getattr(clean, "geoms", [clean]), key=lambda q: q.area)
    def keep(q):  # pen specks by the mainland (east of the archipelago) go
        lon = P.km_to_ll(q.centroid.x, q.centroid.y)[0]
        return not (q.area < 1.0 and lon > ARCHIPELAGO_MAX_LON)
    g = unary_union([clean, *[q for q in parts if q is not main and keep(q)]])
    out = []
    for p in getattr(g, "geoms", [g]):
        p = p.simplify(SMOOTH_SIMPLIFY_KM)
        if p.is_empty:
            continue
        ext = chaikin(list(p.exterior.coords), SMOOTH_ITER)
        holes = [chaikin(list(i.coords), SMOOTH_ITER) for i in p.interiors if Polygon(i).area > HOLE_MAX_KM2]
        out.append(Polygon(ext, holes).buffer(0))
    return unary_union(out)


def to_path(g, nd=1):
    parts = []
    polys = g.geoms if hasattr(g, "geoms") else [g]
    for p in polys:
        if p.is_empty or p.geom_type != "Polygon":
            continue
        for ring in [p.exterior, *p.interiors]:
            c = list(ring.coords)[:-1]
            if len(c) < 3:
                continue
            parts.append("M" + "L".join(f"{round(x, nd):g},{round(y, nd):g}" for x, y in c) + "Z")
    return "".join(parts)


def main():
    trace = json.loads((ROOT / "src/trace/outline_px.json").read_text())
    polys = []
    for p in trace["polygons"]:
        if p["hole"] or len(p["pts"]) < 3:
            continue
        polys.append(Polygon([P.px_to_km(x, y) for x, y in p["pts"]]).buffer(0))
    som_km = unary_union(polys)
    som_km = match_south_coast(som_km)
    som_km = smooth(som_km)
    mainland = max(som_km.geoms, key=lambda g: g.area) if hasattr(som_km, "geoms") else som_km
    islands = [g for g in getattr(som_km, "geoms", []) if g is not mainland]

    area_ll = equal_area_km2(km_to_ll_geom(som_km))
    area_main = equal_area_km2(km_to_ll_geom(mainland))

    # Neighbors: real data, with Somland cut out so nothing overlaps.
    near = ll_geom_to_km(box(*NEAR_BOX_LL))
    cut = som_km.buffer(0.02)
    nb = []
    feats = json.loads((ROOT / "src/realworld/ne10m_countries_europe.geojson").read_text())["features"]
    cut_area = {}
    for f in feats:
        name = f["properties"].get("name_en") or f["properties"].get("name")
        g = ll_geom_to_km(shape(f["geometry"])).buffer(0)
        before = g.area
        g = g.difference(cut)
        # drop slivers the cut leaves behind (pieces < 3 km2 touching Somland)
        near_cut = cut.buffer(0.3)
        parts = [q for q in getattr(g, "geoms", [g]) if not (q.area < 3 and q.intersects(near_cut))]
        g = unary_union(parts) if parts else g.difference(g)
        lost = before - g.area
        if lost > 0.5:
            cut_area[name] = round(lost)
        gn = g.intersection(near).simplify(NEAR_TOL_KM)
        gf = g.difference(near).simplify(FAR_TOL_KM)
        g = unary_union([gn, gf]).buffer(0)
        if g.is_empty:
            continue
        rp = g.representative_point()
        nb.append({"n": name, "a3": f["properties"].get("adm0_a3"),
                   "d": to_path(km_geom_to_units(g)),
                   "lab": [round(rp.x * U), round(-rp.y * U)], "km2": round(g.area)})

    som_u = km_geom_to_units(som_km)
    mb = km_geom_to_units(som_km).bounds  # home view = all of Somland, islands included
    pad = 12 * U
    data = {
        "meta": {"stage": 1, "built": "12/18/2026"},
        "somland": to_path(som_u),
        "nb": nb,
        "home": [round(mb[0] - pad), round(mb[1] - pad), round(mb[2] - mb[0] + 2 * pad), round(mb[3] - mb[1] + 2 * pad)],
        "stats": {"land_km2": round(area_ll), "mainland_km2": round(area_main),
                  "islands_km2": round(area_ll - area_main), "islands": len(islands)},
        "cut_from_neighbors_km2": cut_area,
    }
    out = ROOT / "map" / "data.js"
    out.parent.mkdir(exist_ok=True)
    out.write_text("// Generated by tools/map/build_base.py. Do not edit by hand.\nwindow.M=" +
                   json.dumps(data, separators=(",", ":")) + ";\n")
    print(json.dumps({k: data[k] for k in ("home", "stats", "cut_from_neighbors_km2")}),
          f"{out.stat().st_size/1e6:.2f} MB")


if __name__ == "__main__":
    main()
