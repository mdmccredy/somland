"""Preview of net.json over the country (and optional zoom box)."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from shapely.plotting import plot_polygon
M = load_M(); S = state_shape(M)
N = json.loads((ROOT / "src/roads/net.json").read_text())
box_ = [float(v) for v in sys.argv[2:6]] if len(sys.argv) > 5 else [14650, 16350, 19950, 22250]
fig, ax = plt.subplots(figsize=(11, 14)); ax.set_facecolor("#a9d3f5")
plot_polygon(S, ax=ax, add_points=False, fc="#f4f2ec", ec="#999", lw=.3)
sty = {"r": ("#bbb", .5), "R": ("#e0a800", 1.3), "A": ("#c0392b", 2.2)}
land = S.buffer(.3)
for c in "rRA":
    for r in N["roads"]:
        if r["cls"] != c: continue
        xs, ys = zip(*r["p"]); ax.plot(xs, ys, c=sty[c][0], lw=sty[c][1])
        if c != "r":
            w = LineString(r["p"]).difference(land)
            for g in getattr(w, "geoms", [w]):
                if g.length > 1: ax.plot(*g.xy, c="m", lw=3)
for s in N["shields"]:
    if s[3] < 2: ax.text(*s[2], s[1], fontsize=6, color="w", ha="center", va="center", clip_on=True, bbox=dict(fc="#0b7a3b" if s[0]=="A" else "#0045ac", pad=.6, lw=0))
for f in N["ferries"]: ax.plot(*zip(*f["p"]), "b--", lw=1)
for n, (x, y) in M["towns"].items(): ax.plot(x, y, "ko", ms=3); ax.text(x + 5, y - 4, n, fontsize=7, clip_on=True)
ax.set_xlim(box_[0], box_[1]); ax.set_ylim(box_[3], box_[2]); ax.set_aspect("equal")
plt.savefig(sys.argv[1], dpi=80, bbox_inches="tight")
