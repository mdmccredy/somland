"""Build Somland's draft road network into template data (roads, exits, shields).

Re-runnable. Inputs: src/live/data.js (template data), tools/map/roads_def.py,
src/mbv/mbv.json (airport map geometry). Output: src/roads/roads.json, plus a
preview image src/roads/preview.png. merge_data.py writes it into map/data.js.
"""
import json, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union, substring

sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import *
import roads_def as RD

OUT = ROOT / "src" / "roads"; OUT.mkdir(parents=True, exist_ok=True)


def catmull(pts, closed=False, per=6.0):
    """Centripetal Catmull-Rom through the points; ~per map units between samples."""
    P_ = np.array(pts, float)
    if closed:
        P_ = np.vstack([P_[-1], P_, P_[0], P_[1]])
    else:
        P_ = np.vstack([2 * P_[0] - P_[1], P_, 2 * P_[-1] - P_[-2]])
    out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        def tj(ti, a, b): return ti + max(np.hypot(*(b - a)), 1e-6) ** 0.5
        t0 = 0; t1 = tj(t0, p0, p1); t2 = tj(t1, p1, p2); t3 = tj(t2, p2, p3)
        n = max(2, int(np.hypot(*(p2 - p1)) / per))
        for t in np.linspace(t1, t2, n, endpoint=False):
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    out.append(P_[-2] if not closed else out[0])
    return [tuple(map(float, p)) for p in out]


def airport_geom():
    D = json.loads((ROOT / "src/mbv/mbv.json").read_text())
    ox, oy = RD.AIRPORT_ORIGIN; k = 1 / RD.M_PER_UNIT
    T = lambda x, y: (ox + x * k, oy + y * k)
    mw = [r for r in D["rd"] if r["n"] == "Motorway"][0]["d"]
    nums = [float(v) for v in __import__("re").findall(r"-?\d+\.?\d*", mw)]
    pts = [T(nums[i], nums[i + 1]) for i in range(0, len(nums), 2)]
    return D, T, pts


def build():
    M = load_M(); P = Proj(M["meta"]["proj"]); S = state_shape(M)
    D, T, amw = airport_geom()
    global AIRPORT_EXIT
    AIRPORT_EXIT = T(5502, 3171)        # where Airport Road meets the motorway on the airport map
    if amw[0][1] > amw[-1][1]: amw = amw[::-1]     # north end first
    # A4: from the A10 ring west, along the airport's motorway, then south-west
    a4_tail = catmull([amw[-1], (15598, 20700), (15586, 20820), (15570, 20940), (15540, 21040), (15500, 21105),
                       (15470, 21160), (15400, 21260), (15320, 21340), (15240, 21415), (15175, 21490),
                       (15140, 21570), (15120, 21700), (15100, 21830), (15070, 21930), (15045, 21995)])
    roads = []
    for r in RD.ROUTES:
        if r["pts"] == "airport":
            p = amw + a4_tail[1:]
        else:
            p = catmull(r["pts"], closed=r.get("ring", False))
        line = LineString(p)
        wet = line.difference(S.buffer(0.3))
        roads.append(dict(id=r["id"], cls=r["cls"], name=r["name"], p=p, ring=r.get("ring"),
                          km=round(line.length / 7.5, 1), wet_km=round(wet.length / 7.5, 2),
                          wet=[list(g.coords) for g in getattr(wet, "geoms", [wet]) if g.length > 0.5]))
    snap_ends(roads)
    exits = make_exits(M, roads)
    shields = make_shields(roads)
    json.dump(dict(roads=roads, exits=exits, shields=shields), open(OUT / "roads.json", "w"), ensure_ascii=False)
    for r in roads:
        print(f'{r["id"]:5} {r["cls"]:3} {r["km"]:6.1f} km  over water {r["wet_km"]:5.2f} km  {r["name"]}')
    print(len(exits), "exits,", sum(1 for e in exits if e["sys"]), "interchanges,", len(shields), "shields")
    preview(M, S, roads, D, T)
    return M, S, roads, exits


RANK = {"A": 0, "Rx": 1, "Rn": 2}
AIRPORT_EXIT = None


def snap_ends(roads):
    """Join each route's ends onto the road it meets (within 20 units)."""
    for r in roads:
        for end in (0, -1):
            p = Point(r["p"][end]); best = None
            for o in roads:
                if o is r: continue
                L = LineString(o["p"]); d = L.distance(p)
                if d < 20 and (best is None or d < best[0]):
                    best = (d, L.interpolate(L.project(p)))
            if best and best[0] > 0.05:
                q = (best[1].x, best[1].y)
                if end == 0: r["p"].insert(0, q)
                else: r["p"].append(q)


DIRS = [("Nord", 0), ("Nordoost", 45), ("Oost", 90), ("Südoost", 135), ("Süd", 180), ("Südvest", 225), ("Vest", 270), ("Nordvest", 315)]


def town_name(M, x, y, near_km=6.0):
    best = min(M["towns"].items(), key=lambda kv: math.hypot(kv[1][0] - x, kv[1][1] - y))
    n, (tx, ty) = best; d = math.hypot(tx - x, ty - y) / 7.6
    if d <= near_km: return n, d
    brg = (math.degrees(math.atan2(x - tx, -(y - ty))) + 360) % 360
    suf = min(DIRS, key=lambda s: min(abs(brg - s[1]), 360 - abs(brg - s[1])))[0]
    return f"{n}-{suf}", d


def make_exits(M, roads):
    out = []
    lines = {r["id"]: LineString(r["p"]) for r in roads}
    for r in roads:
        if r["cls"] != "A" and r["cls"] != "Rx": continue
        L = lines[r["id"]]; marks = []          # (s along route, kind, other)
        for o in roads:
            if o is r: continue
            X = L.intersection(lines[o["id"]])
            for g in getattr(X, "geoms", [X]):
                if g.is_empty or g.geom_type != "Point": continue
                marks.append((L.project(g), "x", o))
            # routes that end on this one
            for end in (o["p"][0], o["p"][-1]):
                pe = Point(end)
                if L.distance(pe) < 0.2: marks.append((L.project(pe), "x", o))
        for n, (tx, ty) in M["towns"].items():
            pt = Point(tx, ty)
            if L.distance(pt) < 30: marks.append((L.project(pt), "t", n))
        if r["id"] == "A4":
            marks.append((L.project(Point(*AIRPORT_EXIT)), "air", None))
        marks.sort(key=lambda m: m[0])
        # merge marks closer than 6 units, prefer road junctions
        merged = []
        for m in marks:
            if merged and m[0] - merged[-1][0] < 15:
                prev = merged[-1]
                if prev[1] == "t" and m[1] == "x": merged[-1] = (m[0], "x", m[2], prev[2])
                elif prev[1] == "x" and m[1] == "t" and len(prev) == 3: merged[-1] = prev + (m[2],)
                elif prev[1] == "x" and m[1] == "x" and m[2]["cls"] == "A" and prev[2]["cls"] != "A": merged[-1] = m
                continue
            merged.append(m)
        # fill long gaps with local exits (every ~11 km on motorways, ~14 on expressways)
        gap = 85 if r["cls"] == "A" else 110
        filled = []; last = 0
        for m in merged + [(L.length, "end", None)]:
            while m[0] - last > gap * 1.6:
                last += gap; filled.append((last, "l", None))
            if m[1] != "end": filled.append(m); last = m[0]
        num = 0; used = set(); names = set()
        for f in filled:
            s_, kind, other = f[0], f[1], f[2]; town = f[3] if len(f) > 3 else None
            if kind == "l" and (s_ < 4 or s_ > L.length - 2): continue
            p = L.interpolate(s_); x, y = round(p.x, 1), round(p.y, 1)
            if kind == "air":
                num += 1
                out.append(dict(n=f"{num} Airport", hwy=r["id"], to="Mayerbvin Omejvaol International Airport (MBV), Airport City", p=[x, y], sys=False, num=num))
                continue
            if kind == "x" and other["cls"] == "A":
                a, b = sorted([r["id"], other["id"]], key=lambda t: (len(t), t))
                key = (a, b)
                if key in used: continue
                used.add(key)
                n, _ = town_name(M, x, y, 9)
                out.append(dict(n="Krüs " + n, hwy=r["id"], to=f"{a} / {b} interchange", p=[x, y], sys=True))
                continue
            num += 1
            n, d = town_name(M, x, y)
            if r.get("ring"):
                n, d = town_name(M, x, y, 0)
            if kind == "l" and not r.get("ring"):
                out.append(dict(n=f"{num}", hwy=r["id"], to=f"Local roads, near {n.split('-')[0]}", p=[x, y], sys=False, num=num))
                continue
            if town: n, d = town, 0
            if n in names: n = None
            if n: names.add(n)
            if kind == "x":
                dest = other["name"].split(" – ")[-1] if " – " in other["name"] else other["name"]
                to = f'{other["id"]} {dest}' + (f", {town} centre" if town else "")
            else:
                to = f"{n} centre" if n and d < 3 else (n or "Local roads")
            out.append(dict(n=f"{num} {n}" if n else f"{num}", hwy=r["id"], to=to, p=[x, y], sys=False, num=num))
    return out


def make_shields(roads):
    out = []
    for r in roads:
        L = LineString(r["p"]); step = 160 if r["cls"] == "A" else 200
        c = "A" if r["cls"] == "A" else "R"
        k = 0.0
        while k <= L.length:
            p = L.interpolate(min(k + step * 0.35, L.length))
            out.append([c, r["id"], [round(p.x, 1), round(p.y, 1)]])
            k += step
    return out


def preview(M, S, roads, D, T, crop=None, scale=1.0, name="preview.png"):
    import cv2
    x0, y0, x1, y1 = crop or S.bounds
    s = scale; W, H = int((x1 - x0) * s) + 40, int((y1 - y0) * s) + 40
    im = np.full((H, W, 3), (240, 220, 190), np.uint8)
    q = lambda c: np.array([[(x - x0) * s + 20, (y - y0) * s + 20] for x, y in c], np.int32)
    for p in getattr(S, "geoms", [S]):
        cv2.fillPoly(im, [q(p.exterior.coords)], (235, 242, 240))
        for h in p.interiors: cv2.fillPoly(im, [q(h.coords)], (240, 220, 190))
    col = {"A": ((40, 140, 240), 3), "Rx": ((60, 200, 250), 2), "Rn": ((150, 150, 150), 1)}
    for r in sorted(roads, key=lambda r: {"Rn": 0, "Rx": 1, "A": 2}[r["cls"]]):
        c, w = col[r["cls"]]
        cv2.polylines(im, [q(r["p"])], False, c, max(1, int(w * s)), cv2.LINE_AA)
        for g in r["wet"]: cv2.polylines(im, [q(g)], False, (0, 0, 220), max(1, int((w + 1) * s)), cv2.LINE_AA)
        m = r["p"][len(r["p"]) // 2]
        cv2.putText(im, r["id"], tuple(q([m])[0] + [4, -4]), 0, .45 * max(1, s / 1.5), (20, 20, 120), 1, cv2.LINE_AA)
    for n, (x, y) in M["towns"].items():
        c = tuple(q([(x, y)])[0]); cv2.circle(im, c, 4, (0, 0, 0), -1)
        cv2.putText(im, n.encode("ascii", "ignore").decode(), (c[0] + 6, c[1] + 4), 0, .45, (0, 0, 0), 1)
    # airport pavement outline
    import re
    for sub in re.split(r"(?=M)", D["pave"])[1:]:
        nums = [float(v) for v in re.findall(r"-?\d+\.?\d*", sub)]
        pts = [T(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
        if len(pts) > 2: cv2.polylines(im, [q(pts)], True, (90, 90, 90), 1)
    cv2.imwrite(str(OUT / name), im)


if __name__ == "__main__":
    build()
