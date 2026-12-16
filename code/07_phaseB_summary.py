#!/usr/bin/env python3
"""Phase B summary: real Linux TCP over tc netem versus the Phase A link model.

Reads  data/raw/phaseB_*.jsonl, data/processed/phaseB_vs_model.csv (from phaseB/compare.py)
Adds   paper/stats.json["phaseB"]   (run after 05_figures.py, before 06_manuscript.js)
Draws  paper/figures/fig5_phaseB_validation.png
"""
import csv, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FINAL = "--final" in sys.argv
ROOT = Path(__file__).resolve().parents[1]
rows = list(csv.DictReader(open(ROOT / "data/processed/phaseB_vs_model.csv")))
raw = [json.loads(l) for f in sorted((ROOT / "data/raw").glob("phaseB_*.jsonl")) for l in open(f)]
env = (ROOT / "data/raw/ENVIRONMENT_phaseB.txt").read_text().strip().splitlines()

def ratios(loss):
    return [float(r["ratio_measured_to_model"]) for r in rows if abs(float(r["loss"]) - loss) < 1e-9 and r["ratio_measured_to_model"]]
def cell(profile, sig, group, mode="full", tickets="stateless", loss=0.0):
    return next(r for r in rows if (r["profile"], r["sig"], r["group"], r["mode"], r["tickets"]) == (profile, sig, group, mode, tickets) and abs(float(r["loss"]) - loss) < 1e-9)

r0, r1, r5 = ratios(0.0), ratios(0.01), ratios(0.05)
pb = {
    "environment": env, "connections": len(raw), "cells": len(rows),
    "ok_connections": sum(1 for r in raw if r["ok"]),
    "ratio_loss0": {"median": round(st.median(r0), 2), "min": round(min(r0), 2), "max": round(max(r0), 2), "n": len(r0)},
    "ratio_loss1": {"median": round(st.median(r1), 2), "min": round(min(r1), 2), "max": round(max(r1), 2), "n": len(r1)},
    "ratio_loss5": {"median": round(st.median(r5), 2), "min": round(min(r5), 2), "max": round(max(r5), 2), "n": len(r5)},
    "measured": {}}
for key, (p, s, g, m, t) in {
        "radio9k6_classical": ("radio-9k6", "ecdsa-p256", "x25519", "full", "stateless"),
        "radio9k6_hybrid": ("radio-9k6", "ecdsa-p256", "X25519MLKEM768", "full", "stateless"),
        "radio9k6_pq44": ("radio-9k6", "mldsa44", "X25519MLKEM768", "full", "stateless"),
        "radio9k6_pq65": ("radio-9k6", "mldsa65", "X25519MLKEM768", "full", "stateless"),
        "radio9k6_pq44_resumed_stateful": ("radio-9k6", "mldsa44", "X25519MLKEM768", "resumed", "stateful"),
        "radio9k6_pq44_resumed_stateless": ("radio-9k6", "mldsa44", "X25519MLKEM768", "resumed", "stateless"),
        "radio19k2_pq44": ("radio-19k2", "mldsa44", "X25519MLKEM768", "full", "stateless"),
        "ltem_classical": ("lte-m", "ecdsa-p256", "x25519", "full", "stateless"),
        "ltem_pq44": ("lte-m", "mldsa44", "X25519MLKEM768", "full", "stateless"),
        "geo_classical": ("geo-vsat", "ecdsa-p256", "x25519", "full", "stateless"),
        "geo_pq44": ("geo-vsat", "mldsa44", "X25519MLKEM768", "full", "stateless"),
        "radio9k6_purepq44": ("radio-9k6", "mldsa44", "MLKEM768", "full", "stateless"),
        "ltem_purepq44": ("lte-m", "mldsa44", "MLKEM768", "full", "stateless"),
        "geo_purepq44": ("geo-vsat", "mldsa44", "MLKEM768", "full", "stateless")}.items():
    c = cell(p, s, g, m, t)
    pb["measured"][key] = {"measured_ms": float(c["measured_median_ms"]), "model_fullduplex_ms": float(c["model_median_ms"]),
                           "n": int(c["n"]), "measured_fail30": float(c["measured_fail30"]),
                           "measured_tls_bytes": int(float(c["measured_tls_bytes"])) if c["measured_tls_bytes"] else None}
for key, (p, s, g, m, t) in {"radio9k6_pq44_loss5": ("radio-9k6", "mldsa44", "X25519MLKEM768", "full", "stateless"),
                             "radio19k2_pq44_loss5": ("radio-19k2", "mldsa44", "X25519MLKEM768", "full", "stateless"),
                             "radio9k6_classical_loss5": ("radio-9k6", "ecdsa-p256", "x25519", "full", "stateless"),
                             "radio9k6_pq44_resumed_stateful_loss5": ("radio-9k6", "mldsa44", "X25519MLKEM768", "resumed", "stateful")}.items():
    c = cell(p, s, g, m, t, 0.05)
    pb["measured"][key] = {"measured_ms": float(c["measured_median_ms"]), "model_fullduplex_ms": float(c["model_median_ms"]),
                           "n": int(c["n"]), "measured_fail30": float(c["measured_fail30"]), "model_fail30": float(c["model_fail30"])}
# Spread and uncertainty. Per cell: min-max of the measured connections and a Wilson 95%
# interval for the measured 30 s failure share. Across cells: a percentile bootstrap 95%
# interval for the median measured/model ratio (10,000 resamples, fixed seed).
import math, random
def conn_times(profile, sig, group, mode, tickets, loss):
    lab = f"{profile}|loss{round(loss * 100)}|{tickets}"
    return sorted(r["t_first_poll_ms"] for r in raw if r.get("label") == lab and r["sig"] == sig and r["group"] == group and r["mode"] == mode and r["ok"])
def wilson(k, n, z=1.96):
    if n == 0: return [0.0, 1.0]
    ph = k / n; d = 1 + z * z / n; c = (ph + z * z / (2 * n)) / d; h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]
for key, v in pb["measured"].items():
    spec = {"radio9k6": "radio-9k6", "radio19k2": "radio-19k2", "ltem": "lte-m", "geo": "geo-vsat"}[key.split("_")[0]]
    loss = 0.05 if key.endswith("loss5") else 0.0
    sig = "ecdsa-p256" if ("classical" in key or "hybrid" in key) else ("mldsa65" if "pq65" in key else "mldsa44")
    group = "x25519" if "classical" in key else ("MLKEM768" if "purepq" in key else "X25519MLKEM768")
    mode = "resumed" if "resumed" in key else "full"; tickets = "stateful" if "stateful" in key else "stateless"
    ts = conn_times(spec, sig, group, mode, tickets, loss)
    if ts: v["measured_min_ms"], v["measured_max_ms"] = round(ts[0], 1), round(ts[-1], 1)
    v["measured_fail30_ci95"] = wilson(round(v["measured_fail30"] * v["n"]), v["n"])
rng = random.Random(20261213)  # nosec B311 - seeded bootstrap resampling, not cryptography
for name, rr in (("ratio_loss0", r0), ("ratio_loss1", r1), ("ratio_loss5", r5)):
    bs = sorted(st.median(rng.choices(rr, k=len(rr))) for _ in range(10000))
    pb[name]["median_ci95"] = [round(bs[249], 2), round(bs[9749], 2)]
pb["connections_per_cell"] = {"min": min(int(r["n"]) for r in rows), "max": max(int(r["n"]) for r in rows)}
stats_p = ROOT / "paper/stats.json"
stats = json.loads(stats_p.read_text()); stats["phaseB"] = pb
stats_p.write_text(json.dumps(stats, indent=1))

# Figure 5: measured vs modelled median time, log-log, by loss rate.
S1, S2, S4, INK, INK2, GRID = "#257de0", "#f47230", "#6a4ce2", "#1f1f1f", "#5f5f5f", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "figure.dpi": 200})
fig, ax = plt.subplots(figsize=(4.6, 4.0))
for loss, col, mk, lab in ((0.0, S1, "o", "No loss"), (0.01, S2, "s", "1% loss"), (0.05, S4, "^", "5% loss")):
    xs = [float(r["model_median_ms"]) / 1000 for r in rows if abs(float(r["loss"]) - loss) < 1e-9 and r["ratio_measured_to_model"]]
    ys = [float(r["measured_median_ms"]) / 1000 for r in rows if abs(float(r["loss"]) - loss) < 1e-9 and r["ratio_measured_to_model"]]
    ax.scatter(xs, ys, s=22, color=col, marker=mk, label=lab, edgecolor="white", linewidth=0.7, zorder=3)
lo, hi = 0.08, 60
ax.plot([lo, hi], [lo, hi], color=INK2, lw=1, ls="--", zorder=1); ax.text(hi * 0.55, hi * 0.8, "measured = model", fontsize=7, color=INK2, ha="right")
ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
ax.set_xlabel("Model, full duplex (s)"); ax.set_ylabel("Measured, Linux TCP over netem (s)")
ax.grid(True, which="major", color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.legend(frameon=False, fontsize=8, loc="upper left")
fig.tight_layout()
if not FINAL: fig.text(0.995, 0.005, "DRAFT - not verified", ha="right", va="bottom", fontsize=7, color="#b00020")
fig.savefig(ROOT / "paper/figures/fig5_phaseB_validation.png"); plt.close(fig)
print(json.dumps({k: v for k, v in pb.items() if k.startswith("ratio") or k in ("connections", "cells", "ok_connections")}, indent=1))
