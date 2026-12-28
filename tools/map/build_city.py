"""Mayerbvin street network and the MBV airport layout (Claude's choice, not canon).

Re-runnable and deterministic (fixed seeds). Inputs: src/live/data.js,
src/roads/roads.json, src/mbv/mbv.json. Output: src/roads/city.json with
street_tiles, majors_land, arts_land, mck and airport extras.
Plan (suggestion):
  - Old town (r < 1.5 km): irregular medieval streets from a Voronoi net.
  - The Ring (r = 1.5 km): boulevard where the walls stood (like Vienna).
  - 19th-century grid districts (1.5 to 4.5 km), one grid per sector, aligned
    with the radial avenues.
  - Inner ring road at 4.5 km, then 20th-century districts out to the A10:
    looser grids, curving suburban streets, large industrial blocks.
  - Eight radial avenues from the centre to the A10 interchanges.
"""
import json, math, re, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import unary_union, linemerge
from shapely import voronoi_polygons, MultiPoint, affinity

sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import *
import roads_def as RD

OUT = ROOT / "src" / "roads"
U = 7.66                       # map units per km at Mayerbvin
CX, CY = RD.MAY
rng = np.random.default_rng(1848)   # the flag's year


def km(v): return v * U


def ring_poly(r_km, wob=0.06, seed=0, n=72):
    r = np.random.default_rng(seed)
    ph = r.uniform(0, 6.28, 3)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = r_km * (1 + wob * (math.sin(2 * a + ph[0]) * .6 + math.sin(3 * a + ph[1]) * .3 + math.sin(5 * a + ph[2]) * .1))
        pts.append((CX + km(rr) * math.cos(a), CY + km(rr) * math.sin(a)))
    return Polygon(pts)


def grid(region, spacing_km, angle, jitter=0.0, drop=0.0, seed=0, wave=0.0):
    """Street grid clipped to a region; optional waviness for suburbs."""
    r = np.random.default_rng(seed)
    c = region.centroid
    R = math.hypot(region.bounds[2] - region.bounds[0], region.bounds[3] - region.bounds[1])
    sp = km(spacing_km); lines = []
    for axis in (0, 1):
        k = -R
        while k <= R:
            off = k + r.uniform(-jitter, jitter) * sp
            if axis == 0:
                ys = np.linspace(-R, R, 40)
                xs = off + (wave * sp * np.sin(ys / (sp * 2.3) + r.uniform(0, 6)) if wave else 0 * ys)
                seg = np.c_[xs, ys]
            else:
                xs = np.linspace(-R, R, 40)
                ys = off + (wave * sp * np.sin(xs / (sp * 2.1) + r.uniform(0, 6)) if wave else 0 * xs)
                seg = np.c_[xs, ys]
            L = affinity.rotate(LineString(seg), angle, origin=(0, 0))
            L = affinity.translate(L, c.x, c.y)
            lines.append(L)
            k += sp
    g = unary_union(lines).intersection(region)
    segs = [s for s in getattr(g, "geoms", [g]) if s.geom_type == "LineString" and s.length > 0.05]
    if drop:
        # break long lines into block-length pieces and drop a few for variety
        out = []
        for s in segs:
            n = max(1, int(s.length / (sp * 1.0)))
            for i in range(n):
                if r.random() < drop: continue
                a, b = s.interpolate(i / n, normalized=True), s.interpolate((i + 1) / n, normalized=True)
                out.append(LineString([a, b]))
        segs = out
    return segs


def voronoi_streets(region, n, seed):
    r = np.random.default_rng(seed)
    b = region.bounds; pts = []
    while len(pts) < n:
        p = Point(r.uniform(b[0], b[2]), r.uniform(b[1], b[3]))
        if region.contains(p): pts.append(p)
    v = voronoi_polygons(MultiPoint(pts), extend_to=region.buffer(5))
    edges = unary_union([p.exterior for p in v.geoms]).intersection(region)
    return [s for s in getattr(edges, "geoms", [edges]) if s.geom_type == "LineString"]


def build():
    M = load_M(); S = state_shape(M)
    R = json.loads((OUT / "roads.json").read_text())
    road_lines = {r["id"]: LineString(r["p"]) for r in R["roads"]}
    a10 = Polygon(road_lines["A10"].coords)
    # airport grounds (keep streets off them)
    D = json.loads((ROOT / "src/mbv/mbv.json").read_text())
    ox, oy = RD.AIRPORT_ORIGIN; kk = 1 / RD.M_PER_UNIT
    T = lambda x, y: (ox + x * kk, oy + y * kk)
    def path_rings(d):
        out = []
        for sub in re.split(r"(?=M)", d)[1:]:
            nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", sub)]
            pts = [T(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
            if len(pts) > 2: out.append(pts)
        return out
    pave = unary_union([Polygon(p).buffer(0) for p in path_rings(D["pave"])])
    apron = unary_union([Polygon(p).buffer(0) for p in path_rings(D["apron"])])
    airport_area = unary_union([pave, apron]).convex_hull.buffer(1.2)
    motor = unary_union([road_lines[k] for k in road_lines if k.startswith("A")]).buffer(0.35)
    land = S.buffer(-0.4)

    core = ring_poly(1.5, .05, 1)
    inner = ring_poly(4.6, .07, 2)
    urban = unary_union([a10.buffer(km(1.2)), ring_poly(9.5, .12, 3)]).difference(airport_area).intersection(land)

    streets_core = voronoi_streets(core.buffer(-0.2), 240, 7)
    # Ring boulevard where the walls stood, and the inner ring road
    ring_blvd = list(core.exterior.coords)
    inner_rd = list(inner.exterior.coords)

    # 8 radial avenues, aimed at the A10 interchanges and the old roads out of town
    targets = {}
    for e in R["exits"]:
        if e["hwy"] == "A10" or e["to"].endswith("A10 interchange"):
            targets[e["n"]] = e["p"]
    angles = [math.degrees(math.atan2(p[1] - CY, p[0] - CX)) for p in targets.values()]
    extra = [-135, -45, 45, 135, 0, 90, 180, -90]
    for a in extra:
        if all(abs((a - b + 180) % 360 - 180) > 25 for b in angles): angles.append(a)
    radials = []
    for a in sorted(angles):
        t = math.radians(a)
        p0 = (CX + km(1.5) * math.cos(t), CY + km(1.5) * math.sin(t))
        p1 = (CX + km(11.5) * math.cos(t + 0.03), CY + km(11.5) * math.sin(t + 0.03))
        mid = (CX + km(6) * math.cos(t - 0.05), CY + km(6) * math.sin(t - 0.05))
        L = LineString([p0, mid, p1]).intersection(urban.buffer(km(0.8)))
        for g in getattr(L, "geoms", [L]):
            if g.geom_type == "LineString" and g.length > 3: radials.append(list(g.coords))

    # districts
    segs = []
    sectors = []
    for i, a in enumerate(sorted(angles)):
        a0 = math.radians(a); a1 = math.radians(sorted(angles)[(i + 1) % len(angles)])
        if a1 <= a0: a1 += 2 * math.pi
        wedge = Polygon([(CX, CY)] + [(CX + km(14) * math.cos(t), CY + km(14) * math.sin(t))
                                      for t in np.linspace(a0, a1, 12)])
        sectors.append((wedge, (a0 + a1) / 2))
    for j, (wedge, mid) in enumerate(sectors):
        ang = math.degrees(mid) + rng.uniform(-8, 8)
        g19 = wedge.intersection(inner).difference(core.buffer(0.3))
        segs += grid(g19, rng.uniform(0.11, 0.14), ang, jitter=.08, drop=.04, seed=10 + j)
        outer = wedge.intersection(urban).difference(inner.buffer(0.3))
        kind = j % 3
        if kind == 0:     # inter-war grid
            segs += grid(outer, rng.uniform(0.16, 0.2), ang + 20, jitter=.15, drop=.08, seed=20 + j)
        elif kind == 1:   # curving suburbs
            segs += grid(outer, rng.uniform(0.18, 0.22), ang - 15, jitter=.2, drop=.12, seed=30 + j, wave=.55)
        else:             # mixed: industrial blocks near the A10, grid inside
            ind = outer.difference(ring_poly(7.2, .1, 5))
            res = outer.intersection(ring_poly(7.2, .1, 5))
            segs += grid(ind, 0.34, ang + 5, jitter=.05, drop=.1, seed=40 + j)
            segs += grid(res, 0.17, ang + 35, jitter=.12, drop=.08, seed=50 + j, wave=.25)
    segs += streets_core
    allst = unary_union(segs).difference(motor).intersection(land).difference(airport_area)
    allst = [s for s in getattr(allst, "geoms", [allst]) if s.geom_type == "LineString" and s.length > 0.25]

    # tile the streets (~25 x 25 units) so the map can cull them
    tiles = {}
    for s in allst:
        c = s.interpolate(0.5, normalized=True)
        key = (int(c.x // 25), int(c.y // 25))
        tiles.setdefault(key, []).append(s)
    street_tiles = []
    for key, ss in tiles.items():
        d = "".join("M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in s.coords) for s in ss)
        z = math.hypot((key[0] + .5) * 25 - CX, (key[1] + .5) * 25 - CY) / U
        street_tiles.append(dict(k=6 if z < 4.6 else 7, d=d))

    majors = [dict(p=[[round(x, 2), round(y, 2)] for x, y in inner_rd + [inner_rd[0]]])] + \
             [dict(p=[[round(x, 2), round(y, 2)] for x, y in r]) for r in radials]
    arts = [dict(p=[[round(x, 2), round(y, 2)] for x, y in ring_blvd + [ring_blvd[0]]], n="")]

    # ---- airport (template 'mck' structure) ----
    rw = [dict(p=list(T(*r["a"])), q=list(T(*r["b"])), a=r["e"][0], b=r["e"][1]) for r in D["rw"]]
    taxi = []
    for t in D["tw"]:
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", t["d"])]
        taxi.append([list(T(nums[i], nums[i + 1])) for i in range(0, len(nums) - 1, 2)])
    blds = [[list(T(*p)) for p in b["p"]] for b in D["bld"] if len(b.get("p", [])) > 2]
    term = max(blds, key=lambda b: Polygon(b).area) if blds else []
    grounds = list(airport_area.buffer(-0.8).exterior.coords)
    ap_big = max(getattr(apron, "geoms", [apron]), key=lambda p: p.area)
    mck = dict(c=list(T(*D["mbv"])), runways=rw, taxi=taxi,
               apron=[list(p) for p in ap_big.exterior.coords],
               term=term, park=[], tower=[], hangars=[b for b in blds if b is not term], thangars=[], ga=[],
               grounds=[list(p) for p in grounds])
    # airport roads (not the motorway) as streets at high zoom
    ar = []
    for r in D["rd"]:
        if r["k"] in ("mw",): continue
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", r["d"])]
        pts = [T(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        if len(pts) > 1: ar.append(pts)
    street_tiles.append(dict(k=6, d="".join("M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in p) for p in ar)))
    term_c = T(3400, 2200)
    json.dump(dict(street_tiles=street_tiles, majors_land=majors, arts_land=arts, mck=mck,
                   airport=dict(code="MBV", icao="EMMB", n="Mayerbvin Omejvaol International Airport", p=list(term_c), side=-1),
                   village=dict(n="Kreüstojmerin", p=list(T(1500, 4700)))),
              open(OUT / "city.json", "w"), ensure_ascii=False)
    total_km = sum(s.length for s in allst) / U
    print(f"{len(allst)} street segments, {total_km:.0f} km of streets, {len(street_tiles)} tiles, {len(radials)} radials")
    return allst, majors, arts, mck


if __name__ == "__main__":
    build()
