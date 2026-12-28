"""Borrow the bends of real European roads (Natural Earth 1:10m roads, public domain).

Real motorways are not straight lines and not sine waves: they drift, bend around
villages, wetlands and old field patterns, then straighten again. This module cuts
pieces out of real motorways and main roads in flat countries near Somland (the
Netherlands, Germany, Denmark, Belgium, Poland) and lays their sideways bends onto
Somland's own route between two of its chosen points. The route still goes where
it was designed to go; only the character of the line comes from a real road.

Profiles are cached in src/realworld/ne_road_profiles.json with the name of the real
road each one comes from.
"""
import json, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "src/realworld/ne_road_profiles.json"
NE = Path("/tmp/ne/roads")
FLAT = {"NLD", "DEU", "DNK", "BEL", "POL"}


def _build_cache():
    import shapefile
    from shapely.geometry import LineString, MultiLineString
    from shapely.ops import linemerge
    r = shapefile.Reader(str(NE))
    from shapely.geometry import shape as shp, Point
    adm = shapefile.Reader("/tmp/ne/adm")
    C = {"NLD": "NL", "DEU": "DE", "DNK": "DK", "POL": "PL", "BEL": "BE"}
    polys = [(C[rec["ADM0_A3"]], shp(s_.__geo_interface__)) for s_, rec in zip(adm.shapes(), adm.records()) if rec["ADM0_A3"] in C]
    groups = {}
    for sr, rec in zip(r.shapes(), r.records()):
        if rec["continent"] != "Europe": continue
        lon, lat = sr.points[0]
        if not (3 <= lon <= 20 and 50.5 <= lat <= 57.5): continue      # the flat North European plain
        kind = "A" if rec["expressway"] == 1 else ("R" if rec["type"] in ("Major Highway", "Secondary Highway") else None)
        if kind is None: continue
        pts = sr.points; parts = list(sr.parts) + [len(pts)]
        name = (rec["name"] or rec["label"] or "").strip() or "unnamed"
        for a, b in zip(parts[:-1], parts[1:]):
            if b - a >= 2:
                mx, my = pts[(a + b) // 2]
                cc = next((c for c, pg in polys if pg.contains(Point(mx, my))), None)
                if cc is None: continue
                groups.setdefault((kind, cc, name), []).append(LineString(pts[a:b]))
    out = []
    for (kind, cc, name), lines in groups.items():
        m = linemerge(MultiLineString(lines))
        for g in getattr(m, "geoms", [m]):
            P = np.array(g.coords)
            lat0 = math.radians(P[:, 1].mean())
            km = np.c_[(P[:, 0]) * 111.32 * math.cos(lat0), P[:, 1] * 110.57]
            if len(km) < 4: continue
            L = np.sum(np.hypot(*np.diff(km, axis=0).T))
            if L < 15: continue
            out.append(dict(kind=kind, cc=cc, name=name, km=np.round(km - km[0], 3).tolist(),
                            lonlat=[round(P[0, 0], 3), round(P[0, 1], 3)]))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    json.dump(dict(source="Natural Earth 1:10m roads (public domain), naturalearthdata.com", lines=out), open(CACHE, "w"))
    return out


def label(l):
    n, cc = l["name"], l["cc"]
    full = dict(NL="Netherlands", DE="Germany", DK="Denmark", PL="Poland", BE="Belgium")[cc]
    if not n.isdigit(): return f"{n} ({full})" if n != "unnamed" else f"a main road in {full}"
    if l["kind"] == "A":
        return {"NL": f"A{n}", "DE": f"A{n}", "DK": f"E{n}", "PL": f"S{n}", "BE": f"A{n}"}[cc] + f" ({full})"
    return {"NL": f"N{n}", "DE": f"B{n}", "DK": f"route {n}", "PL": f"road {n}", "BE": f"N{n}"}[cc] + f" ({full})"


def load():
    if CACHE.exists(): return json.loads(CACHE.read_text())["lines"]
    return _build_cache()


def _resample(P, n):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    t = np.linspace(0, d[-1], n)
    return np.c_[np.interp(t, d, P[:, 0]), np.interp(t, d, P[:, 1])]


def candidates(kind, length_km, rng, k=60):
    """Windows cut from real roads whose chord is about length_km long. Returns
    (offset profile as fraction of chord, at 200 points along the chord, source label)."""
    lines = [l for l in load() if l["kind"] == kind]
    out = []
    order = rng.permutation(len(lines))
    for i in order:
        l = lines[i]; P = np.array(l["km"])
        P = _resample(P, max(50, int(np.sum(np.hypot(*np.diff(P, axis=0).T)) / .5)))
        n = len(P)
        for _ in range(4):
            a = rng.integers(0, max(1, n - 5))
            # walk forward until the chord reaches the wanted length
            ch = np.hypot(*(P[a:] - P[a]).T)
            idx = np.nonzero(ch >= length_km)[0]
            if not len(idx): break
            b = a + idx[0]
            W = P[a:b + 1]
            if len(W) < 4: continue
            c = W[-1] - W[0]; L = np.hypot(*c); u = c / L; nrm = np.array([-u[1], u[0]])
            along = (W - W[0]) @ u; off = (W - W[0]) @ nrm
            if np.any(np.diff(along) < -0.05): continue          # doubles back: not a usable piece
            t = np.linspace(0, L, 200)
            prof = np.interp(t, along, off) / L
            mx = np.abs(prof).max()
            if mx < .012 or mx > .07: continue                   # too dead straight, or too loopy
            out.append((prof, label(l), mx))
            break
        if len(out) >= k: break
    return out


def apply(route, pis_s, kind, seed, units_per_km=7.66, avoid=None):
    """route: dense polyline (the designed alignment). pis_s: arc-length positions (units)
    of the chosen points along it; offsets are zero there. avoid(points)->penalty lets the
    caller reject pieces that push the road into the sea. Returns new polyline and sources."""
    rng = np.random.default_rng(seed)
    P = np.asarray(route, float)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    T = np.gradient(P, axis=0); T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
    N = np.c_[-T[:, 1], T[:, 0]]
    off = np.zeros(len(P)); src = []
    for s0, s1 in zip(pis_s[:-1], pis_s[1:]):
        L = s1 - s0
        if L < 8: continue
        m = (d >= s0) & (d <= s1)
        t = (d[m] - s0) / L
        best = None
        for prof, label, mx in candidates(kind, L / units_per_km, rng):
            o = np.interp(t, np.linspace(0, 1, 200), prof) * L
            o *= np.sin(np.pi * t) ** .35 * float(__import__('os').environ.get('REALAMP', '1'))                      # ease to zero at the chosen points
            if np.random.default_rng().random() < 0 and False: pass
            Q = P[m] + N[m] * o[:, None]
            pen = avoid(Q) if avoid else 0
            score = pen * 100 + abs(mx - .03)
            if best is None or score < best[0]: best = (score, o, label)
            if pen == 0 and abs(mx - .03) < .012: break
        if best:
            off[m] = best[1]; src.append(dict(from_s=round(s0, 1), to_s=round(s1, 1), like=best[2]))
    Q = P + N * off[:, None]
    return [tuple(map(float, q)) for q in Q], src
