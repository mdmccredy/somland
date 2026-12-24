// Map engine. Shared and country-agnostic: everything specific comes from
// window.CFG (config.js) and window.M (data.js, generated).
(function () {
  "use strict";
  const C = window.CFG, D = window.M, NS = "http://www.w3.org/2000/svg";
  const P = C.projection, U = P.unitsPerKm, COS0 = Math.cos(P.lat0 * Math.PI / 180);
  const T = C.ui.en;

  // ---- projection (map units: x east, y south) ----
  const toMap = (lat, lon) => [(lon - P.lon0) * P.kmPerDeg * COS0 * U, -(lat - P.lat0) * P.kmPerDeg * U];
  const toLatLon = (x, y) => [P.lat0 - y / U / P.kmPerDeg, P.lon0 + x / U / P.kmPerDeg / COS0];

  const svg = document.getElementById("map"), stage = document.getElementById("stage");
  const el = (tag, attrs, parent) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  };
  const store = {
    get(k, d) { try { const v = localStorage.getItem(C.storageKey + ":" + k); return v == null ? d : v; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(C.storageKey + ":" + k, v); } catch (e) {} }
  };

  // ---- layers ----
  const [wx0, wy0] = toMap(C.world[3], C.world[0]), [wx1, wy1] = toMap(C.world[1], C.world[2]);
  const gSea = el("g", { id: "L-sea" }, svg);
  el("rect", { x: wx0 * 1.5, y: wy0 * 1.5, width: (wx1 - wx0) * 3, height: (wy1 - wy0) * 3, fill: "var(--sea)" }, gSea);
  const gNb = el("g", { id: "L-neighbors" }, svg);
  D.nb.forEach(n => el("path", { d: n.d, class: "nb", "data-n": n.n, fill: "var(--land)", stroke: "var(--nb-edge)" }, gNb));
  const gHome = el("g", { id: "L-home" }, svg);
  el("path", { d: D.somland, class: "home", fill: "var(--home)", stroke: "var(--border)", "fill-rule": "evenodd" }, gHome);
  const gLab = el("g", { id: "L-labels" }, svg);

  // ---- view state ----
  let W = innerWidth, H = innerHeight, cx = 0, cy = 0, s = 1;
  const sMin = () => Math.min(W / (wx1 - wx0), H / (wy1 - wy0));
  const sMax = () => W / (C.minViewKm * U);
  const clampS = v => Math.max(sMin(), Math.min(sMax(), v));
  const listeners = [];
  function commit() {
    svg.setAttribute("viewBox", `${cx - W / 2 / s} ${cy - H / 2 / s} ${W / s} ${H / s}`);
    svg.style.transform = "";
    listeners.forEach(f => f({ cx, cy, s, W, H }));
    scaleBar();
  }
  function fit(b) { // b = [x, y, w, h]
    W = innerWidth; H = innerHeight;
    s = clampS(Math.min(W / b[2], H / b[3]));
    cx = b[0] + b[2] / 2; cy = b[1] + b[3] / 2; commit();
  }
  function zoomAt(f, px, py, animate) {
    const ns = clampS(s * f); if (ns === s) return;
    const mx = cx + (px - W / 2) / s, my = cy + (py - H / 2) / s;
    const tx = mx - (px - W / 2) / ns, ty = my - (py - H / 2) / ns;
    if (animate) return glide(ns, tx, ty);
    s = ns; cx = tx; cy = ty; commit();
  }
  // eased glide for buttons, keys and double-click (instant under reduced motion)
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let anim = 0;
  function glide(ns, tx, ty, ms = 260) {
    cancelAnimationFrame(anim);
    if (still.matches) { s = ns; cx = tx; cy = ty; return commit(); }
    const s0 = s, x0 = cx, y0 = cy, t0 = performance.now();
    const step = now => {
      const k = Math.min(1, (now - t0) / ms), e = 1 - Math.pow(1 - k, 3);
      s = s0 * Math.pow(ns / s0, e); cx = x0 + (tx - x0) * e; cy = y0 + (ty - y0) * e; commit();
      if (k < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  }

  // ---- pan (CSS transform while moving, commit on release) and pinch ----
  const pts = new Map(); let g0 = null, down = null;
  const taps = [];
  function gestureState() {
    const a = [...pts.values()];
    const mx = a.reduce((t, p) => t + p.x, 0) / a.length, my = a.reduce((t, p) => t + p.y, 0) / a.length;
    const d = a.length > 1 ? Math.hypot(a[0].x - a[1].x, a[0].y - a[1].y) : 0;
    return { mx, my, d };
  }
  function startGesture() { const st = gestureState(); g0 = { ...st, cx, cy, s }; }
  function liveGesture() {
    const st = gestureState();
    let f = (g0.d && st.d) ? st.d / g0.d : 1;
    f = clampS(g0.s * f) / g0.s;
    const tx = st.mx - g0.mx * f, ty = st.my - g0.my * f;
    svg.style.transformOrigin = "0 0";
    svg.style.transform = `translate(${tx}px,${ty}px) scale(${f})`;
    g0.live = { f, tx, ty };
  }
  function endGesture() {
    if (!g0 || !g0.live) { g0 = null; return; }
    const { f, tx, ty } = g0.live;
    // screen point p maps to old screen (p - t)/f
    const ns = g0.s * f;
    const ox = (W / 2 - tx) / f, oy = (H / 2 - ty) / f; // old screen coords now at center
    cx = g0.cx + (ox - W / 2) / g0.s; cy = g0.cy + (oy - H / 2) / g0.s; s = ns;
    g0 = null; commit();
  }
  stage.addEventListener("pointerdown", e => {
    cancelAnimationFrame(anim);
    stage.setPointerCapture(e.pointerId); pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
    down = pts.size === 1 ? { x: e.clientX, y: e.clientY, t: performance.now() } : null;
    if (g0) endGesture(); startGesture(); stage.classList.add("drag");
  });
  stage.addEventListener("pointermove", e => {
    if (!pts.has(e.pointerId)) return;
    pts.set(e.pointerId, { x: e.clientX, y: e.clientY }); if (g0) liveGesture();
  });
  const up = e => {
    if (!pts.has(e.pointerId)) return;
    pts.delete(e.pointerId);
    const tap = down && !pts.size && Math.hypot(e.clientX - down.x, e.clientY - down.y) < 6 && performance.now() - down.t < 500;
    endGesture();
    if (tap) { const x = e.clientX, y = e.clientY; taps.forEach(f => f(x, y, cx + (x - W / 2) / s, cy + (y - H / 2) / s)); }
    down = null;
    if (pts.size) startGesture(); else stage.classList.remove("drag");
  };
  stage.addEventListener("pointerup", up); stage.addEventListener("pointercancel", up);
  stage.addEventListener("wheel", e => {
    e.preventDefault();
    const k = e.ctrlKey ? 0.01 : 0.0022;
    zoomAt(Math.exp(-e.deltaY * k), e.clientX, e.clientY);
  }, { passive: false });
  stage.addEventListener("dblclick", e => zoomAt(e.shiftKey ? 0.5 : 2, e.clientX, e.clientY, true));

  // ---- controls ----
  const btn = id => document.getElementById(id);
  btn("zin").onclick = () => zoomAt(2, W / 2, H / 2, true);
  btn("zout").onclick = () => zoomAt(0.5, W / 2, H / 2, true);
  btn("home").onclick = () => { const b = D.home; glide(clampS(Math.min(W / b[2], H / b[3])), b[0] + b[2] / 2, b[1] + b[3] / 2, 420); };
  addEventListener("keydown", e => {
    if (e.target.closest && e.target.closest("input,textarea")) return;
    const step = 80;
    if (e.key === "+" || e.key === "=") zoomAt(1.5, W / 2, H / 2, true);
    else if (e.key === "-") zoomAt(1 / 1.5, W / 2, H / 2, true);
    else if (e.key === "ArrowLeft") { cx -= step / s; commit(); }
    else if (e.key === "ArrowRight") { cx += step / s; commit(); }
    else if (e.key === "ArrowUp") { cy -= step / s; commit(); }
    else if (e.key === "ArrowDown") { cy += step / s; commit(); }
    else if (e.key === "0") fit(D.home);
  });
  addEventListener("resize", () => {
    const oldW = W; W = innerWidth; H = innerHeight; s = clampS(s * W / oldW); commit();
  });

  // ---- theme (auto / light / dark), colors from config ----
  const modes = ["auto", "light", "dark"];
  let mode = store.get("theme", "auto");
  const mq = matchMedia("(prefers-color-scheme: dark)");
  function applyTheme() {
    const dark = mode === "dark" || (mode === "auto" && mq.matches);
    const c = C.colors, r = document.documentElement.style;
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    r.setProperty("--sea", dark ? c.seaDark : c.sea);
    r.setProperty("--land", dark ? c.landDark : c.land);
    r.setProperty("--home", dark ? c.homeDark : c.home);
    r.setProperty("--nb-edge", dark ? c.neighborEdgeDark : c.neighborEdge);
    r.setProperty("--border", dark ? c.borderDark : c.border);
    document.querySelector('meta[name="theme-color"]').content = dark ? c.seaDark : c.sea;
    const label = { auto: T.themeAuto, light: T.themeLight, dark: T.themeDark }[mode];
    btn("theme").title = `${T.theme}: ${label}`; btn("theme").setAttribute("aria-label", `${T.theme}: ${label}`);
  }
  btn("theme").onclick = () => { mode = modes[(modes.indexOf(mode) + 1) % 3]; store.set("theme", mode); applyTheme(); tip(`${T.theme}: ${btn("theme").title.split(": ")[1]}`); };
  mq.addEventListener && mq.addEventListener("change", applyTheme);
  // Language: Somlandic button present but inactive until a word list exists.
  btn("lang").onclick = () => tip(T.langSoon);

  let tipT; function tip(msg) { const t = btn("tip"); t.textContent = msg; t.hidden = false; clearTimeout(tipT); tipT = setTimeout(() => t.hidden = true, 1800); }

  // ---- scale bar (metric) ----
  function scaleBar() {
    const kmPerPx = 1 / (s * U), target = 110 * kmPerPx;
    const nice = [0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000];
    let v = nice[0]; for (const n of nice) if (n <= target) v = n;
    btn("sb").style.width = (v / kmPerPx) + "px";
    btn("sk").textContent = v < 1 ? `${Math.round(v * 1000)} m` : `${v} km`;
  }

  document.getElementById("tName").textContent = C.country;
  document.getElementById("tSub").textContent = C.subtitle;
  document.title = `${C.country} Map`;
  svg.setAttribute("aria-label", T.map);

  const gPlaces = el("g", { id: "L-places" }, svg);
  // fly to a map point; kmWide = width of the view on arrival
  function flyTo(x, y, kmWide) { glide(clampS(W / (kmWide * U)), x, y, 480); }
  const toScreen = (x, y) => [(x - cx) * s + W / 2, (y - cy) * s + H / 2];
  window.MAP = { toMap, toLatLon, svg, layers: { labels: gLab, places: gPlaces }, el, flyTo, toScreen, tip,
    view: () => ({ cx, cy, s, W, H }),
    onView: f => { listeners.push(f); f({ cx, cy, s, W, H }); }, onTap: f => taps.push(f), fit, zoomAt };
  applyTheme();
  const deep = location.hash.match(/view=([-\d.]+),([-\d.]+),([\d.]+)/);
  if (deep) { const [la, lo] = [+deep[1], +deep[2]]; [cx, cy] = toMap(la, lo); s = clampS(W / (+deep[3] * U)); commit(); }
  else fit(D.home);
})();
