"""Merge the road network (net.json), town streets (cities.json) and the airport
(city.json) into a copy of the live Aurora-template map data.
Everything added here is a suggestion (not canon) until Max locks it.
Output: src/build/ (data.js, app.js and the unchanged template files)
"""
import json, re, shutil, sys
from pathlib import Path
import numpy as np
from shapely.geometry import LineString
sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import ROOT, load_M

LIVE, OUT, RO = ROOT / "src/live", ROOT / "src/build", ROOT / "src/roads"
OUT.mkdir(exist_ok=True)
SHIELDS = {"A": dict(name="Autobaon", fill="#0b7a3b", stroke="#fff", text="#fff", k=.9),
           "R": dict(name="Riksveg", fill="#0045ac", stroke="#fff", text="#fff", k=1.6)}
CLS = {"A": "i", "R": "u", "r": "s"}
r1 = lambda p: [round(p[0], 1), round(p[1], 1)]


def rel_path(lines, nd=1):
    """Compact SVG path: absolute move, then relative line steps."""
    out = []
    f = 10 ** nd
    for L in lines:
        P = np.round(np.asarray(L, float) * f).astype(np.int64)
        if len(P) < 2: continue
        d = np.diff(P, axis=0)
        s = f"M{P[0,0]/f:g},{P[0,1]/f:g}l" + " ".join(f"{a/f:g},{b/f:g}" for a, b in d if a or b)
        out.append(s)
    return "".join(out)


def ring_path(rings_list):
    return "".join("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in r) + "Z" for rings in rings_list for r in rings)


def patch_app(a):
    # 1. custom shield styles from M.meta.shields, per-shield zoom (4th element)
    a = a.replace("const shield=(c,t)=>{",
        "const shield=(c,t)=>{const SS=((M.meta||{}).shields||{})[c];if(SS){const w=t.length*5.6+9;"
        "return `<rect x=\"${-w/2}\" y=\"-8.5\" width=\"${w}\" height=\"17\" rx=\"2.5\" fill=\"${SS.fill}\" stroke=\"${SS.stroke||'#fff'}\" stroke-width=\"1.3\"/>"
        "<text y=\"4.2\" text-anchor=\"middle\" font-size=\"11\" font-weight=\"700\" fill=\"${SS.text||'#fff'}\">${t}</text>`}", 1)
    old = "M.shields.forEach(([c,t,[x,y]])=>add(x,y,c==='n'?2.2:c==='a'?.9:c==='i'?1:c==='u'?1.3:2,`<g class=\"hit\" data-tip=\"<b>${c==='n'?'National road':c==='a'?'Autoroda'"
    new = "M.shields.forEach(([c,t,[x,y],sk])=>{const SS=((M.meta||{}).shields||{})[c];add(x,y,sk||(SS?SS.k:c==='n'?2.2:c==='a'?.9:c==='i'?1:c==='u'?1.3:2),`<g class=\"hit\" data-tip=\"<b>${SS?SS.name+' '+t+'</b>'+esc((M.roads.find(r=>r.n===t)||{}).d||'')+'<i hidden>':''}${c==='n'?'National road':c==='a'?'Autoroda'"
    assert old in a; a = a.replace(old, new, 1)
    i = a.index(new); end = "${shield(c,t)}</g>`,'roads'));"; j = a.index(end, i)
    a = a[:j] + "${SS?'</i>':''}${shield(c,t)}</g>`,'roads')});" + a[j + len(end):]
    # 1b. per-road zoom for minor roads (r.k), default 1.35 as before
    o1 = "M.roads.filter(r=>r.c===c).forEach(r=>g+=`<g ${c==='s'?'data-k=\"1.35\"':''}>"
    assert o1 in a, "road k"
    a = a.replace(o1, "M.roads.filter(r=>r.c===c).forEach(r=>g+=`<g ${c==='s'?`data-k=\"${r.k||1.35}\"`:''}>")
    # 1c. dark mode for streets and minor roads (the shared style only had light colours)
    dark = ("#map .rw-s,#map .rw-cl,#map .rs{stroke:#5d5c63!important;stroke-opacity:1!important}"
            "#map .rw-sc,#map .rsc,#map .rw-ac{stroke:#26262a!important}#map .rw-a{stroke:#74727a!important}"
            "#map .rw-tx{stroke:#4a4a50!important}")
    css = (":root[data-theme=dark] " + dark.replace(",#map", ",:root[data-theme=dark] #map").replace("}#map", "}:root[data-theme=dark] #map") +
           "@media (prefers-color-scheme: dark){" + dark.replace("#map", ":root:not([data-theme=light]) #map") + "}")
    a = "document.head.insertAdjacentHTML('beforeend',`<style id=\"dark-roads\">" + css + "</style>`);\n" + a
    # 2. exits: zoom and wording from meta
    o2 = "M.exits.filter(e=>!e.sys).forEach(e=>add(e.p[0],e.p[1],5,"
    assert o2 in a; a = a.replace(o2, "M.exits.filter(e=>!e.sys).forEach(e=>add(e.p[0],e.p[1],(M.meta||{}).exitK||5,")
    a = a.replace("Autoroda ${e.hwy}", "${(M.meta||{}).exitLabel||'Autoroda'} ${e.hwy}")
    # 3. built-up areas (urban tint) under parks and roads
    o3 = "// terrain + forest\n"
    assert o3 in a
    a = a.replace(o3, "// built-up areas (data: M.urban_land)\nif(M.urban_land)g+=`<path d=\"${M.urban_land}\" fill=\"#8a7a60\" fill-opacity=\".10\"/>`;\n" + o3, 1)
    # 4. ferry operator text from meta
    o4 = "Run by the Albanardia River and Bay Authority"
    assert o4 in a; a = a.replace(o4, "${esc((M.meta||{}).ferryOp||'Run by the Albanardia River and Bay Authority')}")
    return a


def main():
    M = load_M()
    N = json.loads((RO / "net.json").read_text())
    Cy = json.loads((RO / "cities.json").read_text())
    A = json.loads((RO / "city.json").read_text())
    M["roads"] = [dict(c=CLS[r["cls"]], n=r["id"], d=(f'{r["name"]} · {r["km"]:.0f} km · draft' if r["id"] else ""),
                       p=[r1(p) for p in LineString(r["p"]).simplify(.06).coords], **({"k": r["k"]} if r.get("k") else {})) for r in N["roads"]]
    M["shields"] = [[s[0], s[1], r1(s[2]), s[3]] for s in N["shields"]]
    M["exits"] = [dict(n=e["n"], hwy=e["hwy"], to=e["to"], p=r1(e["p"]), sys=e["sys"]) for e in N["exits"]]
    # streets in ~30-unit tiles
    tiles = {}
    for L in Cy["streets"]:
        m = L[len(L) // 2]; tiles.setdefault((int(m[0] // 30), int(m[1] // 30)), []).append(L)
    M["street_tiles"] = [dict(k=6, d=rel_path(v)) for v in tiles.values()]
    M["arts_land"] = [dict(p=[r1(p) for p in L], n="") for L in Cy["main"]]
    M["majors_land"] = []
    M["urban_land"] = ring_path([[u] for u in Cy["urban"]])
    M["forest_land"] = ring_path(Cy["parks"]) + ring_path([[f] for f in Cy["forest"]])
    M["bayferries"] = N["ferries"]
    mk = A["mck"]; rp = lambda pts: [[round(x, 2), round(y, 2)] for x, y in pts]
    M["mck"] = dict(grounds=rp(mk["grounds"]), apron=rp(mk["apron"]), ga=[], park=[], taxi=[rp(t) for t in mk["taxi"]],
                    runways=[dict(p=[round(v, 2) for v in r["p"]], q=[round(v, 2) for v in r["q"]], a=r["a"], b=r["b"]) for r in mk["runways"]],
                    term=rp(mk["term"]), hangars=[rp(h) for h in mk["hangars"]], thangars=[], tower=[])
    ap = A["airport"]; M["airports"] = [dict(code=ap["code"], icao=ap["icao"], n=ap["n"], p=r1(ap["p"]), side=ap["side"])]
    v = A["village"]          # Kreüstojmerin is canon; its exact spot is Claude's choice
    M["towns"][v["n"]] = r1(v["p"])
    M["stats"]["towns"][v["n"]] = dict(pop=None, county="Capital province (unnamed)", kind="Village beside Mayerbvin airport",
                                       cmp="", area=None, rank=3, side=-1)
    c = M["towns"]["Mayerbvin"]
    M["nbhd"] = [["Old Town", "Mayerbvin", c[0], c[1] + 2.5, 1, ""]]
    # EN / SM language switch (Aurora rule 12/28/2026). Only locked Kvenic words from the
    # World Bible (sign words, country names, native names); everything else stays English.
    M["meta"]["lang"] = "SM"
    M["names_li"] = {
        "Kingdom of Somland": "Küningrik Somlande", "Somland": "Somlande",
        "Germany": "Düütsland", "Netherlands": "Nedderland", "Denmark": "Danmark", "Belgium": "Belgien",
        "France": "Frankrik", "Norway": "Norvegen", "Sweden": "Sveden", "Poland": "Polen",
        "Mayerbvin Airport": "Flüghavn Mayerbvin", "Airport": "Flüghavn", "Airport City": "Flüghavnstad",
        "Motorway": "Autobaon", "Exit": "Utgang", "Departures": "Afflüg", "Arrivals": "Ankaomst",
        "Car Rental": "Leenvagens", "Taxis": "Taksis", "Trains": "Tügen", "Bus Station": "Busstaosjon",
        "Food": "Eten", "Shops": "Butiken", "Restrooms": "Toileten", "Gas station": "Tankstell",
    }
    M["meta"].update(shields=SHIELDS, exitLabel="Exit on", exitK=7, ferryOp="Car ferry, operator not decided")
    (OUT / "data.js").write_text("const M=" + json.dumps(M, ensure_ascii=False, separators=(",", ":")) + ";")
    (OUT / "app.js").write_text(patch_app((LIVE / "app.js").read_text()))
    for f in ("labels.js", "places.js", "style.css"):
        shutil.copy(LIVE / f, OUT / f)
    # Somland's flag on the SM side of the language switch (same way as the Maoria Map)
    flag = ("#langsw [data-l=li] .fl{background:url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 5 3' preserveAspectRatio='none'%3E"
            "%3Cpath fill='%231D9300' d='M0 0h5v1H0z'/%3E%3Cpath fill='%23fff' d='M0 1h5v1H0z'/%3E%3Cpath fill='%230045AC' d='M0 2h5v1H0z'/%3E%3C/svg%3E\") center/cover}"
            "#langsw [data-l=li] .fl svg{display:none}")
    html = (LIVE / "index.html").read_text()
    if "#langsw [data-l=li]" not in html:
        html = html.replace("</head>", f"<style>{flag}</style></head>", 1)
    (OUT / "index.html").write_text(html)
    print("data.js", round((OUT / "data.js").stat().st_size / 1e6, 2), "MB;", len(M["roads"]), "roads,", len(M["exits"]), "exits,",
          len(M["street_tiles"]), "tiles")


if __name__ == "__main__":
    main()
