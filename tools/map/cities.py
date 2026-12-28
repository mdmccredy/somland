"""Street networks for every Somland town (suggestion, not canon).

Method: tensor-field street modelling (Chen et al. 2008, "Interactive Procedural
Street Modeling"). Each town gets an orientation field blended from
  - a radial/concentric field around the old market (medieval cores),
  - fields aligned with the main roads that enter it (ribbon development),
  - several grid patches at their own angles (planned 19th and 20th-century districts),
  - smooth noise (strong in the suburbs for curving streets).
Streets are traced as streamlines of the field and its perpendicular, with a spacing
that grows from the centre outward (about 45 m in the old town to 160 m in suburbs,
much larger in industrial estates). Long, widely spaced streamlines become the main
streets. Parks, a green ring on the old walls (Mayerbvin), forests and the urban
footprint are written too.

Output: src/roads/cities.json
"""
import json, math, sys, time
from pathlib import Path
import numpy as np
from numba import njit
from shapely.geometry import LineString, Point, Polygon, MultiLineString, box
from shapely.ops import unary_union
from shapely import STRtree, simplify

sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import *
import net as NET
import roads_def as RD

OUT = ROOT / "src" / "roads"
U = 7.66
RES = 0.25           # field raster, map units (about 33 m)
H = 0.2              # streamline step


# ------------------------------------------------------------------ noise
def value_noise(shape, cell, seed):
    r = np.random.default_rng(seed)
    gy, gx = shape[0] // cell + 3, shape[1] // cell + 3
    g = r.uniform(-1, 1, (gy, gx))
    y = np.arange(shape[0]) / cell; x = np.arange(shape[1]) / cell
    y0 = y.astype(int); x0 = x.astype(int); fy = y - y0; fx = x - x0
    fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
    a = g[y0][:, x0]; b = g[y0][:, x0 + 1]; c = g[y0 + 1][:, x0]; d = g[y0 + 1][:, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy)[:, None] + (c * (1 - fx) + d * fx) * fy[:, None]


def fbm(shape, cell, seed, oct=3):
    out = np.zeros(shape); amp = 1; tot = 0
    for o in range(oct):
        out += amp * value_noise(shape, max(2, int(cell / 2 ** o)), seed + o); tot += amp; amp *= .5
    return out / tot


# ------------------------------------------------------------------ tracing (numba)
@njit(cache=True)
def _theta(TH, x, y, ox, oy):
    i = (y - oy) / 0.25; j = (x - ox) / 0.25
    i0 = int(i); j0 = int(j)
    if i0 < 0 or j0 < 0 or i0 >= TH.shape[0] - 1 or j0 >= TH.shape[1] - 1: return 0.0, 0.0, False
    fi = i - i0; fj = j - j0
    # interpolate the doubled-angle vector so the field stays smooth
    c = 0.0; s = 0.0
    for di in range(2):
        for dj in range(2):
            w = (fi if di else 1 - fi) * (fj if dj else 1 - fj)
            t = TH[i0 + di, j0 + dj]
            c += w * math.cos(2 * t); s += w * math.sin(2 * t)
    t = 0.5 * math.atan2(s, c)
    return math.cos(t), math.sin(t), True


@njit(cache=True)
def _occ_near(OCC, OIX, x, y, ox, oy, r, lid, idx, selfgap):
    ci = int((y - oy) / 0.25); cj = int((x - ox) / 0.25); k = int(r / 0.25) + 1
    r2 = r * r
    for i in range(max(0, ci - k), min(OCC.shape[0], ci + k + 1)):
        for j in range(max(0, cj - k), min(OCC.shape[1], cj + k + 1)):
            o = OCC[i, j]
            if o < 0: continue
            if o == lid and abs(OIX[i, j] - idx) < selfgap: continue
            dy = oy + (i + .5) * 0.25 - y; dx = ox + (j + .5) * 0.25 - x
            if dx * dx + dy * dy <= r2: return True
    return False


@njit(cache=True)
def _trace_dir(TH, MASK, DS, OCC, OIX, x, y, sx, sy, minor, ox, oy, lid, h, maxn, dtest_f, start_idx, sgn):
    xs = np.empty(maxn); ys = np.empty(maxn); n = 0
    px, py = sx, sy
    for step in range(maxn):
        c, s, ok = _theta(TH, x, y, ox, oy)
        if not ok: break
        if minor: c, s = -s, c
        if c * px + s * py < 0: c, s = -c, -s
        # midpoint (RK2)
        mx = x + c * h * .5; my = y + s * h * .5
        c2, s2, ok = _theta(TH, mx, my, ox, oy)
        if not ok: break
        if minor: c2, s2 = -s2, c2
        if c2 * c + s2 * s < 0: c2, s2 = -c2, -s2
        nx = x + c2 * h; ny = y + s2 * h
        i = int((ny - oy) / 0.25); j = int((nx - ox) / 0.25)
        if i < 0 or j < 0 or i >= MASK.shape[0] or j >= MASK.shape[1] or MASK[i, j] == 0:
            xs[n] = nx; ys[n] = ny; n += 1
            break
        ds = DS[i, j]
        idx = start_idx + sgn * (step + 1)
        if _occ_near(OCC, OIX, nx, ny, ox, oy, ds * dtest_f, lid, idx, int(3 * ds / h) + 4):
            xs[n] = nx; ys[n] = ny; n += 1
            break
        xs[n] = nx; ys[n] = ny; n += 1
        px, py = c2, s2; x, y = nx, ny
    return xs[:n], ys[:n]


@njit(cache=True)
def _mark(OCC, OIX, xs, ys, ox, oy, lid, idx0):
    for k in range(xs.shape[0]):
        i = int((ys[k] - oy) / 0.25); j = int((xs[k] - ox) / 0.25)
        if 0 <= i < OCC.shape[0] and 0 <= j < OCC.shape[1]:
            OCC[i, j] = lid; OIX[i, j] = idx0 + k


@njit(cache=True)
def trace_all(TH, MASK, DS, OCCA, OIXA, OCCB, OIXB, seeds, fams, ox, oy, h, maxn, dsep_mul, dtest_f, lid0):
    """Trace streamlines from seeds. fams[k]=0 major, 1 minor. Returns flat arrays."""
    outx = []; outy = []; outl = []
    lid = lid0
    for k in range(seeds.shape[0]):
        x = seeds[k, 0]; y = seeds[k, 1]; minor = fams[k] == 1
        i = int((y - oy) / 0.25); j = int((x - ox) / 0.25)
        if i < 0 or j < 0 or i >= MASK.shape[0] or j >= MASK.shape[1] or MASK[i, j] == 0: continue
        ds = DS[i, j] * dsep_mul
        OCC = OCCB if minor else OCCA; OIX = OIXB if minor else OIXA
        if _occ_near(OCC, OIX, x, y, ox, oy, ds, -9, 0, 0): continue
        c, s, ok = _theta(TH, x, y, ox, oy)
        if not ok: continue
        if minor: c, s = -s, c
        lid += 1
        ax, ay = _trace_dir(TH, MASK, DS, OCC, OIX, x, y, c, s, minor, ox, oy, lid, h, maxn, dtest_f * dsep_mul, 100000, 1)
        bx, by = _trace_dir(TH, MASK, DS, OCC, OIX, x, y, -c, -s, minor, ox, oy, lid, h, maxn, dtest_f * dsep_mul, 100000, -1)
        n = ax.shape[0] + bx.shape[0] + 1
        if n * h < 1.0: continue
        xs = np.empty(n); ys = np.empty(n)
        nb = bx.shape[0]
        for q in range(nb): xs[q] = bx[nb - 1 - q]; ys[q] = by[nb - 1 - q]
        xs[nb] = x; ys[nb] = y
        for q in range(ax.shape[0]): xs[nb + 1 + q] = ax[q]; ys[nb + 1 + q] = ay[q]
        _mark(OCC, OIX, xs, ys, ox, oy, lid, 100000 - nb)
        outx.append(xs); outy.append(ys); outl.append(lid)
    return outx, outy, outl


# ------------------------------------------------------------------ one town
def blob(c, r, seed, wob=.3, n=96):
    rr = np.random.default_rng(seed); ph = rr.uniform(0, 6.3, 4)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    rad = r * (1 + wob * (.5 * np.sin(2 * a + ph[0]) + .3 * np.sin(3 * a + ph[1]) + .15 * np.sin(5 * a + ph[2]) + .08 * np.sin(9 * a + ph[3])))
    return Polygon(np.c_[c[0] + rad * np.cos(a), c[1] + rad * np.sin(a)])


def bastion_ring(c, r, nb, seed):
    """Star-shaped old fortification line (like Groningen, Bremen or Copenhagen's ramparts)."""
    rr = np.random.default_rng(seed)
    pts = []
    for k in range(nb):
        a0 = 2 * np.pi * k / nb + rr.uniform(-.08, .08)
        for da, f in ((-.32, 1.0), (-.12, 1.0), (0, 1.22), (.12, 1.0)):
            a = a0 + da * 2 * np.pi / nb
            q = r * f * (1 + .06 * math.sin(3 * a0 + 1))
            pts.append((c[0] + q * math.cos(a), c[1] + q * math.sin(a)))
    return Polygon(pts).buffer(0)


def make_town(name, c, R_km, M, land, roads_lines, motor_lines, exclude, seed):
    Ru = R_km * U
    big = R_km >= 4.5
    rr = np.random.default_rng(seed)
    # arterials: main roads that enter the town, plus a few extra radials in big towns
    near = Point(c).buffer(Ru * 1.25)
    arts = []
    for L in roads_lines:
        g = L.intersection(near)
        for s in getattr(g, "geoms", [g]):
            if s.geom_type == "LineString" and s.length > 3: arts.append(s)
    n_extra = int(2 + R_km * .7) if big else (1 if R_km > 3 else 0)
    have = [math.atan2(*(np.array(a.interpolate(.5, normalized=True).coords[0]) - c)[::-1]) for a in arts]
    for k in range(n_extra * 3):
        if n_extra <= 0: break
        t = rr.uniform(-math.pi, math.pi)
        if any(abs((t - h + math.pi) % (2 * math.pi) - math.pi) < .45 for h in have): continue
        have.append(t); n_extra -= 1
        pts = [(c[0] + Ru * f * math.cos(t + .12 * math.sin(f * 5 + k)), c[1] + Ru * f * math.sin(t + .12 * math.sin(f * 5 + k)))
               for f in np.linspace(.08, 1.05, 10)]
        arts.append(LineString(NET.meander(pts, 1.5, 20, seed * 7 + k, taper=3)))
    # footprint: noisy disc plus ribbons along the main roads, on land only
    fp = blob(c, Ru * .9, seed, .34)
    rib = unary_union([a.buffer(Ru * .11) for a in arts]).intersection(blob(c, Ru * 1.12, seed + 1, .25))
    fp = unary_union([fp, rib]).buffer(Ru * .06).buffer(-Ru * .06)
    fp = fp.intersection(land.buffer(-.25)).difference(exclude)
    if fp.is_empty: return None
    fp = max(getattr(fp, "geoms", [fp]), key=lambda g: g.area) if fp.geom_type != "Polygon" else fp
    # parks and green belt
    parks = []
    r_old = Ru * (.11 if big else .16)
    if name == "Mayerbvin":
        wall_in = bastion_ring(c, r_old, 9, seed)
        wall = wall_in.buffer(1.3).difference(wall_in)
        parks.append(wall)
        ring_blvd = np.array(wall_in.buffer(1.75).simplify(.2).exterior.coords)
        parks.append(blob((c[0] + Ru * .55, c[1] + Ru * .38), Ru * .1, seed + 5, .35))    # city forest, southeast
        parks.append(blob((c[0] - Ru * .3, c[1] - Ru * .25), Ru * .06, seed + 6, .3))
        parks.append(blob((c[0] + Ru * .18, c[1] - Ru * .34), Ru * .05, seed + 7, .3))
        parks.append(blob((c[0] - Ru * .1, c[1] + Ru * .3), Ru * .045, seed + 8, .3))
    else:
        for k in range(max(1, int(R_km / 2))):
            a = rr.uniform(0, 6.3); d = rr.uniform(.25, .6) * Ru
            parks.append(blob((c[0] + d * math.cos(a), c[1] + d * math.sin(a)), Ru * rr.uniform(.05, .09), seed + 20 + k, .3))
    parks = unary_union(parks).intersection(fp)
    if name != 'Mayerbvin': ring_blvd = None
    # industrial estates by the motorways
    ind = []
    for L in motor_lines:
        g = L.intersection(fp.buffer(-1))
        for s in getattr(g, "geoms", [g]):
            if s.geom_type == "LineString" and s.length > 8:
                q = s.interpolate(rr.uniform(.3, .7), normalized=True)
                if Point(q).distance(Point(c)) > Ru * .45:
                    ind.append(blob((q.x + rr.normal(0, 2), q.y + rr.normal(0, 2)), Ru * rr.uniform(.06, .1), seed + 40 + len(ind), .35))
    ind = unary_union(ind).intersection(fp) if ind else Polygon()

    # raster
    pad = 2
    x0, y0, x1, y1 = fp.bounds; x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
    nx = int((x1 - x0) / RES) + 1; ny = int((y1 - y0) / RES) + 1
    X = x0 + (np.arange(nx) + .5) * RES; Y = y0 + (np.arange(ny) + .5) * RES
    XX, YY = np.meshgrid(X, Y)
    D = np.hypot(XX - c[0], YY - c[1]) / Ru
    # orientation field: sum of doubled-angle vectors
    cx = np.zeros_like(XX); sx = np.zeros_like(XX)
    def addf(phi, w):
        nonlocal cx, sx
        cx += w * np.cos(2 * phi); sx += w * np.sin(2 * phi)
    addf(np.arctan2(YY - c[1] - 1.5, XX - c[0] + 1.0), 1.3 * np.exp(-(D / (.12 if big else .18)) ** 2))   # radial / ring streets in the old core
    for a in arts:   # along the main roads
        P = np.array(a.coords)
        for k in range(0, len(P) - 1, 3):
            p0, p1 = P[k], P[min(k + 3, len(P) - 1)]
            phi = math.atan2(p1[1] - p0[1], p1[0] - p0[0]); m = (p0 + p1) / 2
            w = 1.0 * np.exp(-((XX - m[0]) ** 2 + (YY - m[1]) ** 2) / (3.0 ** 2))
            addf(np.full_like(XX, phi), w)
    ng = int(8 + R_km * 2.6)
    for k in range(ng):   # grid districts
        a = rr.uniform(0, 6.3); d = math.sqrt(rr.uniform(.04, 1)) * Ru * .9
        m = (c[0] + d * math.cos(a), c[1] + d * math.sin(a))
        sig = Ru * rr.uniform(.1, .2)
        addf(np.full_like(XX, rr.uniform(0, math.pi)), 1.6 * np.exp(-((XX - m[0]) ** 2 + (YY - m[1]) ** 2) / sig ** 2))
    TH = 0.5 * np.arctan2(sx, cx)
    amp = np.where(D < .14, .85, np.where(D < .45, .14, .45))
    TH = TH + amp * fbm(XX.shape, int(9 / RES), seed + 3) * 1.6
    # density (street spacing in map units)
    DS = np.where(D < r_old / Ru, .36, np.where(D < .35, .58, np.where(D < .65, .8, 1.15))) * (1 if big else 1.08)
    DS = DS * np.exp(.12 * fbm(XX.shape, int(6 / RES), seed + 9) + .45 * fbm(XX.shape, int(14 / RES), seed + 11) * (D > .2))
    # mask
    from shapely import contains_xy
    square = blob((c[0] + rr.normal(0, .6), c[1] + rr.normal(0, .6)), .9 if big else .6, seed + 2, .2)
    dom = fp.difference(parks.buffer(.05)).difference(square)
    MASK = contains_xy(dom, XX, YY).astype(np.uint8)
    if not ind.is_empty:
        DS = np.where(contains_xy(ind, XX, YY), 2.4, DS)
    DS = DS.astype(np.float64)
    OCCA = -np.ones(XX.shape, np.int32); OIXA = np.zeros(XX.shape, np.int32)
    OCCB = -np.ones(XX.shape, np.int32); OIXB = np.zeros(XX.shape, np.int32)
    # arterials go into both families' occupancy by their local direction
    for a in arts:
        g = a.intersection(fp)
        for s in getattr(g, "geoms", [g]):
            if s.geom_type != "LineString": continue
            P = np.array(s.segmentize(.2).coords)
            for k in range(len(P) - 1):
                i = int((P[k, 1] - y0) / RES); j = int((P[k, 0] - x0) / RES)
                if not (0 <= i < ny and 0 <= j < nx): continue
                phi = math.atan2(P[k + 1, 1] - P[k, 1], P[k + 1, 0] - P[k, 0])
                dd = abs(math.cos(phi - TH[i, j]))
                if dd > .7: OCCA[i, j] = 1
                else: OCCB[i, j] = 1
    # seeds: centre outward, alternating families
    sp = .5
    gx = np.arange(x0, x1, sp); gy = np.arange(y0, y1, sp)
    S_ = np.array([(x + rr.uniform(-.2, .2), y + rr.uniform(-.2, .2)) for y in gy for x in gx])
    S_ = S_[np.argsort(np.hypot(S_[:, 0] - c[0], S_[:, 1] - c[1]) + rr.uniform(0, 3, len(S_)))]
    lines_main, lines = [], []
    # pass 1: main streets, wide spacing, inner and middle districts
    seeds = np.repeat(S_[::3], 2, axis=0); fams = np.tile([0, 1], len(S_[::3])).astype(np.int8)
    ox_, oy_, ol = trace_all(TH, MASK, DS, OCCA, OIXA, OCCB, OIXB, seeds, fams, x0, y0, H, 4000, 7.5, .55, 10)
    for xs, ys in zip(ox_, oy_):
        P_ = np.c_[xs, ys]
        if len(xs) * H > 8 and np.hypot(*(P_[len(P_) // 2] - np.array(c))) > r_old * 1.5: lines_main.append(P_)
    # pass 2: all streets
    seeds = np.repeat(S_, 2, axis=0); fams = np.tile([0, 1], len(S_)).astype(np.int8)
    ox2, oy2, _ = trace_all(TH, MASK, DS, OCCA, OIXA, OCCB, OIXB, seeds, fams, x0, y0, H, 1500, 1.0, .5, 200000)
    for xs, ys in zip(ox2, oy2): lines.append(np.c_[xs, ys])
    if ring_blvd is not None: lines_main.append(ring_blvd)
    # gates: the main roads continue through the old walls to the market
    for a in arts:
        for e in (a.coords[0], a.coords[-1]):
            v = np.array(e) - np.array(c); d = np.hypot(*v)
            if d < r_old * 1.6:
                u = v / max(d, 1e-9); w = np.array([-u[1], u[0]])
                pts_ = [np.array(c) + u * r_old * f + w * .25 * math.sin(f * 7 + seed) for f in np.linspace(1.5, .25, 9)]
                lines_main.append(np.array([e] + pts_))
    return dict(fp=fp, parks=parks, ind=ind, arts=arts, main=lines_main, streets=lines, r_old=r_old, c=c, Ru=Ru)


def join_ends(lines, tol):
    """Close small gaps: extend dangling street ends to the nearest street within tol."""
    geoms = [LineString(l) for l in lines if len(l) > 1]
    tree = STRtree(geoms)
    add = []
    for gi, g in enumerate(geoms):
        for e in (g.coords[0], g.coords[-1]):
            p = Point(e)
            best = None; bd = tol
            for k in tree.query(p.buffer(tol)):
                if k == gi: continue
                d = geoms[k].distance(p)
                if 1e-3 < d < bd: bd, best = d, k
            if best is not None:
                q = geoms[best].interpolate(geoms[best].project(p))
                add.append(np.array([e, q.coords[0]]))
    return lines + add


def build():
    t0 = time.time()
    M = load_M(); S = state_shape(M); land = S
    N = json.loads((OUT / "net.json").read_text())
    road_lines = [LineString(r["p"]) for r in N["roads"] if r["cls"] == "R"]
    motor = [LineString(r["p"]) for r in N["roads"] if r["cls"] == "A"]
    # airport grounds stay clear
    C = json.loads((OUT / "city.json").read_text())
    airport = Polygon(C["mck"]["grounds"]).buffer(2.5)
    mbuf = unary_union([m.buffer(.55) for m in motor])
    exclude = airport
    out = dict(towns={}, urban=[], parks=[], streets=[], main=[], forest=[])
    only = sys.argv[1:]
    for i, (name, R) in enumerate(NET.TOWN_R.items()):
        if only and name not in only: continue
        c = tuple(M["towns"][name])
        t = make_town(name, c, R, M, land, road_lines, motor, exclude, 1000 + i * 17)
        if t is None: continue
        streets = [l for l in t["streets"]]
        streets = join_ends(streets, .6)
        # cut streets at motorways (they pass under or over without joining)
        sg = unary_union([LineString(l) for l in streets if len(l) > 1]).difference(mbuf)
        sg = simplify(sg, .05)
        mg = unary_union([LineString(l) for l in t["main"]]).difference(mbuf)
        mg = simplify(mg, .08)
        out["towns"][name] = dict(c=c, Ru=t["Ru"])
        out["urban"].append(t["fp"].simplify(.2))
        if not t["parks"].is_empty: out["parks"].append(t["parks"].simplify(.1))
        out["streets"] += [list(g.coords) for g in getattr(sg, "geoms", [sg]) if g.geom_type == "LineString" and g.length > .4]
        out["main"] += [list(g.coords) for g in getattr(mg, "geoms", [mg]) if g.geom_type == "LineString" and g.length > 2]
        print(f"{name:11} R={R:4.1f} km  streets {len(t['streets']):6}  main {len(t['main']):4}  {time.time()-t0:5.1f}s", flush=True)
    out["forest"] = rural_forest(M, S, unary_union(out["urban"]), N)
    urban = unary_union(out["urban"])
    js = dict(streets=out["streets"], main=out["main"],
              urban=[list(map(list, p.exterior.coords)) for p in getattr(urban, "geoms", [urban])],
              parks=[poly_rings(p) for g in out["parks"] for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > .3],
              forest=out["forest"], towns=out["towns"])
    json.dump(js, open(OUT / "cities.json", "w"))
    km = sum(LineString(s).length for s in out["streets"]) / U
    print(f"total streets {km:.0f} km, {len(out['streets'])} segments, {time.time()-t0:.0f}s")


def poly_rings(p):
    from shapely.geometry.polygon import orient
    p = orient(p, 1.0)
    return [list(map(list, p.exterior.coords))] + [list(map(list, r.coords)) for r in p.interiors]


def rural_forest(M, S, urban, N):
    """Scattered woods and heath like Denmark or the eastern Netherlands (about 8% of land)."""
    main = max(getattr(S, "geoms", [S]), key=lambda g: g.area)
    x0, y0, x1, y1 = main.bounds
    res = 0.6
    nx = int((x1 - x0) / res); ny = int((y1 - y0) / res)
    F = fbm((ny, nx), 66, 77, 5)
    thr = np.quantile(F, .925)
    import cv2
    m = (F > thr).astype(np.uint8)
    cs, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    roads = unary_union([LineString(r["p"]).buffer(.6) for r in N["roads"] if r["cls"] in "AR"])
    out = []
    for cnt in cs:
        if len(cnt) < 6: continue
        P = Polygon([(x0 + (p[0][0] + .5) * res, y0 + (p[0][1] + .5) * res) for p in cnt]).buffer(1.6, quad_segs=4).buffer(-1.6, quad_segs=4)
        if P.is_empty or P.area < 30: continue
        g = P.intersection(main.buffer(-1.5)).difference(urban.buffer(1)).difference(roads).simplify(.3)
        for p in getattr(g, "geoms", [g]):
            if p.geom_type == "Polygon" and p.area > 5: out.append(list(map(list, p.exterior.coords)))
    return out


if __name__ == "__main__":
    build()
