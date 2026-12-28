"""Merge the draft road network and Mayerbvin into a copy of the live map data.

Inputs: src/live/{data.js,app.js}, src/roads/{roads.json,city.json}
Output: src/build/ (data.js, app.js, plus unchanged template files)
Everything here is a suggestion (not canon) until Max locks it.
"""
import json, re, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from somgeo import ROOT, load_M

LIVE, OUT = ROOT / "src/live", ROOT / "src/build"
OUT.mkdir(exist_ok=True)

# Shield styles live in data (meta.shields), so the engine stays shared.
SHIELDS = {
    "A": dict(name="Autobaon", fill="#0b7a3b", stroke="#fff", text="#fff", k=.9),   # motorway: green
    "R": dict(name="Riksveg", fill="#0045ac", stroke="#fff", text="#fff", k=1.6),   # main road: blue
}
CLS = {"A": "i", "Rx": "u", "Rn": "s"}


def r1(p): return [round(p[0], 1), round(p[1], 1)]


def patch_app(src):
    """Generic, backward-compatible engine patch: custom shield styles and the exit
    tooltip word come from M.meta when present. Other maps are unaffected."""
    a = src
    a = a.replace("const shield=(c,t)=>{",
        "const shield=(c,t)=>{const SS=((M.meta||{}).shields||{})[c];if(SS){const w=t.length*5.6+9;"
        "return `<rect x=\"${-w/2}\" y=\"-8.5\" width=\"${w}\" height=\"17\" rx=\"2.5\" fill=\"${SS.fill}\" stroke=\"${SS.stroke||'#fff'}\" stroke-width=\"1.3\"/>"
        "<text y=\"4.2\" text-anchor=\"middle\" font-size=\"11\" font-weight=\"700\" fill=\"${SS.text||'#fff'}\">${t}</text>`}", 1)
    old = "M.shields.forEach(([c,t,[x,y]])=>add(x,y,c==='n'?2.2:c==='a'?.9:c==='i'?1:c==='u'?1.3:2,`<g class=\"hit\" data-tip=\"<b>${c==='n'?'National road':c==='a'?'Autoroda'"
    new = "M.shields.forEach(([c,t,[x,y]])=>{const SS=((M.meta||{}).shields||{})[c];add(x,y,SS?SS.k:c==='n'?2.2:c==='a'?.9:c==='i'?1:c==='u'?1.3:2,`<g class=\"hit\" data-tip=\"<b>${SS?SS.name+' '+t+'</b>'+esc((M.roads.find(r=>r.n===t)||{}).d||'')+'<i hidden>':''}${c==='n'?'National road':c==='a'?'Autoroda'"
    assert old in a; a = a.replace(old, new, 1)
    old_end = "${shield(c,t)}</g>`,'roads'));"
    i = a.index(new) ; j = a.index(old_end, i)
    a = a[:j] + "${SS?'</i>':''}${shield(c,t)}</g>`,'roads')});" + a[j + len(old_end):]
    assert "Autoroda ${e.hwy}" in a
    a = a.replace("Autoroda ${e.hwy}", "${(M.meta||{}).exitLabel||'Autoroda'} ${e.hwy}")
    return a


def main():
    M = load_M()
    R = json.loads((ROOT / "src/roads/roads.json").read_text())
    C = json.loads((ROOT / "src/roads/city.json").read_text())
    roads = []
    for r in R["roads"]:
        roads.append(dict(c=CLS[r["cls"]], n=r["id"], d=f'{r["name"]} · {r["km"]:.0f} km · draft', p=[r1(p) for p in r["p"]]))
    M["roads"] = roads
    M["shields"] = [[s[0], s[1], r1(s[2])] for s in R["shields"]]
    M["exits"] = [dict(n=e["n"], hwy=e["hwy"], to=e["to"], p=r1(e["p"]), sys=e["sys"]) for e in R["exits"]]
    def round_d(d): return re.sub(r"(\d+\.\d)\d+", r"\1", d)
    M["street_tiles"] = [dict(k=t["k"], d=round_d(t["d"])) for t in C["street_tiles"]]
    M["majors_land"] = [dict(p=[r1(p) for p in m["p"]]) for m in C["majors_land"]]
    M["arts_land"] = [dict(p=[r1(p) for p in m["p"]], n=m.get("n", "")) for m in C["arts_land"]]
    mk = C["mck"]
    rp = lambda pts: [[round(x, 2), round(y, 2)] for x, y in pts]
    M["mck"] = dict(grounds=rp(mk["grounds"]), apron=rp(mk["apron"]), ga=[], park=[],
                    taxi=[rp(t) for t in mk["taxi"]],
                    runways=[dict(p=[round(v, 2) for v in r["p"]], q=[round(v, 2) for v in r["q"]], a=r["a"], b=r["b"]) for r in mk["runways"]],
                    term=rp(mk["term"]), hangars=[rp(h) for h in mk["hangars"]], thangars=[], tower=[])
    a = C["airport"]
    M["airports"] = [dict(code=a["code"], icao=a["icao"], n=a["n"], p=r1(a["p"]), side=a["side"])]
    v = C["village"]          # Kreüstojmerin is canon; its exact spot is Claude's choice
    M["towns"][v["n"]] = r1(v["p"])
    M["stats"]["towns"][v["n"]] = dict(pop=None, county="Capital province (unnamed)",
        kind="Village beside Mayerbvin airport", cmp="", area=None, rank=3, side=-1)
    M["meta"]["shields"] = SHIELDS
    M["meta"]["exitLabel"] = "Exit on"
    (OUT / "data.js").write_text("const M=" + json.dumps(M, ensure_ascii=False, separators=(",", ":")) + ";")
    (OUT / "app.js").write_text(patch_app((LIVE / "app.js").read_text()))
    for f in ("index.html", "labels.js", "places.js", "style.css"):
        shutil.copy(LIVE / f, OUT / f)
    print("data.js", round((OUT / "data.js").stat().st_size / 1e6, 2), "MB;", len(roads), "roads,", len(M["exits"]), "exits")


if __name__ == "__main__":
    main()
