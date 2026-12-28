"""Shared helpers for Somland map generators (template edition).

Reads the live template data (src/live/data.js, copied from the Somland Map
artifact) and gives the country shape in map units, the projection and towns.
"""
import json, math, re, subprocess
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
LIVE = ROOT / "src" / "live"

def load_M():
    js = (LIVE / "data.js").read_text()
    out = subprocess.check_output(["node", "-e",
        "const s=require('fs').readFileSync(process.argv[1],'utf8');const M=new Function(s+';return M')();process.stdout.write(JSON.stringify(M))",
        str(LIVE / "data.js")], text=True)
    return json.loads(out)

def mercY(lat):
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))

class Proj:
    def __init__(self, p):
        self.a, self.K, self.c = p["a"], p["K"], p["c"]
        self.upk = 7.5  # map units per km at the projection's middle latitude
    def xy(self, lon, lat):
        return (self.a + self.K * lon, self.c - self.K * mercY(lat))
    def ll(self, x, y):
        lon = (x - self.a) / self.K
        lat = math.degrees(2 * math.atan(math.exp(math.radians((self.c - y) / self.K))) - math.pi / 2)
        return lon, lat
    def upk_at(self, y):
        """Map units per km at this map y (Mercator scale grows with latitude)."""
        lon, lat = self.ll(0, y)
        return self.K / (111.32 * math.cos(math.radians(lat)))

def path_polys(d):
    rings = []
    for sub in re.split(r"(?=M)", d.strip()):
        nums = re.findall(r"-?\d+\.?\d*", sub)
        if len(nums) >= 6:
            pts = list(zip(map(float, nums[0::2]), map(float, nums[1::2])))
            rings.append(pts)
    return rings

def state_shape(M):
    from functools import reduce
    polys = [Polygon(r).buffer(0) for r in path_polys(M["state"]) if len(r) >= 3]
    return reduce(lambda a, b: a.symmetric_difference(b), polys)

def lines_from_path(d):
    return [LineString(r) for r in path_polys(d) if len(r) >= 2]
