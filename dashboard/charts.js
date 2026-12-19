/* PQC SCADA testbed dashboard: chart drawing shared by dashboard/index.html (static, offline)
 * and the hosted dashboard page. Plain SVG and DOM, no libraries. Every function empties `el`
 * and draws into it, so calling it again (new filter, new width) leaves one chart.
 * Rows may hold numbers or numeric text (CSV); everything is converted with num(). */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";

  // Same names, order and colours as the paper figures (analysis/make_figures.py).
  const PROFILES = ["microwave_licensed", "private_lte", "lte_public", "lte450", "radio900_25k", "radio_12k5", "satellite_geo",
    // Phase C (real stacks over Linux netem), code/link_profiles.csv names with a pc_ prefix
    "pc_microwave-licensed", "pc_private-lte", "pc_leo", "pc_lte-cat1", "pc_lte450", "pc_lte-m", "pc_geo-vsat", "pc_radio-19k2", "pc_radio-9k6"];
  const PNAME = {
    microwave_licensed: "Licensed microwave", private_lte: "Private LTE", lte_public: "Public LTE",
    lte450: "LTE 450", radio900_25k: "900 MHz radio, 64 kbps", radio_12k5: "12.5 kHz radio, 19.2 kbps",
    satellite_geo: "GEO satellite",
    "pc_microwave-licensed": "Licensed microwave", "pc_private-lte": "Private LTE", pc_leo: "LEO satellite",
    "pc_lte-cat1": "LTE Cat-1", pc_lte450: "LTE 450", "pc_lte-m": "LTE-M", "pc_geo-vsat": "GEO VSAT",
    "pc_radio-19k2": "Licensed radio, 19.2 kbps", "pc_radio-9k6": "Licensed radio, 9.6 kbps"
  };
  const PSHORT = {
    microwave_licensed: "Microwave", private_lte: "Private LTE", lte_public: "Public LTE", lte450: "LTE 450",
    radio900_25k: "900 MHz", radio_12k5: "12.5 kHz", satellite_geo: "GEO",
    "pc_microwave-licensed": "Microwave", "pc_private-lte": "Private LTE", pc_leo: "LEO", "pc_lte-cat1": "LTE Cat-1",
    pc_lte450: "LTE 450", "pc_lte-m": "LTE-M", "pc_geo-vsat": "GEO", "pc_radio-19k2": "19.2 kbps", "pc_radio-9k6": "9.6 kbps"
  };
  const KEMS = ["x25519", "p256", "x25519mlkem768", "mlkem768"];
  const KNAME = { x25519: "X25519", p256: "P-256", x25519mlkem768: "X25519MLKEM768", mlkem768: "ML-KEM-768" };
  const CERTS = ["ecdsa-p256", "mldsa44", "mldsa65"];
  const CNAME = { "ecdsa-p256": "ECDSA P-256", mldsa44: "ML-DSA-44", mldsa65: "ML-DSA-65" };
  const CCOLOR = { "ecdsa-p256": "#257de0", mldsa44: "#f47230", mldsa65: "#00b894" };
  const KDASH = { x25519: "", p256: "1 3", x25519mlkem768: "6 3", mlkem768: "2 2" };
  const VNAME = {
    resume: "PSK resumption", fullchain: "Root CA also sent", nagle: "Nagle on (no TCP_NODELAY)",
    initcwnd20: "TCP initial window 20", ossl34: "OpenSSL 3.4 + oqs-provider"
  };
  const SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
  const INK = "var(--color-fg, #191919)", INK2 = "var(--cds-text-secondary, var(--color-fg-muted, #666))";
  const GRID = "var(--cds-chart-grid, #e4e4e4)", AXIS = "var(--cds-chart-axis, #bdbdbd)";

  const num = (v) => (v === null || v === undefined || v === "" ? NaN : +v);
  const fmtMs = (ms) => {
    if (!isFinite(ms)) return "–";
    if (ms >= 10000) return (ms / 1000).toFixed(1) + " s";
    if (ms >= 1000) return (ms / 1000).toFixed(2) + " s";
    if (ms >= 100) return Math.round(ms) + " ms";
    return ms.toFixed(1) + " ms";
  };
  const fmtInt = (v) => (isFinite(v) ? Math.round(v).toLocaleString("en-US") : "–");
  const fmtPct = (v) => (isFinite(v) ? (Math.round(v * 1000) / 10).toString().replace(/\.0$/, "") + " %" : "–");
  const fmtRatio = (v) => (isFinite(v) ? v.toFixed(2) + "×" : "–");
  const combo = (r) => KNAME[r.kem] + " + " + CNAME[r.cert];

  function svgEl(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function text(parent, x, y, s, attrs) {
    const t = svgEl("text", Object.assign({ x, y, fill: INK2, "font-size": 11 }, attrs || {}), parent);
    t.textContent = s;
    return t;
  }
  function width(el, min) { return Math.max(min || 300, Math.floor(el.clientWidth || el.getBoundingClientRect().width || 640)); }

  // Tooltip: one absolutely positioned box inside the chart's own (relative) element.
  function tooltip(el) {
    el.style.position = "relative";
    const tip = document.createElement("div");
    tip.className = "pqd-tip";
    tip.hidden = true;
    el.appendChild(tip);
    return {
      show(evt, lines) {
        tip.replaceChildren(...lines.map((l, i) => { const d = document.createElement("div"); d.textContent = l; if (i === 0) d.className = "pqd-tip-h"; return d; }));
        tip.hidden = false;
        const box = el.getBoundingClientRect();
        let x = evt.clientX - box.left + 12, y = evt.clientY - box.top + 12;
        const w = tip.offsetWidth, h = tip.offsetHeight;
        if (x + w > box.width) x = Math.max(0, evt.clientX - box.left - w - 12);
        if (y + h > box.height) y = Math.max(0, evt.clientY - box.top - h - 12);
        tip.style.left = x + "px"; tip.style.top = y + "px";
      },
      hide() { tip.hidden = true; }
    };
  }
  function hover(node, tip, lines) {
    node.addEventListener("pointerenter", (e) => tip.show(e, lines));
    node.addEventListener("pointermove", (e) => tip.show(e, lines));
    node.addEventListener("pointerleave", () => tip.hide());
  }
  function marker(parent, kem, x, y, r, color) {
    let m;
    if (kem === "x25519mlkem768") m = svgEl("rect", { x: x - r, y: y - r, width: 2 * r, height: 2 * r, rx: 1 }, parent);
    else if (kem === "mlkem768") m = svgEl("path", { d: `M${x},${y - r * 1.2}L${x + r * 1.15},${y + r * 0.85}L${x - r * 1.15},${y + r * 0.85}Z` }, parent);
    else if (kem === "p256") m = svgEl("path", { d: `M${x},${y - r * 1.2}L${x + r * 1.2},${y}L${x},${y + r * 1.2}L${x - r * 1.2},${y}Z` }, parent);
    else m = svgEl("circle", { cx: x, cy: y, r }, parent);
    m.setAttribute("fill", color);
    m.setAttribute("stroke", "var(--color-bg, #fff)");
    m.setAttribute("stroke-width", 1.5);
    return m;
  }
  function logTicks(lo, hi) {
    const out = [];
    for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++)
      for (const m of [1, 2, 5]) { const v = m * Math.pow(10, e); if (v >= lo * 0.999 && v <= hi * 1.001) out.push(v); }
    return out;
  }
  function placeholder(el, msg) {
    const p = document.createElement("p");
    p.className = "pqd-empty";
    p.textContent = msg || "No rows for this selection.";
    el.replaceChildren(p);
  }

  /* 1. Slowdown heat table: rows = key exchange + certificate, columns = links. */
  function heatTable(el, rows) {
    el.replaceChildren();
    rows = rows.filter((r) => isFinite(num(r.ratio)));
    if (!rows.length) return placeholder(el);
    const profs = PROFILES.filter((p) => rows.some((r) => r.profile === p));
    const combos = [];
    for (const k of KEMS) for (const c of CERTS) if (rows.some((r) => r.kem === k && r.cert === c)) combos.push([k, c]);
    const idx = new Map(rows.map((r) => [r.profile + "|" + r.kem + "|" + r.cert, r]));
    const wrap = document.createElement("div");
    wrap.className = "pqd-scroll";
    const t = document.createElement("table");
    t.className = "pqd-heat";
    const thead = t.createTHead().insertRow();
    const th0 = document.createElement("th"); th0.textContent = "Key exchange + certificate"; th0.scope = "col"; thead.appendChild(th0);
    for (const p of profs) { const th = document.createElement("th"); th.scope = "col"; th.textContent = PSHORT[p]; th.title = PNAME[p]; thead.appendChild(th); }
    const tb = t.createTBody();
    const tip = tooltip(el);
    // Baseline row: X25519 + ECDSA = 1 by definition.
    const br = tb.insertRow();
    const bh = document.createElement("th"); bh.scope = "row"; bh.textContent = "X25519 + ECDSA P-256 (baseline)"; br.appendChild(bh);
    for (let i = 0; i < profs.length; i++) { const td = br.insertCell(); td.textContent = "1.00×"; td.className = "pqd-base"; }
    for (const [k, c] of combos) {
      const tr = tb.insertRow();
      const th = document.createElement("th"); th.scope = "row"; th.textContent = KNAME[k] + " + " + CNAME[c]; tr.appendChild(th);
      for (const p of profs) {
        const td = tr.insertCell();
        const r = idx.get(p + "|" + k + "|" + c);
        if (!r) { td.textContent = "–"; continue; }
        const v = num(r.ratio), sig = String(r.significant) === "1" || r.significant === true;
        td.textContent = sig ? fmtRatio(v) : "n.s.";
        if (sig) {
          const b = Math.max(0, Math.min(SEQ.length - 1, Math.floor(Math.log(v) / Math.log(8) * SEQ.length)));
          td.style.background = SEQ[b];
          td.style.color = b >= 4 ? "#fff" : "#191919";
        } else td.className = "pqd-ns";
        hover(td, tip, [PNAME[p], KNAME[k] + " + " + CNAME[c],
          "Slowdown " + fmtRatio(v) + " (95 % CI " + num(r.ci95_lo).toFixed(2) + "–" + num(r.ci95_hi).toFixed(2) + ")",
          sig ? "Significant: the interval excludes 1" : "Not significant: the interval includes 1",
          "n = " + r.n + " vs " + r.n_base + " baseline"]);
      }
    }
    wrap.appendChild(t);
    el.prepend(wrap);
  }

  /* 2. Dot chart on a log scale: links along x, each combo a dot with its IQR whisker. */
  function dotChart(el, rows, o) {
    el.replaceChildren();
    o = Object.assign({ y: "median_ms", lo: "p25_ms", hi: "p75_ms", label: "Median time, ms (log scale)", height: 340 }, o || {});
    rows = rows.filter((r) => isFinite(num(r[o.y])) && num(r[o.y]) > 0);
    if (!rows.length) return placeholder(el);
    const profs = PROFILES.filter((p) => rows.some((r) => r.profile === p));
    const W = width(el), H = o.height, m = { l: 74, r: 10, t: 10, b: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    let lo = Infinity, hi = 0;
    for (const r of rows) { lo = Math.min(lo, num(r[o.lo]) || num(r[o.y])); hi = Math.max(hi, num(r[o.hi]) || num(r[o.y])); }
    const nice = (v, up) => { const e = Math.pow(10, Math.floor(Math.log10(v))); const ms = up ? [1, 2, 5, 10] : [10, 5, 2, 1];
      for (const k of ms) if (up ? k * e >= v : k * e <= v) return k * e; return v; };
    lo = nice(lo, false); hi = nice(hi, true);
    const ys = (v) => m.t + ih - (Math.log10(v) - Math.log10(lo)) / (Math.log10(hi) - Math.log10(lo)) * ih;
    const band = iw / profs.length;
    const svg = svgEl("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.aria || "Dot chart" });
    for (const v of logTicks(lo, hi)) {
      const y = ys(v);
      svgEl("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: GRID }, svg);
      text(svg, m.l - 6, y + 4, v >= 1000 ? v / 1000 + " s" : v + " ms", { "text-anchor": "end" });
    }
    svgEl("line", { x1: m.l, x2: W - m.r, y1: m.t + ih, y2: m.t + ih, stroke: AXIS }, svg);
    const tip = tooltip(el);
    profs.forEach((p, i) => {
      const cx = m.l + band * (i + 0.5);
      const words = PSHORT[p].split(" ");
      const lab = text(svg, cx, m.t + ih + 16, "", { "text-anchor": "middle" });
      if (band < 70 && words.length > 1) {
        words.forEach((w, j) => { const ts = svgEl("tspan", { x: cx, dy: j ? 13 : 0 }, lab); ts.textContent = w; });
      } else lab.textContent = PSHORT[p];
      const pr = rows.filter((r) => r.profile === p);
      const combos = [];
      for (const k of KEMS) for (const c of CERTS) if (pr.some((r) => r.kem === k && r.cert === c)) combos.push([k, c]);
      const step = Math.min(10, (band - 8) / Math.max(1, combos.length));
      combos.forEach(([k, c], j) => {
        const r = pr.find((q) => q.kem === k && q.cert === c);
        const x = cx + (j - (combos.length - 1) / 2) * step, v = num(r[o.y]);
        const l = num(r[o.lo]), h = num(r[o.hi]);
        if (isFinite(l) && isFinite(h)) svgEl("line", { x1: x, x2: x, y1: ys(l), y2: ys(h), stroke: CCOLOR[c], "stroke-width": 2, "stroke-linecap": "round" }, svg);
        const mk = marker(svg, k, x, ys(v), Math.max(2.5, Math.min(4.5, step / 2.2)), CCOLOR[c]);
        const hit = svgEl("rect", { x: x - step / 2, y: m.t, width: Math.max(step, 6), height: ih, fill: "transparent" }, svg);
        const lines = [PNAME[p], combo(r), "Median " + fmtMs(v)];
        if (isFinite(l) && isFinite(h)) lines.push("Middle half " + fmtMs(l) + " – " + fmtMs(h));
        if (r.n_ok !== undefined) lines.push("n = " + r.n_ok + (r.n && r.n !== r.n_ok ? " of " + r.n : ""));
        hover(hit, tip, lines);
        mk.style.pointerEvents = "none";
      });
    });
    text(svg, 12, m.t + ih / 2, o.label, { transform: `rotate(-90 12 ${m.t + ih / 2})`, "text-anchor": "middle" });
    el.prepend(svg);
  }

  /* 3. Share completed vs packet loss for one link: one line per combo. */
  function lossLines(el, rows, o) {
    el.replaceChildren();
    o = Object.assign({ y: "share_within_10s", label: "Answered within 10 s", height: 300 }, o || {});
    rows = rows.filter((r) => isFinite(num(r[o.y])));
    if (!rows.length) return placeholder(el);
    const W = width(el), H = o.height, m = { l: 48, r: 12, t: 12, b: 40 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const losses = [...new Set(rows.map((r) => num(r.loss_pct)))].sort((a, b) => a - b);
    const xmax = Math.max(...losses, 1);
    const xs = (v) => m.l + (v / xmax) * iw, ys = (v) => m.t + ih - v * ih;
    const svg = svgEl("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": o.aria || "Line chart" });
    for (const v of [0, 0.25, 0.5, 0.75, 1]) {
      svgEl("line", { x1: m.l, x2: W - m.r, y1: ys(v), y2: ys(v), stroke: GRID }, svg);
      text(svg, m.l - 6, ys(v) + 4, v * 100 + " %", { "text-anchor": "end" });
    }
    for (const v of losses) text(svg, xs(v), m.t + ih + 16, String(v), { "text-anchor": "middle" });
    text(svg, m.l + iw / 2, H - 4, "Packet loss each way (%)", { "text-anchor": "middle" });
    const tip = tooltip(el);
    const series = [];
    for (const k of KEMS) for (const c of CERTS) {
      const s = rows.filter((r) => r.kem === k && r.cert === c).sort((a, b) => num(a.loss_pct) - num(b.loss_pct));
      if (s.length) series.push([k, c, s]);
    }
    series.forEach(([k, c, s], si) => {
      const jitter = (si - (series.length - 1) / 2) * 1.2;   // keep overlapping 100 % lines apart
      const pts = s.map((r) => [xs(num(r.loss_pct)), ys(num(r[o.y])) + jitter]);
      svgEl("path", { d: "M" + pts.map((p) => p.join(",")).join("L"), fill: "none", stroke: CCOLOR[c], "stroke-width": 2, "stroke-dasharray": KDASH[k] }, svg);
      s.forEach((r, i) => marker(svg, k, pts[i][0], pts[i][1], 3.5, CCOLOR[c]));
    });
    // One hit column per loss level listing every series.
    losses.forEach((v, i) => {
      const x0 = i === 0 ? m.l : (xs(losses[i - 1]) + xs(v)) / 2;
      const x1 = i === losses.length - 1 ? W - m.r : (xs(v) + xs(losses[i + 1])) / 2;
      const hit = svgEl("rect", { x: x0, y: m.t, width: Math.max(1, x1 - x0), height: ih, fill: "transparent" }, svg);
      const lines = [v + " % loss"].concat(series.map(([k, c, s]) => {
        const r = s.find((q) => num(q.loss_pct) === v);
        return combo({ kem: k, cert: c }) + ": " + (r ? fmtPct(num(r[o.y])) + (r.n ? " (n = " + r.n + ")" : "") : "–");
      }));
      hover(hit, tip, lines);
    });
    el.prepend(svg);
  }

  /* 4. Mitigation ratios (variant / fresh baseline) with 95 % CI, log x around 1. */
  function ratioRows(el, rows) {
    el.replaceChildren();
    rows = rows.filter((r) => isFinite(num(r.ratio)));
    if (!rows.length) return placeholder(el);
    const variants = Object.keys(VNAME).filter((v) => rows.some((r) => r.variant === v));
    const items = [];
    for (const v of variants) for (const r of rows.filter((q) => q.variant === v)) items.push(r);
    const rowH = 22, gap = 12, W = width(el), m = { l: Math.min(250, Math.max(170, W * 0.38)), r: 56, t: 8, b: 34 };
    const H = m.t + m.b + items.length * rowH + variants.length * gap;
    let lo = Infinity, hi = 0;
    for (const r of rows) { lo = Math.min(lo, num(r.ci95_lo), num(r.ratio)); hi = Math.max(hi, num(r.ci95_hi), num(r.ratio)); }
    lo = Math.min(lo, 0.5); hi = Math.max(hi, 2);
    const iw = W - m.l - m.r;
    const xs = (v) => m.l + (Math.log(v) - Math.log(lo)) / (Math.log(hi) - Math.log(lo)) * iw;
    const svg = svgEl("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Mitigation time ratios with 95 % confidence intervals" });
    const ticks = [0.25, 0.5, 1, 2, 4, 8].filter((v) => v >= lo && v <= hi);
    for (const v of ticks) {
      svgEl("line", { x1: xs(v), x2: xs(v), y1: m.t, y2: H - m.b, stroke: v === 1 ? AXIS : GRID, "stroke-width": v === 1 ? 1.5 : 1 }, svg);
      text(svg, xs(v), H - m.b + 16, v + "×", { "text-anchor": "middle" });
    }
    text(svg, m.l + iw / 2, H - 4, "Time to first response vs baseline (log scale; left of 1× = faster)", { "text-anchor": "middle" });
    const tip = tooltip(el);
    let y = m.t;
    for (const v of variants) {
      text(svg, 0, y + 12, VNAME[v], { fill: INK, "font-weight": 600 });
      y += gap;
      for (const r of rows.filter((q) => q.variant === v)) {
        const cy = y + rowH / 2 + 2, val = num(r.ratio), a = num(r.ci95_lo), b = num(r.ci95_hi);
        text(svg, 10, cy + 4, combo(r));
        svgEl("line", { x1: xs(a), x2: xs(b), y1: cy, y2: cy, stroke: CCOLOR[r.cert], "stroke-width": 2, "stroke-linecap": "round" }, svg);
        marker(svg, r.kem, xs(val), cy, 4, CCOLOR[r.cert]);
        const ns = a <= 1 && b >= 1;
        text(svg, W - m.r + 6, cy + 4, ns ? "n.s." : fmtRatio(val), { fill: ns ? INK2 : INK });
        const hit = svgEl("rect", { x: 0, y: y, width: W, height: rowH, fill: "transparent" }, svg);
        hover(hit, tip, [VNAME[v], combo(r), "Ratio " + fmtRatio(val) + " (95 % CI " + a.toFixed(2) + "–" + b.toFixed(2) + ")",
          ns ? "Not significant" : (val < 1 ? "Faster than the baseline" : "Slower than the baseline"), "n = " + r.n + " vs " + r.n_base]);
        y += rowH;
      }
    }
    el.prepend(svg);
  }

  /* 5. Handshake bytes by part, horizontal stacked bars per combo. */
  const PARTS = [["key_shares", "Key shares", "#257de0"], ["certificates", "Certificates", "#f47230"],
                 ["certificate_verify", "CertificateVerify", "#00b894"], ["other", "Other records", "#bdbdbd"]];
  function bytesBars(el, rows) {
    el.replaceChildren();
    rows = rows.filter((r) => isFinite(num(r.tls_bytes_total)));
    if (!rows.length) return placeholder(el);
    const items = [];
    for (const k of KEMS) for (const c of CERTS) { const r = rows.find((q) => q.kem === k && q.cert === c); if (r) items.push(r); }
    const W = width(el), rowH = 24, m = { l: Math.min(230, Math.max(150, W * 0.34)), r: 64, t: 6, b: 30 };
    const H = m.t + m.b + items.length * rowH, iw = W - m.l - m.r;
    const max = Math.max(...items.map((r) => num(r.tls_bytes_total)));
    const xs = (v) => (v / max) * iw;
    const svg = svgEl("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "TLS handshake bytes by part" });
    const step = max > 20000 ? 5000 : 2000;
    for (let v = 0; v <= max; v += step) {
      svgEl("line", { x1: m.l + xs(v), x2: m.l + xs(v), y1: m.t, y2: H - m.b, stroke: GRID }, svg);
      text(svg, m.l + xs(v), H - m.b + 14, v === 0 ? "0" : v / 1000 + " kB", { "text-anchor": "middle" });
    }
    const tip = tooltip(el);
    items.forEach((r, i) => {
      const y = m.t + i * rowH;
      text(svg, m.l - 8, y + rowH / 2 + 4, combo(r), { "text-anchor": "end" });
      let x = m.l;
      for (const [f, , col] of PARTS) {
        const w = xs(num(r[f]));
        if (w > 0) svgEl("rect", { x: x, y: y + 4, width: Math.max(0, w - 1), height: rowH - 8, fill: col, rx: 1 }, svg);
        x += w;
      }
      text(svg, x + 6, y + rowH / 2 + 4, (num(r.tls_bytes_total) / 1000).toFixed(1) + " kB", { fill: INK });
      const hit = svgEl("rect", { x: 0, y: y, width: W, height: rowH, fill: "transparent" }, svg);
      hover(hit, tip, [combo(r), "Total " + fmtInt(num(r.tls_bytes_total)) + " bytes"].concat(PARTS.map(([f, name]) => name + ": " + fmtInt(num(r[f])) + " B")));
    });
    el.prepend(svg);
  }

  window.PQC = { PROFILES, PNAME, PSHORT, KNAME, CNAME, CCOLOR, KDASH, VNAME, PARTS, num, fmtMs, fmtInt, fmtPct, fmtRatio,
    heatTable, dotChart, lossLines, ratioRows, bytesBars, placeholder };
})();
