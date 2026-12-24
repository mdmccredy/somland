// Country labels (config.js) and water labels (data.js). Screen-constant size;
// lower ranks appear as you zoom in. Water names obey the Water names layer and
// the Place names switch.
(function () {
  "use strict";
  const C = window.CFG, D = window.M, MAP = window.MAP, g = MAP.layers.labels;
  const items = [];
  const mk = (x, y, text, cls, rank, kind) => {
    const t = MAP.el("text", { x, y, class: `lab ${cls} r${rank}` }, g);
    t.textContent = text;
    items.push({ t, rank, kind });
  };
  C.countryLabels.forEach(o => { const [x, y] = MAP.toMap(o.lat, o.lon); mk(x, y, o.n, "country", o.rank, "country"); });
  // water: seas show from far out, rivers only once you are close
  D.water.forEach(w => mk(w.x, w.y, w.n, "water" + (w.kind === "river" ? " river" : ""), w.kind === "river" ? 3 : (w.n === "North Sea" ? 0 : 2), "water"));
  const size = { country: [17, 12, 11, 11], water: [14, 12, 11.5, 11] };
  const showAt = [0, 0, 0.9, 4];     // px per km at which each rank appears
  const state = { water: true, names: true };
  function draw({ s }) {
    const pxPerKm = s * C.projection.unitsPerKm;
    items.forEach(i => {
      const px = size[i.kind][i.rank] || 11;
      i.t.setAttribute("font-size", px / s);
      i.t.setAttribute("stroke-width", 3 / s);
      const on = pxPerKm >= showAt[i.rank] && (i.kind !== "water" || (state.water && state.names));
      i.t.style.display = on ? "" : "none";
    });
  }
  MAP.onView(draw);
  window.LABELS = { set(k, v) { state[k] = v; draw(MAP.view()); } };
})();
