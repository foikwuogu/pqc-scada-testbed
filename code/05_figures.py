#!/usr/bin/env python3
"""Figures and the stats file. Every number quoted in any document comes from paper/stats.json.

Usage: python3 code/05_figures.py [--final]     (without --final every figure carries a DRAFT tag)
"""
import csv, json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FINAL = "--final" in sys.argv
ROOT = Path(__file__).resolve().parents[1]
P, F = ROOT / "data/processed", ROOT / "paper/figures"
F.mkdir(parents=True, exist_ok=True)
summ = list(csv.DictReader(open(P / "handshake_summary.csv")))
lm = list(csv.DictReader(open(P / "linkmodel.csv")))
bc = json.load(open(P / "build_checks.json"))
prof = list(csv.DictReader(open(ROOT / "code/link_profiles.csv")))

# Reference categorical palette (dataviz skill, light mode), fixed order.
S1, S2, S3, S4, S5 = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#ec4647"
INK, INK2, GRID = "#1f1f1f", "#5f5f5f", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 200})

def srow(sig, group, mode="full", tickets="stateless", mtls="1"):
    return next(r for r in summ if (r["sig"], r["group"], r["mode"], r["tickets"], r["mtls"]) == (sig, group, mode, tickets, mtls))
def lrow(sid, profile, loss=0.0):
    return next(r for r in lm if r["scenario"] == sid and r["profile"] == profile and abs(float(r["loss"]) - loss) < 1e-9)
def sid(sig, group, mode="full", tickets="stateless", mtls=1, app="dnp3"):
    return f"{sig}|{group}|{mode}|{tickets}|mtls{mtls}|{app}"
PLAIN = "plaintext|none|none|none|mtls0|dnp3"

def stamp(fig):
    if not FINAL:
        fig.text(0.995, 0.005, "DRAFT - not verified", ha="right", va="bottom", fontsize=7, color="#b00020")

CONFIGS = [  # (key, label, sig, group)
    # Terminology: key exchange (KEX) and authentication are named separately. "Hybrid KEX"
    # = X25519MLKEM768; "PQ auth" = ML-DSA certificates; "fully PQ" = pure ML-KEM + ML-DSA.
    ("classical", "ECDSA + X25519 (classical)", "ecdsa-p256", "x25519"),
    ("hybrid_kex", "ECDSA + X25519MLKEM768 (hybrid KEX)", "ecdsa-p256", "X25519MLKEM768"),
    ("pq44", "ML-DSA-44 + X25519MLKEM768 (PQ auth, hybrid KEX)", "mldsa44", "X25519MLKEM768"),
    ("pure_pq44", "ML-DSA-44 + ML-KEM-768 (fully PQ)", "mldsa44", "MLKEM768"),
    ("pq65", "ML-DSA-65 + X25519MLKEM768 (PQ auth, hybrid KEX)", "mldsa65", "X25519MLKEM768"),
    ("pq65_1024", "ML-DSA-65 + ML-KEM-1024 (fully PQ)", "mldsa65", "MLKEM1024"),
    ("rsa", "RSA-2048 + X25519 (legacy)", "rsa2048", "x25519"),
]
stats = {"environment": (ROOT / "data/raw/ENVIRONMENT.txt").read_text().strip().splitlines(),
         # bc["configs"] counts configuration x handshake mode (full, resumed) cells: 112 x 2 = 224.
         "counts": {"handshakes": bc["raw_rows"], "configurations": bc["configs"] // 2, "config_mode_cells": bc["configs"],
                    "handshakes_per_mode": bc["raw_rows"] // bc["configs"],
                    "scenarios": len({r["scenario"] for r in lm}), "model_rows": len(lm),
                    "runs_per_lossy_cell": int(max(int(r["runs"]) for r in lm))},
         "cert_der_bytes": bc["cert_der_bytes"], "configs": {}}
for key, label, sig, group in CONFIGS:
    r = srow(sig, group)
    c = {"label": label, "bytes_total": int(float(r["bytes_total"])),
         "bytes_master_to_rtu": int(float(r["bytes_master_to_rtu"])), "bytes_rtu_to_master": int(float(r["bytes_rtu_to_master"])),
         "server_flight_bytes": int(float(r["f2_bytes"])), "client_cert_flight_bytes": int(float(r["f3_bytes"])),
         "ticket_flight_stateless": int(float(r["f4_bytes"])),
         "ticket_flight_stateful": int(float(srow(sig, group, "full", "stateful")["f4_bytes"])),
         "resumed_bytes_stateless": int(float(srow(sig, group, "resumed", "stateless")["bytes_total"])),
         "resumed_bytes_stateful": int(float(srow(sig, group, "resumed", "stateful")["bytes_total"])),
         "resumed_clienthello_stateless": int(float(srow(sig, group, "resumed", "stateless")["f1_bytes"])),
         "resumed_clienthello_stateful": int(float(srow(sig, group, "resumed", "stateful")["f1_bytes"])),
         "cpu_client_ms": round(float(r["cpu_client_med_us"]) / 1000, 2), "cpu_server_ms": round(float(r["cpu_server_med_us"]) / 1000, 2), "cpu_client_p95_ms": round(float(r["cpu_client_p95_us"]) / 1000, 2), "cpu_server_p95_ms": round(float(r["cpu_server_p95_us"]) / 1000, 2),
         "heap_client_kib": round(float(r["heap_client_med"]) / 1024, 1), "heap_server_kib": round(float(r["heap_server_med"]) / 1024, 1),
         "links": {}}
    for p in prof:
        n = p["name"]; full = lrow(sid(sig, group), n); res = lrow(sid(sig, group, "resumed", "stateful"), n)
        c["links"][n] = {"t0_ms": float(full["first_ms"]), "t0_resumed_stateful_ms": float(res["first_ms"]),
                         "fail30": {f"{float(x['loss'])*100:g}%": float(x["fail30"]) for x in lm if x["scenario"] == sid(sig, group) and x["profile"] == n},
                         "fail30_resumed_stateful": {f"{float(x['loss'])*100:g}%": float(x["fail30"]) for x in lm if x["scenario"] == sid(sig, group, "resumed", "stateful") and x["profile"] == n},
                         "p95_ms": {f"{float(x['loss'])*100:g}%": float(x["p95_ms"]) for x in lm if x["scenario"] == sid(sig, group) and x["profile"] == n},
                         "fail30_ci95": {f"{float(x['loss'])*100:g}%": [float(x["fail30_lo"]), float(x["fail30_hi"])] for x in lm if x["scenario"] == sid(sig, group) and x["profile"] == n},
                         "median_ms": {f"{float(x['loss'])*100:g}%": float(x["median_ms"]) for x in lm if x["scenario"] == sid(sig, group) and x["profile"] == n},
                         "median_ci95_ms": {f"{float(x['loss'])*100:g}%": [float(x["median_lo_ms"]), float(x["median_hi_ms"])] for x in lm if x["scenario"] == sid(sig, group) and x["profile"] == n},
                         "iqr_ms": {f"{float(x['loss'])*100:g}%": [float(x["p25_ms"]), float(x["p75_ms"])] for x in lm if x["scenario"] == sid(sig, group) and x["profile"] == n}}
    stats["configs"][key] = c
stats["plaintext"] = {p["name"]: float(lrow(PLAIN, p["name"])["first_ms"]) for p in prof}
r0 = srow("ecdsa-p256", "x25519")
stats["tls_record_overhead_bytes"] = int(r0["dnp3_req_tls"]) - int(r0["dnp3_req_plain"])
stats["dnp3_frames"] = {"request_plain": int(r0["dnp3_req_plain"]), "response_plain": int(r0["dnp3_resp_plain"])}
stats["modbus_frames"] = {"request_plain": int(r0["modbus_req_plain"]), "response_plain": int(r0["modbus_resp_plain"])}
cl, p44 = stats["configs"]["classical"], stats["configs"]["pq44"]
stats["headline"] = {
    "bytes_ratio_pq44_vs_classical": round(p44["bytes_total"] / cl["bytes_total"], 1),
    "radio9k6_t0_classical_s": round(cl["links"]["radio-9k6"]["t0_ms"] / 1000, 1),
    "radio9k6_t0_pq44_s": round(p44["links"]["radio-9k6"]["t0_ms"] / 1000, 1),
    "radio9k6_t0_pq44_resumed_stateful_s": round(p44["links"]["radio-9k6"]["t0_resumed_stateful_ms"] / 1000, 1),
    "radio9k6_fail30_pq44_at_1pct": p44["links"]["radio-9k6"]["fail30"]["1%"],
    "radio9k6_fail30_pq44_at_2pct": p44["links"]["radio-9k6"]["fail30"]["2%"],
    "radio9k6_fail30_classical_at_5pct": cl["links"]["radio-9k6"]["fail30"]["5%"],
    "radio9k6_fail30_pq44_resumed_stateful_at_5pct": p44["links"]["radio-9k6"]["fail30_resumed_stateful"]["5%"],
    "radio19k2_t0_pq44_s": round(p44["links"]["radio-19k2"]["t0_ms"] / 1000, 1),
    "ltem_t0_classical_s": round(cl["links"]["lte-m"]["t0_ms"] / 1000, 2),
    "ltem_t0_pq44_s": round(p44["links"]["lte-m"]["t0_ms"] / 1000, 2),
    "geo_t0_classical_s": round(cl["links"]["geo-vsat"]["t0_ms"] / 1000, 2),
    "geo_t0_pq44_s": round(p44["links"]["geo-vsat"]["t0_ms"] / 1000, 2),
    "cpu_pq44_client_ms": p44["cpu_client_ms"], "cpu_pq44_server_ms": p44["cpu_server_ms"],
}
lossy = [r for r in lm if int(r["runs"]) > 1]
stats["mc"] = {"max_wilson_halfwidth_pp": round(max(float(r["fail30_hi"]) - float(r["fail30_lo"]) for r in lossy) / 2 * 100, 1)}
# CPU sensitivity (08_cpu_sensitivity.sh): loss-free time with every cpu_us x1, x10, x50.
cs = list(csv.DictReader(open(P / "cpu_sensitivity.csv")))
stats["cpu_sensitivity"] = {}
for key, s_ in {"classical": sid("ecdsa-p256", "x25519"), "pq44": sid("mldsa44", "X25519MLKEM768"), "pq65": sid("mldsa65", "X25519MLKEM768"),
                "pure_pq44": sid("mldsa44", "MLKEM768"), "pq44_resumed_stateful": sid("mldsa44", "X25519MLKEM768", "resumed", "stateful")}.items():
    stats["cpu_sensitivity"][key] = {p["name"]: {f"x{r['cpu_scale']}": float(r["t0_ms"]) for r in cs if r["scenario"] == s_ and r["profile"] == p["name"]} for p in prof}
(ROOT / "paper/stats.json").write_text(json.dumps(stats, indent=1))

# ---- Figure 1: handshake bytes by direction ----
fig, ax = plt.subplots(figsize=(6.6, 3.0))
labels = [stats["configs"][k]["label"] for k, *_ in CONFIGS][::-1]
m2r = [stats["configs"][k]["bytes_master_to_rtu"] / 1000 for k, *_ in CONFIGS][::-1]
r2m = [stats["configs"][k]["bytes_rtu_to_master"] / 1000 for k, *_ in CONFIGS][::-1]
y = range(len(labels))
ax.barh(y, m2r, color=S1, height=0.55, label="Master → RTU")
ax.barh(y, r2m, left=[a + 0.15 for a in m2r], color=S2, height=0.55, label="RTU → Master")
for i, (a, b) in enumerate(zip(m2r, r2m)):
    ax.text(a + b + 0.6, i, f"{a + b:.1f} kB", va="center", fontsize=8, color=INK)
ax.set_yticks(list(y)); ax.set_yticklabels(labels, fontsize=8)
ax.set_xlabel("Bytes on the wire (kB), full mutual-TLS handshake")
ax.xaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.legend(frameon=False, loc="lower right", fontsize=8)
ax.set_xlim(0, max(a + b for a, b in zip(m2r, r2m)) * 1.18)
fig.tight_layout(); stamp(fig); fig.savefig(F / "fig1_handshake_bytes.png"); plt.close(fig)

# ---- Figure 2: time to first secured poll, loss-free, per link (log scale) ----
order = ["radio-9k6", "radio-19k2", "geo-vsat", "lte-m", "lte450", "lte-cat1", "leo", "private-lte", "microwave-licensed"]
names = {p["name"]: p["label"] for p in prof}
series = [("No TLS (reference)", None, "#8a8a8a", "o"), ("ECDSA + X25519 (classical)", "classical", S1, "o"),
          ("ECDSA + X25519MLKEM768 (hybrid KEX)", "hybrid_kex", S2, "s"), ("ML-DSA-44 + X25519MLKEM768", "pq44", S3, "D"),
          ("ML-DSA-65 + X25519MLKEM768", "pq65", S4, "^")]
fig, ax = plt.subplots(figsize=(6.6, 4.6))
for j, (lab, key, col, mk) in enumerate(series):
    xs = [stats["plaintext"][n] / 1000 if key is None else stats["configs"][key]["links"][n]["t0_ms"] / 1000 for n in order]
    ys = [i + (j - 2) * 0.12 for i in range(len(order))]
    ax.scatter(xs, ys, s=26, color=col, marker=mk, label=lab, zorder=3, edgecolor="white", linewidth=0.8)
ax.set_xscale("log"); ax.set_yticks(range(len(order))); ax.set_yticklabels([names[n] for n in order], fontsize=8)
ax.invert_yaxis(); ax.axvline(30, color="#b00020", lw=0.8, ls="--"); ax.text(29, len(order) - 0.55, "30 s timeout ", color="#b00020", fontsize=7, ha="right", va="center")
ax.set_xlabel("Time to first secured DNP3 poll (s, log scale), no loss")
ax.xaxis.grid(True, which="major", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.32, -0.16), ncol=2)
fig.tight_layout(); stamp(fig); fig.savefig(F / "fig2_time_to_first_poll.png"); plt.close(fig)

# ---- Figure 3: failure share vs loss on narrowband radio ----
fig, axes = plt.subplots(1, 2, figsize=(6.6, 3.3), sharey=True)
lines = [("ECDSA + X25519, full", sid("ecdsa-p256", "x25519"), S1, "-"),
         ("ML-DSA-44 + X25519MLKEM768, full", sid("mldsa44", "X25519MLKEM768"), S3, "-"),
         ("ML-DSA-65 + X25519MLKEM768, full", sid("mldsa65", "X25519MLKEM768"), S4, "-"),
         ("ML-DSA-44 + X25519MLKEM768, resumed (stateful ticket)", sid("mldsa44", "X25519MLKEM768", "resumed", "stateful"), S2, "--")]
for ax, pn in zip(axes, ["radio-9k6", "radio-19k2"]):
    for lab, s, col, ls in lines:
        pts = sorted((float(r["loss"]) * 100, float(r["fail30"]) * 100, float(r["fail30_lo"]) * 100, float(r["fail30_hi"]) * 100) for r in lm if r["scenario"] == s and r["profile"] == pn)
        ax.fill_between([q[0] for q in pts], [q[2] for q in pts], [q[3] for q in pts], color=col, alpha=0.18, lw=0)
        ax.plot([q[0] for q in pts], [q[1] for q in pts], color=col, ls=ls, lw=2, marker="o", ms=4, label=lab)
    ax.set_title(names[pn], fontsize=8.5, color=INK); ax.set_xlabel("Packet loss (%)")
    if pn == "radio-9k6":
        ax.text(5, 88, "Both ML-DSA lines sit at 100%:\nthe handshake alone exceeds 30 s", fontsize=6.5, color=INK2, ha="center", va="top")
        ax.text(5, 8, "ECDSA full and PQ resumed: ~0%", fontsize=6.5, color=INK2, ha="center")
    ax.yaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True); ax.set_ylim(-3, 103)
axes[0].set_ylabel("Polls not secured within 30 s (%)")
h, l = axes[1].get_legend_handles_labels()
fig.legend(h, l, frameon=False, fontsize=6.8, loc="lower center", ncol=2)
fig.tight_layout(rect=(0, 0.13, 1, 1)); stamp(fig); fig.savefig(F / "fig3_failure_vs_loss.png"); plt.close(fig)

# ---- Figure 4: resumption and ticket choice (bytes), ML-DSA-44 + hybrid ----
fig, ax = plt.subplots(figsize=(6.6, 2.4))
cats = ["Full handshake", "Resumed, stateless ticket", "Resumed, stateful ticket"]
vals = [p44["bytes_total"] / 1000, p44["resumed_bytes_stateless"] / 1000, p44["resumed_bytes_stateful"] / 1000]
ax.barh(range(3), vals, color=[S3, S2, S1], height=0.55)
for i, v in enumerate(vals): ax.text(v + 0.4, i, f"{v:.1f} kB", va="center", fontsize=8, color=INK)
ax.set_yticks(range(3)); ax.set_yticklabels(cats, fontsize=8); ax.invert_yaxis()
ax.set_xlabel("Bytes on the wire (kB), ticket flight included")
ax.xaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True); ax.set_xlim(0, max(vals) * 1.15)
fig.tight_layout(); stamp(fig); fig.savefig(F / "fig4_resumption_bytes.png"); plt.close(fig)

# ---- Figure S1: the full comparison matrix on every link profile ----
# Key exchange (classical, hybrid, pure ML-KEM) x certificate (ECDSA, ML-DSA-44, ML-DSA-65), loss-free,
# modelled time to the first secured DNP3 poll as a multiple of ECDSA + X25519 on the same link.
from matplotlib.colors import LinearSegmentedColormap
SEQ = LinearSegmentedColormap.from_list("seq_blue", ["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
mx_rows = [(s_, g_) for s_ in ("ecdsa-p256", "mldsa44", "mldsa65") for g_ in ("x25519", "X25519MLKEM768", "MLKEM768")]
mx_names = {"ecdsa-p256": "ECDSA P-256", "mldsa44": "ML-DSA-44", "mldsa65": "ML-DSA-65",
            "x25519": "X25519", "X25519MLKEM768": "X25519MLKEM768", "MLKEM768": "ML-KEM-768"}
mx_prof = [p_["name"] for p_ in prof]
grid_ = [[float(lrow(sid(s_, g_), pn)["median_ms"]) / float(lrow(sid("ecdsa-p256", "x25519"), pn)["median_ms"])
          for pn in mx_prof] for s_, g_ in mx_rows]
fig, ax = plt.subplots(figsize=(7.4, 3.9))
im = ax.imshow(grid_, cmap=SEQ, vmin=1, vmax=max(max(r_) for r_ in grid_), aspect="auto")
for i, r_ in enumerate(grid_):
    for j, v in enumerate(r_):
        ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=6.5, color="white" if v > 0.55 * max(max(q) for q in grid_) else INK)
ax.set_xticks(range(len(mx_prof))); ax.set_xticklabels([names[n] for n in mx_prof], rotation=35, ha="right", fontsize=6.5)
ax.set_yticks(range(len(mx_rows))); ax.set_yticklabels([f"{mx_names[s_]} + {mx_names[g_]}" for s_, g_ in mx_rows], fontsize=7)
for sp in ax.spines.values(): sp.set_visible(False)
ax.set_xticks([x - 0.5 for x in range(1, len(mx_prof))], minor=True); ax.set_yticks([y - 0.5 for y in range(1, len(mx_rows))], minor=True)
ax.grid(which="minor", color="white", lw=2); ax.tick_params(which="minor", length=0)
cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02); cb.set_label("x ECDSA + X25519 (same link)", fontsize=7); cb.ax.tick_params(labelsize=6.5)
ax.set_title("Modelled time to first secured DNP3 poll, no loss, relative to classical TLS", fontsize=8.5, color=INK)
fig.tight_layout(); stamp(fig); fig.savefig(F / "figS1_comparison_matrix.png"); plt.close(fig)
with open(ROOT / "paper/tables/tableS1_comparison_matrix.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(["certificate", "key_exchange"] + [f"{n}_t0_ms" for n in mx_prof] + [f"{n}_x_classical" for n in mx_prof])
    for (s_, g_), r_ in zip(mx_rows, grid_):
        w.writerow([s_, g_] + [float(lrow(sid(s_, g_), n)["median_ms"]) for n in mx_prof] + [round(v, 3) for v in r_])

# ---- Table 1: crypto cost per configuration (CSV for the manuscript) ----
with open(ROOT / "paper/tables/table1_crypto_cost.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["Configuration", "Total bytes", "Master->RTU", "RTU->Master", "Client CPU ms, median (p95)", "Server CPU ms, median (p95)", "Client heap (KiB)", "Server heap (KiB)"])
    for k, *_ in CONFIGS:
        c = stats["configs"][k]
        w.writerow([c["label"], c["bytes_total"], c["bytes_master_to_rtu"], c["bytes_rtu_to_master"], f'{c["cpu_client_ms"]} ({c["cpu_client_p95_ms"]})', f'{c["cpu_server_ms"]} ({c["cpu_server_p95_ms"]})', c["heap_client_kib"], c["heap_server_kib"]])
print(json.dumps(stats["headline"], indent=1))
