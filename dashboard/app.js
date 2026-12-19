/* Static dashboard: wires the charts to the data that build.py inlined as window.PQC_DATA. */
(function () {
  "use strict";
  const D = window.PQC_DATA, P = window.PQC, num = P.num;
  const $ = (s) => document.querySelector(s);
  const state = { lossProfile: "radio_12k5", lossMetric: "share_within_10s", scadaProto: "dnp3",
    scadaLossProto: "dnp3", scadaLossProfile: "radio_12k5", mitProfile: "radio_12k5", pcProto: "dnp3", pcLoss: "0" };

  function bind(id, key) {
    const sel = document.getElementById(id);
    if (!sel) return;
    state[key] = sel.value;
    sel.addEventListener("change", () => { state[key] = sel.value; draw(); });
  }

  function done(n, ok) {
    return n === ok ? "All completed" : P.fmtInt(n - ok) + " did not complete (" + (100 * (n - ok) / n).toFixed(2) + " %)";
  }

  function kpis() {
    const k = D.kpis;
    const set = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
    set("k-hs", P.fmtInt(k.handshakes));
    set("k-hs-ok", done(k.handshakes, k.handshakes_ok));
    set("k-sc", P.fmtInt(k.scada));
    set("k-sc-ok", done(k.scada, k.scada_ok));
    set("k-worst", P.fmtRatio(k.worst.ratio));
    set("k-worst-what", P.PNAME[k.worst.profile] + ", " + P.KNAME[k.worst.kem] + " + " + P.CNAME[k.worst.cert]);
    set("k-hybrid", P.fmtRatio(k.hybrid_radio.ratio));
    set("k-run", k.run_date);
    if (k.phasec && k.phasec.cells) set("pc-sum", P.fmtInt(k.phasec.connections) + " connections in " + k.phasec.cells +
      " cells, nine link profiles, 0 to 10 % loss. " + done(k.phasec.connections, k.phasec.connections - k.phasec.failed) + " within the 60 s timeout.");
  }

  function draw() {
    P.dotChart($("#c-pc"), (D.phasec || []).filter((r) => r.proto === state.pcProto && r.loss_pct === +state.pcLoss),
      { label: "Median connect to first poll (log scale)", aria: "Phase C time to first secured poll per link, real stacks over netem" });
    P.heatTable($("#c-heat"), D.ttfr_ratio_heatmap);
    P.dotChart($("#c-links"), D.ttfr_by_link, { aria: "Median time to first response per link and combination, log scale" });
    P.lossLines($("#c-loss"), D.loss_completion.filter((r) => r.profile === state.lossProfile),
      { y: state.lossMetric, label: "", aria: "Share answered vs packet loss" });
    P.dotChart($("#c-scada"), D.scada_handshake.filter((r) => r.proto === state.scadaProto),
      { label: "Median handshake + first poll (log scale)", aria: "SCADA time to first data per link" });
    P.lossLines($("#c-scada-loss"), D.scada_loss.filter((r) => r.proto === state.scadaLossProto && r.profile === state.scadaLossProfile),
      { y: "share_first_data_within_10s", aria: "SCADA share with first data within 10 s vs packet loss" });
    P.ratioRows($("#c-mit"), D.mitigations.filter((r) => r.profile === state.mitProfile));
    P.bytesBars($("#c-bytes"), D.bytes_breakdown);
  }

  bind("s-loss-profile", "lossProfile");
  bind("s-loss-metric", "lossMetric");
  bind("s-scada-proto", "scadaProto");
  bind("s-scada-loss-proto", "scadaLossProto");
  bind("s-scada-loss-profile", "scadaLossProfile");
  bind("s-mit-profile", "mitProfile");
  bind("s-pc-proto", "pcProto");
  bind("s-pc-loss", "pcLoss");
  kpis();
  draw();
  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(draw, 120); });
})();
