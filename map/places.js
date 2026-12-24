// Places: city dots and labels (zoom-based, with collision handling), place cards,
// search across places and water, deep links (#place=Name) and the layers panel.
(function () {
  "use strict";
  const C = window.CFG, D = window.M, MAP = window.MAP, g = MAP.layers.places;
  const U = C.projection.unitsPerKm, T = C.ui.en;
  const $ = id => document.getElementById(id);
  const esc = v => String(v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = n => n.toLocaleString("en-US");

  // ---- ranks: 0 capital, 1 big city (400k+), 2 city, 3 town ----
  const rankOf = p => p.type === "capital" ? 0 : p.type === "town" ? 3 : (p.pop || 0) >= 400000 ? 1 : 2;
  const P = D.places.map(p => ({ ...p, rank: rankOf(p) }));
  const order = [...P].sort((a, b) => a.rank - b.rank || (b.pop || 0) - (a.pop || 0));
  const showAt = [0.2, 0.7, 1.4, 2.6];      // px per km at which each rank appears
  const dotGone = 26;                        // px per km where dots give way to bigger names
  const fontPx = [15, 13.5, 12.5, 11.5];
  const dotPx = [4.2, 3.6, 3.2, 2.6];

  P.forEach(p => {
    p.g = MAP.el("g", { class: `place r${p.rank}`, "data-n": p.n }, g);
    p.dot = MAP.el("circle", { cx: p.x, cy: p.y, class: "pdot" + (p.rank === 0 ? " cap" : "") }, p.g);
    if (p.rank === 0) p.ring = MAP.el("circle", { cx: p.x, cy: p.y, class: "pring" }, p.g);
    p.t = MAP.el("text", { class: "lab city" }, p.g);
    p.t.textContent = p.n;
  });

  const layer = { cities: true, names: true };
  let selected = null;

  function draw({ s }) {
    const k = s * U, placed = [];
    const grow = k > dotGone ? 1 + Math.min(1.1, Math.log2(k / dotGone)) * 0.32 : 1;
    order.forEach(p => {
      const vis = layer.cities && (k >= showAt[p.rank] || p === selected);
      if (!vis) { p.g.style.display = "none"; return; }
      const dots = k < dotGone;
      const fpx = fontPx[p.rank] * (dots ? 1 : grow), r = dotPx[p.rank];
      // screen-space box for collision: dots put the name to the right
      const [sx, sy] = MAP.toScreen(p.x, p.y);
      const w = p.n.length * fpx * 0.56 + 6, h = fpx * 1.25;
      const bx = dots ? sx + r + 4 : sx - w / 2, by = sy - h / 2;
      const box = [bx, by, bx + w, by + h];
      const hit = placed.some(q => !(box[2] < q[0] || box[0] > q[2] || box[3] < q[1] || box[1] > q[3]));
      p.g.style.display = "";
      p.dot.style.display = dots ? "" : "none";
      p.dot.setAttribute("r", r / s);
      p.dot.setAttribute("stroke-width", 1.4 / s);
      if (p.ring) { p.ring.style.display = dots ? "" : "none"; p.ring.setAttribute("r", (r + 2.6) / s); p.ring.setAttribute("stroke-width", 1.2 / s); }
      const showName = layer.names && (!hit || p === selected);
      p.t.style.display = showName ? "" : "none";
      if (!dots && !showName) { p.g.style.display = "none"; return; }
      if (showName) placed.push(box);
      p.t.setAttribute("font-size", fpx / s);
      p.t.setAttribute("stroke-width", 3.2 / s);
      p.t.setAttribute("x", dots ? p.x + (r + 4) / s : p.x);
      p.t.setAttribute("y", p.y);
      p.t.setAttribute("text-anchor", dots ? "start" : "middle");
      p.g.classList.toggle("sel", p === selected);
    });
  }
  MAP.onView(draw);

  // ---- place card ----
  const card = $("pcard");
  function provName(p) { return D.provinces[String(p.prov)] || "Not set yet"; }
  function openCard(p, fly) {
    selected = p;
    const kind = p.type === "capital" ? "Capital of " + C.country : p.type === "town" ? "Town" : "City";
    const share = p.pop ? ` (${(100 * p.pop / D.country.pop).toFixed(1)}% of ${esc(C.country)})` : "";
    card.innerHTML = `<button type="button" class="x" id="pclose" aria-label="Close">×</button>
      <h2>${esc(p.n)}</h2><p class="kind">${esc(kind)}</p>
      <dl>
        <dt>Population</dt><dd>${p.pop ? fmt(p.pop) + share : "Not set yet"}</dd>
        <dt>Province</dt><dd>${esc(provName(p))}</dd>
        <dt>Coordinates</dt><dd>${Math.abs(p.lat).toFixed(3)}°N, ${Math.abs(p.lon).toFixed(3)}°E</dd>
      </dl>`;
    card.hidden = false;
    $("pclose").onclick = closeCard;
    setHash("place=" + encodeURIComponent(p.n));
    if (fly) MAP.flyTo(p.x, p.y, p.rank === 0 ? 40 : 30);
    draw(MAP.view());
  }
  function closeCard() { selected = null; card.hidden = true; setHash(""); draw(MAP.view()); }
  function setHash(h) { try { history.replaceState(null, "", h ? "#" + h : location.pathname + location.search); } catch (e) {} }
  addEventListener("keydown", e => { if (e.key === "Escape" && !card.hidden) closeCard(); });

  MAP.onTap((sx, sy) => {
    if (!layer.cities) return;
    let best = null, bd = 22;
    P.forEach(p => {
      if (p.g.style.display === "none") return;
      const [x, y] = MAP.toScreen(p.x, p.y), d = Math.hypot(x - sx, y - sy);
      if (d < bd) { bd = d; best = p; }
    });
    if (best) openCard(best, false); else if (!card.hidden) closeCard();
  });

  // ---- search: places and water, fuzzy ----
  const norm = v => v.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9 ]/g, "").trim();
  function dist(a, b) { // Damerau-Levenshtein (optimal string alignment)
    const m = a.length, n = b.length, d = Array.from({ length: m + 1 }, (_, i) => [i, ...Array(n).fill(0)]);
    for (let j = 1; j <= n; j++) d[0][j] = j;
    for (let i = 1; i <= m; i++) for (let j = 1; j <= n; j++) {
      const c = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + c);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
    return d[m][n];
  }
  const entries = [
    ...P.map(p => ({ n: p.n, names: [p.n, ...(p.alt || [])], sub: p.type === "capital" ? "Capital" : p.type === "town" ? "Town" : "City", x: p.x, y: p.y, place: p })),
    ...D.water.map(w => ({ n: w.n, names: [w.n], sub: w.kind === "river" ? "River" : "Sea", x: w.x, y: w.y, km: w.kind === "river" ? 40 : 180 }))
  ].map(e => ({ ...e, keys: e.names.map(norm) }));
  function score(e, q) {
    let best = 99;
    e.keys.forEach(k => {
      if (k === q) best = Math.min(best, 0);
      else if (k.startsWith(q)) best = Math.min(best, 1);
      else if (k.split(" ").some(w => w.startsWith(q))) best = Math.min(best, 1.5);
      else if (k.includes(q)) best = Math.min(best, 2);
      else {
        const d = dist(q, k.slice(0, Math.max(q.length, Math.min(k.length, q.length + 1))));
        const tol = q.length <= 3 ? 0 : q.length <= 6 ? 1 : 2;
        if (d <= tol) best = Math.min(best, 3 + d);
      }
    });
    return best;
  }
  const box = $("q"), list = $("results");
  let hits = [], cur = -1;
  function search() {
    const q = norm(box.value);
    if (!q) { list.hidden = true; box.setAttribute("aria-expanded", "false"); hits = []; return; }
    const v = MAP.view();
    hits = entries.map(e => ({ e, sc: score(e, q) })).filter(h => h.sc < 99)
      .sort((a, b) => a.sc - b.sc || a.e.n.length - b.e.n.length || Math.hypot(a.e.x - v.cx, a.e.y - v.cy) - Math.hypot(b.e.x - v.cx, b.e.y - v.cy))
      .slice(0, 8);
    cur = hits.length ? 0 : -1;
    list.innerHTML = hits.length
      ? hits.map((h, i) => `<li role="option" id="r${i}" aria-selected="${i === cur}" data-i="${i}"><b>${esc(h.e.n)}</b><span>${esc(h.e.sub)}</span></li>`).join("")
      : `<li class="none">No places found</li>`;
    list.hidden = false; box.setAttribute("aria-expanded", "true");
    box.setAttribute("aria-activedescendant", cur >= 0 ? "r" + cur : "");
  }
  function choose(i) {
    const h = hits[i]; if (!h) return;
    list.hidden = true; box.value = h.e.n; box.blur();
    if (h.e.place) openCard(h.e.place, true);
    else MAP.flyTo(h.e.x, h.e.y, h.e.km);
  }
  box.addEventListener("input", search);
  box.addEventListener("focus", () => box.value && search());
  box.addEventListener("keydown", e => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault(); if (!hits.length) return;
      cur = (cur + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length;
      [...list.children].forEach((li, i) => li.setAttribute("aria-selected", i === cur));
      box.setAttribute("aria-activedescendant", "r" + cur);
    } else if (e.key === "Enter") { e.preventDefault(); choose(Math.max(cur, 0)); }
    else if (e.key === "Escape") { list.hidden = true; box.blur(); }
  });
  list.addEventListener("pointerdown", e => { const li = e.target.closest("li[data-i]"); if (li) { e.preventDefault(); choose(+li.dataset.i); } });
  box.addEventListener("blur", () => setTimeout(() => list.hidden = true, 120));
  // the search and panels must not start map drags
  ["title", "pcard", "layers"].forEach(id => $(id).addEventListener("pointerdown", e => e.stopPropagation()));

  // ---- layers panel (only layers with data) ----
  const panel = $("layers");
  const LAYERS = [
    { id: "cities", label: "Cities and towns" },
    { id: "water", label: "Water names" }
  ];
  const lstate = { cities: true, water: true };
  panel.innerHTML = `<h2>Layers</h2>` + LAYERS.map(l =>
    `<label class="chk"><input type="checkbox" id="ly-${l.id}" checked> ${esc(l.label)}</label>`).join("") +
    `<div class="row"><button type="button" id="ly-all">Select all</button><button type="button" id="ly-none">Deselect all</button></div>
     <label class="sw"><input type="checkbox" id="ly-names" role="switch" checked> Place names</label>`;
  function apply() {
    layer.cities = lstate.cities; layer.names = $("ly-names").checked;
    window.LABELS && LABELS.set("water", lstate.water);
    window.LABELS && LABELS.set("names", layer.names);
    draw(MAP.view());
  }
  LAYERS.forEach(l => $("ly-" + l.id).addEventListener("change", e => { lstate[l.id] = e.target.checked; apply(); }));
  const setAll = v => { LAYERS.forEach(l => { lstate[l.id] = v; $("ly-" + l.id).checked = v; }); apply(); };
  $("ly-all").onclick = () => setAll(true);
  $("ly-none").onclick = () => setAll(false);
  $("ly-names").addEventListener("change", apply);
  $("lbtn").onclick = () => { panel.hidden = !panel.hidden; $("lbtn").setAttribute("aria-expanded", !panel.hidden); };

  // ---- deep links: #place=Name ----
  function fromHash() {
    const m = location.hash.match(/place=([^&]+)/);
    if (!m) return;
    const want = norm(decodeURIComponent(m[1]));
    const p = P.find(q => norm(q.n) === want || (q.alt || []).some(a => norm(a) === want));
    if (p) openCard(p, true);
  }
  addEventListener("hashchange", fromHash);
  fromHash();
})();
