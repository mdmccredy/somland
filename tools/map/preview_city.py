import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import *
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import Polygon as MP
Cy = json.loads((ROOT / "src/roads/cities.json").read_text())
N = json.loads((ROOT / "src/roads/net.json").read_text())
M = load_M(); S = state_shape(M)
x, y, r = map(float, sys.argv[2:5])
fig, ax = plt.subplots(figsize=(12, 12)); ax.set_facecolor("#a8d2f2")
from shapely.plotting import plot_polygon
plot_polygon(S, ax=ax, add_points=False, fc="#f4f2ed", ec="none")
for p in Cy["urban"]: ax.add_patch(MP(p, fc="#e9e4da", ec="none"))
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch
for rings in Cy["parks"] + [[f] for f in Cy["forest"]]:
    verts=[];codes=[]
    for rg in rings: verts+=rg; codes+=[1]+[2]*(len(rg)-1)
    ax.add_patch(PathPatch(MPath(verts,codes),fc="#bddfa6",ec="none"))
ax.add_collection(LineCollection(Cy["streets"], colors="#9a9184", linewidths=.35))
ax.add_collection(LineCollection(Cy["main"], colors="#666", linewidths=1.0))
for rd in N["roads"]:
    if rd["cls"] in "AR": ax.plot(*zip(*rd["p"]), c="#e8a000" if rd["cls"] == "A" else "#f3c860", lw=2.5 if rd["cls"] == "A" else 1.6)
ax.set_xlim(x - r, x + r); ax.set_ylim(y + r, y - r); ax.set_aspect("equal")
plt.savefig(sys.argv[1], dpi=90, bbox_inches="tight")
