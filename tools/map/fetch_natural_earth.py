"""Download Natural Earth 10m countries and clip them to the Somland region.

Re-runnable. Source: github.com/nvkelso/natural-earth-vector (public domain).
Writes src/realworld/ne10m_countries_northsea.geojson.
"""
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "src" / "realworld"
OUT.mkdir(parents=True, exist_ok=True)
URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
       "master/geojson/ne_10m_admin_0_countries.geojson")
RAW = OUT / "ne_10m_admin_0_countries.geojson"
BBOX = (-12.0, 42.0, 32.0, 72.0)   # lon0, lat0, lon1, lat1: Europe for zoom-out
KEEP = {"name", "name_en", "adm0_a3", "iso_a2"}


def main():
    if not RAW.exists():
        urllib.request.urlretrieve(URL, RAW)
    data = json.loads(RAW.read_text())
    from shapely.geometry import shape, box, mapping
    clip = box(*BBOX)
    feats = []
    for f in data["features"]:
        g = shape(f["geometry"])
        if not g.intersects(clip):
            continue
        g = g.intersection(clip)
        props = {k.lower(): v for k, v in f["properties"].items() if k.lower() in KEEP}
        feats.append({"type": "Feature", "properties": props, "geometry": mapping(g)})
    out = OUT / "ne10m_countries_europe.geojson"
    out.write_text(json.dumps({"type": "FeatureCollection", "features": feats}))
    print(f"{len(feats)} countries -> {out}")


if __name__ == "__main__":
    main()
