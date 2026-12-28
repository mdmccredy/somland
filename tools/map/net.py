"""Somland road network v2 (suggestion, not canon).

Designed like the Danish and Dutch networks: motorways link the big cities and
skirt them (never through the centre), curve gently, and cross the sound on short
bridges. Riksveg main roads run town centre to town centre. A mesh of unnumbered
regional roads fills the countryside, islands get their own roads and ferries.

Output: src/roads/net.json  (roads, exits, shields, ferries)
"""
import json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon, MultiPoint
from shapely.ops import unary_union, nearest_points, substring
from scipy.spatial import Delaunay

sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import *
from build_roads import catmull, airport_geom
import roads_def as RD

OUT = ROOT / "src" / "roads"
U = 7.66
rng = np.random.default_rng(7)
C = RD.MAY

# ---------------------------------------------------------------- definitions
# Motorways (Autobaon). Control points; the builder smooths them and adds a gentle meander.
MOTORWAYS = [
    dict(id="A10", name="Mayerbvin Ring", ring=True,
         pts=[(15716, 20508), (15746, 20510), (15764, 20520), (15772, 20546), (15776, 20574), (15770, 20596),
              (15750, 20612), (15722, 20618), (15694, 20616), (15674, 20604), (15664, 20584), (15662, 20556),
              (15668, 20530), (15688, 20514)]),
    dict(id="A1", name="Mayerbvin – Golbirg",
         pts=[(15722, 20510), (15734, 20455), (15765, 20392), (15812, 20322), (15855, 20255), (15880, 20208), (15893, 20186)]),
    dict(id="A2", name="Mayerbvin – Solbirg – Contein – Germany (Emden)",
         pts=[(15773, 20578), (15822, 20612), (15872, 20660), (15910, 20730), (15928, 20795), (15950, 20880),
              (15978, 21000), (15996, 21130), (15998, 21260), (15992, 21360), (15972, 21480), (15938, 21600),
              (15918, 21700), (15935, 21815), (15985, 21935), (16035, 22040), (16070, 22100), (16100, 22116), (16121, 22118)]),
    dict(id="A3", name="Mayerbvin – Halnstrein – Kvinstulen – Netherlands (Groningen)",
         pts=[(15724, 20619), (15730, 20685), (15748, 20760), (15772, 20830), (15790, 20895), (15784, 20980),
              (15772, 21060), (15762, 21180), (15744, 21330), (15722, 21500), (15708, 21680), (15712, 21840),
              (15730, 21960), (15752, 22050), (15766, 22120), (15786, 22190), (15812, 22242)]),
    dict(id="A4", name="Mayerbvin – Airport – Nalmerein – Heinlein – Malkür", pts="airport"),
    dict(id="A31", name="Malkür – Mirenbirg – Contein",
         pts=[(15066, 21962), (15160, 21946), (15290, 21948), (15420, 21958), (15500, 21958), (15600, 21940),
              (15712, 21905), (15800, 21858), (15876, 21800), (15926, 21760)]),
    dict(id="A32", name="Nalmerein – Kvinstulen – Solbirg",
         pts=[(15566, 21110), (15610, 21122), (15680, 21118), (15766, 21110), (15840, 21160), (15910, 21240),
              (15960, 21300), (15995, 21330)]),
    dict(id="A41", name="Maiuld spur",
         pts=[(15262, 21398), (15222, 21388), (15172, 21340), (15150, 21262), (15158, 21180)]),
]
A4_TAIL = [(15598, 20700), (15588, 20820), (15576, 20940), (15560, 21030), (15566, 21110), (15538, 21190),
           (15470, 21240), (15400, 21270), (15334, 21318), (15250, 21412), (15184, 21510), (15158, 21600), (15134, 21720),
           (15106, 21850), (15078, 21950), (15050, 21998)]

# Riksveg main roads, centre to centre. Numbers are given later by zone.
RIKSVEG = [
    ("Mayerbvin – Golbirg old road", ["Mayerbvin", (15700, 20440), (15770, 20320), (15840, 20230), "Golbirg"]),
    ("Mayerbvin – east coast", ["Mayerbvin", (15860, 20548), (16020, 20510), (16150, 20470)]),
    ("Mayerbvin – Halnstrein", ["Mayerbvin", (15700, 20660), (15712, 20760), "Halnstrein"]),
    ("Mayerbvin – airport – west coast ferry", ["Mayerbvin", (15620, 20556), (15540, 20530), (15460, 20515), (15386, 20508)]),
    ("Halnstrein – Kvinstulen", ["Halnstrein", (15700, 20864), (15682, 20884), (15681, 20898), (15703, 20922), (15718, 20970), "Kvinstulen"]),
    ("Nalmerein – Kvinstulen", ["Nalmerein", (15560, 21070), (15640, 21100), (15700, 21075), "Kvinstulen"]),
    ("Kvinstulen – Contein", ["Kvinstulen", (15800, 21200), (15830, 21380), (15850, 21560), "Contein"]),
    ("Nalmerein – Mirenbirg", ["Nalmerein", (15490, 21280), (15470, 21500), (15475, 21760), "Mirenbirg"]),
    ("Heinlein – Mirenbirg", ["Heinlein", (15250, 21680), (15380, 21820), "Mirenbirg"]),
    ("Maiuld – Heinlein – Malkür coast road", ["Maiuld", (15142, 21300), (15140, 21450), "Heinlein", (15112, 21720), (15082, 21880), "Malkür"]),
    ("Maiuld – west lobe", ["Maiuld", (15060, 21130), (14960, 21085), (14860, 21075)]),
    ("Solbirg – Contein", ["Solbirg", (16012, 21530), (15962, 21650), "Contein"]),
]

# Rough sizes for the built-up areas (km radius). Canon populations where we have them;
# the rest are Claude's estimates for drawing only, not written to Stats or the Bible.
TOWN_R = {"Mayerbvin": 11.0, "Nalmerein": 6.8, "Halnstrein": 5.8, "Heinlein": 5.2, "Solbirg": 4.8,
          "Kvinstulen": 4.2, "Golbirg": 3.8, "Contein": 3.8, "Mirenbirg": 3.4, "Maiuld": 2.6,
          "Malkür": 2.6, "Kolgrin": 1.6}

KM = lambda v: v * U


# ---------------------------------------------------------------- helpers
def chaikin(P, n=2):
    P = np.asarray(P, float)
    for _ in range(n):
        if len(P) < 3: break
        Q = np.empty((2 * (len(P) - 1), 2))
        Q[0::2] = .75 * P[:-1] + .25 * P[1:]; Q[1::2] = .25 * P[:-1] + .75 * P[1:]
        P = np.vstack([P[0], Q, P[-1]])
    return P


def meander(pts, amp, wl, seed, taper=10.0, smooth=2):
    """One gentle, long sideways bend (amp units, wavelength wl units), zero at both ends.
    No short wiggles: real roads bend smoothly."""
    P = np.array(pts, float)
    if len(P) < 3 or amp <= 0: return [tuple(p) for p in P]
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    L = d[-1]
    r = np.random.default_rng(seed)
    ph = r.uniform(0, 6.28, 2)
    wl = max(wl, L * 1.2)   # at most about one bend per road
    off = amp * (np.sin(2 * np.pi * d / wl + ph[0]) * .8 + np.sin(2 * np.pi * d / (wl * .5) + ph[1]) * .2)
    off *= np.clip(np.minimum(d, L - d) / taper, 0, 1)
    T = np.gradient(P, axis=0); T /= np.maximum(np.hypot(*T.T), 1e-9)[:, None]
    N = np.c_[-T[:, 1], T[:, 0]]
    return [tuple(p) for p in chaikin(P + N * off[:, None], smooth)]


def resolve(M, pts):
    """Town names become a point on the edge of the old town, toward the road's next point,
    so main roads end at the old-town ring instead of meeting in one spot."""
    out = []
    for k, p in enumerate(pts):
        if isinstance(p, str):
            c = np.array(M["towns"][p]); R = TOWN_R.get(p, 2)
            r_old = KM(R) * (.11 if R >= 4.5 else .16) * 1.25
            nb = pts[k + 1] if k + 1 < len(pts) else pts[k - 1]
            nb = np.array(M["towns"][nb] if isinstance(nb, str) else nb, float)
            v = nb - c; v /= max(np.hypot(*v), 1e-9)
            if 0 < k < len(pts) - 1:   # passing through: go round, enter and leave at the ring
                out.append(tuple(c + (np.array(pts[k - 1] if not isinstance(pts[k - 1], str) else M["towns"][pts[k - 1]]) - c) / max(np.hypot(*(np.array(pts[k - 1] if not isinstance(pts[k - 1], str) else M["towns"][pts[k - 1]]) - c)), 1e-9) * r_old))
            out.append(tuple(c + v * r_old))
        else:
            out.append(p)
    return out


def azimuth(p):
    return (math.degrees(math.atan2(p[0] - C[0], -(p[1] - C[1]))) + 360) % 360   # 0 = north, clockwise


def zone_of(p):
    """Zones between radials (British rule): 1 = A1..A2, 2 = A2..A3, 3 = A3..A4, 4 = A4..A1."""
    a = azimuth(p)
    return 1 if a < 125 else 2 if a < 178 else 3 if a < 230 else 4


# ---------------------------------------------------------------- build
def build():
    M = load_M(); S = state_shape(M)
    land = S.buffer(0)
    main = max(getattr(S, "geoms", [S]), key=lambda g: g.area)
    D, T, amw = airport_geom()
    if amw[0][1] > amw[-1][1]: amw = amw[::-1]
    roads = []

    # motorways
    for i, m in enumerate(MOTORWAYS):
        if m["pts"] == "airport":
            head = [(15664, 20566), (15650, 20578)] + amw
            p = head + catmull([amw[-1]] + A4_TAIL)[1:]
            p = meander(catmull(p[::3] + [p[-1]], per=4), 1.0, 120, 100 + i, taper=25)
        else:
            p = catmull(m["pts"], closed=m.get("ring", False), per=4)
            if not m.get("ring"): p = meander(p, 1.0, 120, 100 + i, taper=20)
        roads.append(dict(id=m["id"], cls="A", name=m["name"], p=p, ring=bool(m.get("ring"))))

    # riksveg, numbered by zone then by distance from Mayerbvin
    rk = []
    for i, (name, pts) in enumerate(RIKSVEG):
        p = catmull(resolve(M, pts), per=3)
        q = np.array(p); pm = np.array(meander(p, 2.0, 70, 300 + i, taper=8, smooth=0))
        w = np.ones(len(q))
        for tn, tr in TOWN_R.items():
            tc = np.array(M["towns"][tn]); d = np.hypot(*(q - tc).T)
            w = np.minimum(w, .3 + .7 * np.clip((d - KM(tr) * .5) / (KM(tr) * .6), 0, 1))
        p = [tuple(v) for v in chaikin(q + (pm - q) * w[:, None], 2)]
        mid = LineString(p).interpolate(0.5, normalized=True)
        rk.append(dict(name=name, p=p, z=zone_of((mid.x, mid.y)), dist=Point(C).distance(mid)))
    count = {}
    for r in sorted(rk, key=lambda r: (r["z"], r["dist"])):
        count[r["z"]] = count.get(r["z"], 0) + 1
        roads.append(dict(id=f'R{r["z"]}{count[r["z"]]}0', cls="R", name=r["name"], p=r["p"]))

    # islands: one road along each larger island, plus a ferry to the mainland
    ferries = []
    isl = sorted([g for g in getattr(S, "geoms", [S]) if g.area < main.area * .5 and g.area > 2500], key=lambda g: -g.area)
    kol = Point(M["towns"]["Kolgrin"])
    for j, g in enumerate(isl):
        axis = island_spine(g)
        if axis is None: continue
        is_kol = g.buffer(2).contains(kol)
        if is_kol:   # route through Kolgrin
            axis = LineString(catmull([axis.coords[0], tuple(M["towns"]["Kolgrin"]), axis.coords[-1]], per=3))
        p = [tuple(v) for v in chaikin(LineString(axis.coords).simplify(2.5).coords, 4)]
        if not is_kol and g.area < 5000: continue
        roads.append(dict(id="R440" if is_kol else "", cls="R" if is_kol else "r",
                          name="Kolgrin island road" if is_kol else "Island road", p=p, **({} if is_kol else {"k": 3.2})))
    ferries = make_ferries(M, S, main, isl)
    roads += make_ferries.extra

    # regional road mesh (unnumbered)
    urban = unary_union([Point(M["towns"][n]).buffer(KM(r) * .75) for n, r in TOWN_R.items()])
    roads += mesh(M, main, urban, roads)
    roads = prune_dangling(roads, urban)

    # water report and clipping for minor roads
    for r in roads:
        L = LineString(r["p"]); wet = L.difference(land.buffer(0.3))
        r["km"] = round(L.length / U, 1); r["wet_km"] = round(wet.length / U, 2)
    exits = make_exits(M, roads)
    shields = make_shields(roads)
    json.dump(dict(roads=roads, exits=exits, shields=shields, ferries=ferries), open(OUT / "net.json", "w"), ensure_ascii=False)
    for r in roads:
        if r["cls"] in "AR" and r["id"]:
            print(f'{r["id"]:5} {r["km"]:6.1f} km  water {r["wet_km"]:5.2f}  {r["name"]}')
    a = sum(r["km"] for r in roads if r["cls"] == "A"); rr = sum(r["km"] for r in roads if r["cls"] == "R")
    print(f"motorway {a:.0f} km, riksveg {rr:.0f} km, regional {sum(r['km'] for r in roads if r['cls']=='r'):.0f} km;",
          len(exits), "exits,", len(shields), "shields,", len(ferries), "ferries")


def island_spine(g):
    """A centreline along the island's long axis (cross-section midpoints)."""
    g = g.buffer(-0.8)
    if g.is_empty: return None
    if g.geom_type != "Polygon": g = max(g.geoms, key=lambda x: x.area)
    xy = np.array(g.exterior.coords); c = xy.mean(0)
    w, v = np.linalg.eigh(np.cov((xy - c).T)); ax = v[:, -1]; nx = np.array([-ax[1], ax[0]])
    t = (xy - c) @ ax
    mids = []
    for s in np.linspace(t.min() + 2, t.max() - 2, 14):
        a = c + ax * s
        L = LineString([a - nx * 200, a + nx * 200]).intersection(g)
        if L.is_empty: continue
        seg = max(getattr(L, "geoms", [L]), key=lambda q: q.length)
        if seg.length > 1.5: mids.append(tuple(np.array(seg.coords).mean(0)))
    if len(mids) < 3: return None
    line = LineString(catmull(mids[::2] + [mids[-1]], per=2))
    return line if line.length > 12 else None


def make_ferries(M, S, main, isl):
    """Ferries from the archipelago to the mainland (suggestion)."""
    out = []
    kol = tuple(M["towns"]["Kolgrin"])
    routes = [("Kolgrin – Maiuld", kol, (14975, 20990), ["Kolgrin", "west lobe ferry quay"]),
              ("West coast – archipelago", (15386, 20508), None, ["R410 ferry quay", "archipelago"])]
    extra = []
    for name, a, b, ends in routes:
        if b is not None and name.startswith("Kolgrin"):   # sail from Kolgrin's shore, with a short road to the quay
            g = min(isl, key=lambda g: g.distance(Point(a)))
            q = nearest_points(g.exterior, Point(b))[0]
            extra.append(dict(id="", cls="r", name="Ferry road", p=[list(a), [q.x, q.y]], k=3.2))
            a = (q.x, q.y)
        if b is None:   # nearest big island
            g = max([g for g in isl if g.distance(Point(a)) < 400], key=lambda g: g.area / (1 + g.distance(Point(a))))
            b = nearest_points(g.buffer(-1.5), Point(a))[0].coords[0]
        # bend the crossing round islands: pick the mid point that crosses least land
        best = None
        for dx in np.linspace(-60, 60, 25):
            for dy in np.linspace(-30, 30, 7):
                m = ((a[0] + b[0]) / 2 + dx, (a[1] + b[1]) / 2 + dy)
                L = LineString(catmull([a, m, b], per=2))
                cost = L.intersection(S.buffer(-.5)).length * 50 + L.length
                if best is None or cost < best[0]: best = (cost, m)
        mid = best[1]
        out.append(dict(n=name, p=[list(q) for q in catmull([a, mid, b], per=3)], ends=[list(a), list(b)],
                        tip=f"Car ferry (suggestion), about {math.hypot(a[0]-b[0], a[1]-b[1]) / U:.0f} km"))
    make_ferries.extra = extra
    return out


def mesh(M, main, urban, roads):
    """Unnumbered regional roads: a sparse Gabriel graph of hidden waypoints."""
    core = main.buffer(-6)
    pts = []
    b = core.bounds
    from shapely.prepared import prep
    pc, pu = prep(core), prep(urban)
    for _ in range(20000):
        q = (rng.uniform(b[0], b[2]), rng.uniform(b[1], b[3]))
        if not pc.contains(Point(q)) or pu.contains(Point(q)): continue
        if all(math.hypot(q[0] - p[0], q[1] - p[1]) > 58 for p in pts): pts.append(q)
    pts += [tuple(M["towns"][n]) for n in TOWN_R if n != "Kolgrin"]
    P = np.array(pts); tri = Delaunay(P)
    edges = set()
    for s in tri.simplices:
        for a, c in ((0, 1), (1, 2), (0, 2)):
            i, j = sorted((s[a], s[c])); edges.add((i, j))
    big = [LineString(r["p"]) for r in roads if r["cls"] in "AR"]
    bigu = unary_union(big).buffer(14)
    out = []
    for k, (i, j) in enumerate(sorted(edges)):
        a, c = P[i], P[j]; m = (a + c) / 2; dij = np.hypot(*(a - c))
        dk = np.maximum(np.hypot(*(P - a).T), np.hypot(*(P - c).T)); dk[[i, j]] = 1e18
        if dk.min() < dij * 0.97: continue             # relative neighbourhood graph (sparser, more natural)
        L = LineString([a, c])
        if L.length > 120 or not main.buffer(-1).contains(L): continue
        if L.intersection(bigu).length > 0.45 * L.length: continue   # don't double a big road
        p = meander(catmull([tuple(a), tuple(m + rng.normal(0, 3, 2)), tuple(c)], per=2), 1.2, 60, 900 + k, taper=4)
        L2 = LineString(p).difference(urban.buffer(-1))
        geoms = [g for g in getattr(L2, "geoms", [L2]) if g.geom_type == "LineString"]
        if not geoms: continue
        g = max(geoms, key=lambda g: g.length)      # one piece only: no stubs
        if g.length > 15: out.append(dict(id="", cls="r", name="Regional road", p=list(g.coords), k=3.2))
    return out


def prune_dangling(roads, urban):
    """Drop country roads that end in the middle of nowhere (both ends must meet another road or a town)."""
    from shapely import STRtree
    for _ in range(4):
        lines = [LineString(r["p"]) for r in roads]
        tree = STRtree(lines)
        keep = []
        for i, r in enumerate(roads):
            if r["cls"] != "r" or r["name"] != "Regional road": keep.append(r); continue
            ok = True
            for e in (r["p"][0], r["p"][-1]):
                pe = Point(e)
                if urban.buffer(1).contains(pe): continue
                near = [k for k in tree.query(pe.buffer(1.2)) if k != i and lines[k].distance(pe) < 1.2]
                if not near: ok = False; break
            if ok: keep.append(r)
        if len(keep) == len(roads): break
        roads = keep
    return roads


def town_name(M, x, y, mind=0):
    best = min(M["towns"].items(), key=lambda kv: math.hypot(kv[1][0] - x, kv[1][1] - y))
    n, (tx, ty) = best
    d = math.hypot(tx - x, ty - y) / U
    if d < 2.5: return n, d
    a = (math.degrees(math.atan2(x - tx, -(y - ty))) + 360) % 360
    comp = ["Nord", "Nordoost", "Oost", "Südoost", "Süd", "Südvest", "Vest", "Nordvest"][int((a + 22.5) // 45) % 8]
    return f"{n}-{comp}", d


def make_exits(M, roads):
    """Exits at crossings with Riksveg and some regional roads, numbered outward from Mayerbvin.
    Motorway-motorway junctions are 'Krüs' interchanges without numbers."""
    A = [r for r in roads if r["cls"] == "A"]
    others = [r for r in roads if r is not None]
    out = []; done_sys = []
    for r in A:
        L = LineString(r["p"])
        if not r["ring"] and Point(L.coords[-1]).distance(Point(C)) < Point(L.coords[0]).distance(Point(C)):
            L = LineString(L.coords[::-1])
        marks = []
        for o in others:
            if o is r: continue
            Lo = LineString(o["p"])
            X = L.intersection(Lo)
            pts = [X] if X.geom_type == "Point" else list(getattr(X, "geoms", []))
            pts = [q for q in pts if q.geom_type == "Point"]
            # end-on joins (a road that starts or ends on this motorway)
            for e in (Lo.coords[0], Lo.coords[-1]):
                if L.distance(Point(e)) < 3 and not any(q.distance(Point(e)) < 4 for q in pts):
                    pts.append(L.interpolate(L.project(Point(e))))
            for q in pts:
                marks.append((L.project(q), o))
        marks.sort(key=lambda m: m[0])
        num = 0; last = -1e9; names = set()
        for s, o in marks:
            q = L.interpolate(s); x, y = q.x, q.y
            if o["cls"] == "A":
                if any(math.hypot(x - a, y - b) < 5 for a, b in done_sys): continue
                done_sys.append((x, y))
                n, _ = town_name(M, x, y)
                out.append(dict(n=f"Krüs {n}", hwy=f'{r["id"]} / {o["id"]}', to=f'{r["id"]} / {o["id"]} interchange',
                                p=[x, y], sys=True))
                continue
            if s - last < (14 if o["cls"] == "R" else 30): continue
            if o["cls"] == "r" and s - last < 30: continue
            last = s; num += 1
            n, d = town_name(M, x, y)
            if n in names: n = n + f" ({num})" if False else n
            names.add(n)
            to = (f'{o["id"]} {o["name"].split(" – ")[-1]}' if o["cls"] == "R" and o["id"] else "Regional road")
            out.append(dict(n=str(num), hwy=r["id"], to=f"{n} · {to}", p=[x, y], sys=False))
    return out


def make_shields(roads):
    """Few shields: one near each end of a road and one per ~45 km, more only when zoomed in."""
    out = []
    for r in roads:
        if not r["id"] or r["cls"] not in "AR": continue
        L = LineString(r["p"]); km = L.length / U
        code = "A" if r["cls"] == "A" else "R"
        if r.get("ring"):
            for f in (0.12, 0.62): q = L.interpolate(f, normalized=True); out.append([code, r["id"], [q.x, q.y], 1.6])
            continue
        n = max(1, int(km // 45))
        for i in range(n):
            q = L.interpolate((i + .5) / n, normalized=True)
            out.append([code, r["id"], [q.x, q.y], 0.9 if code == "A" else 1.6])
        # extra shields for close zooms
        m = max(0, int(km // 12))
        for i in range(m):
            f = (i + 1) / (m + 1)
            if any(abs(f - (k + .5) / n) < 0.08 for k in range(n)): continue
            q = L.interpolate(f, normalized=True)
            out.append([code, r["id"], [q.x, q.y], 4.5 if code == "A" else 6])
    return out


if __name__ == "__main__":
    build()
