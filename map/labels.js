// Country and water labels. Screen-constant size; lower ranks appear as you zoom in.
(function () {
  "use strict";
  const C = window.CFG, MAP = window.MAP, g = MAP.layers.labels;
  const items = [];
  const add = (o, kind) => {
    const [x, y] = MAP.toMap(o.lat, o.lon);
    const t = MAP.el("text", { x, y, class: `lab ${kind} r${o.rank}` }, g);
    t.textContent = o.n;
    items.push({ t, rank: o.rank, kind });
  };
  C.countryLabels.forEach(o => add(o, "country"));
  C.waterLabels.forEach(o => add(o, "water"));
  // px sizes by kind and rank; min scale (px per km) at which a rank shows
  const size = { country: [17, 12, 11], water: [14, 12, 11] };
  const showAt = [0, 0, 0.35];
  MAP.onView(({ s }) => {
    const pxPerKm = s * C.projection.unitsPerKm;
    items.forEach(i => {
      const px = size[i.kind][i.rank] || 11;
      i.t.setAttribute("font-size", px / s);
      i.t.setAttribute("stroke-width", 3 / s);
      i.t.style.display = pxPerKm >= showAt[i.rank] ? "" : "none";
    });
  });
})();
