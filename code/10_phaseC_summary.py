#!/usr/bin/env python3
"""Phase C summary: the real protocol stacks (OpenDNP3 DNP3/TLS, pymodbus Modbus/TLS) over real Linux
TCP shaped by tc netem, run with the Docker image of docs/RUN_ANYWHERE.md.

Reads  data/processed/phaseC_summary.csv (scada/summarize.py), data/raw/phaseC_*.jsonl (per-connection rows),
       scada/cells.txt, data/raw/ENVIRONMENT_phaseC.txt
Adds   paper/stats.json["phaseC"]   (run after 07_phaseB_summary.py, before 06_manuscript.js)
Writes paper/tables/table2_phaseC.csv, paper/figures/fig6_phaseC_stacks.png
"""
import csv, json, sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FINAL = "--final" in sys.argv
ROOT = Path(__file__).resolve().parents[1]
rows = list(csv.DictReader(open(ROOT / "data/processed/phaseC_summary.csv")))
env = (ROOT / "data/raw/ENVIRONMENT_phaseC.txt").read_text().strip().splitlines()
plan = [l.split() for l in open(ROOT / "scada/cells.txt") if l.strip()]
raw = [json.loads(l) for f in sorted((ROOT / "data/raw").glob("phaseC_*.jsonl")) if "loopback" not in f.name
       for l in open(f) if l.strip()]
raw = [r for r in raw if not r.get("cell")]
def first_polls(proto, profile, sig, group, loss):
    lab = f"{profile}|loss{loss:g}"
    return sorted((r["handshake_ms"] + r["integrity_ms"]) if proto == "dnp3" else r["first_poll_ms"] for r in raw
                  if r["proto"] == proto and r["label"].replace("loss1.0", "loss1") in (lab, f"{profile}|loss{loss}")
                  and r["sig"] == sig and r["group"] == group and r.get("ok"))
def q(xs, f):
    return round(xs[min(len(xs) - 1, int(f * (len(xs) - 1) + 0.5))], 2) if xs else None

PROFILES = ["microwave-licensed", "private-lte", "leo", "lte-cat1", "lte450", "lte-m", "geo-vsat", "radio-19k2", "radio-9k6"]
SHORT = {"microwave-licensed": "Microwave", "private-lte": "Private LTE", "leo": "LEO", "lte-cat1": "LTE Cat-1",
         "lte450": "LTE 450", "lte-m": "LTE-M", "geo-vsat": "GEO VSAT", "radio-19k2": "Radio 19.2k", "radio-9k6": "Radio 9.6k"}
CONFIGS = {"classical": ("ecdsa-p256", "x25519"), "hybrid_kex": ("ecdsa-p256", "X25519MLKEM768"),
           "pq44": ("mldsa44", "X25519MLKEM768"), "pure_pq44": ("mldsa44", "MLKEM768"),
           "pq65": ("mldsa65", "X25519MLKEM768"), "pure_pq65": ("mldsa65", "MLKEM768")}
LABEL = {"classical": "ECDSA + X25519", "hybrid_kex": "ECDSA + X25519MLKEM768", "pq44": "ML-DSA-44 + X25519MLKEM768",
         "pure_pq44": "ML-DSA-44 + ML-KEM-768", "pq65": "ML-DSA-65 + X25519MLKEM768", "pure_pq65": "ML-DSA-65 + ML-KEM-768"}

fnum = lambda v: float(v) if v not in ("", None) else None  # empty when every connection in a cell failed

def get(proto, profile, cfg, loss=0.0):
    s, g = CONFIGS[cfg]
    return next((r for r in rows if (r["proto"], r["profile"], r["sig"], r["group"]) == (proto, profile, s, g)
                 and abs(float(r["loss_pct"]) - loss) < 1e-9), None)

have = {(r["proto"], r["profile"], float(r["loss_pct"]), r["sig"], r["group"]) for r in rows}
missing = [" ".join(c[:5]) for c in plan if (c[0], c[1], float(c[2]), c[3], c[4]) not in have]
pc = {"environment": env, "cells": len(rows), "cells_planned": len(plan), "missing_cells": missing,
      "connections": sum(int(r["n"]) for r in rows), "failed": sum(int(r["failed"]) for r in rows),
      "connections_per_cell": {"min": min(int(r["n"]) for r in rows), "max": max(int(r["n"]) for r in rows)},
      "first_poll_max_ms": max(float(r["first_poll_ms_max"]) for r in rows if r["first_poll_ms_max"]),
      "loss0": {}, "loss": {}}
for proto in ("dnp3", "modbus"):
    pc["loss0"][proto] = {}
    for p in PROFILES:
        d = {}
        for cfg in CONFIGS:
            r = get(proto, p, cfg)
            if r:
                d[cfg] = {"first_poll_ms": float(r["first_poll_ms_median"]), "handshake_ms": float(r["handshake_ms_median"]),
                          "first_poll_max_ms": float(r["first_poll_ms_max"]), "bytes": int(float(r["netem_bytes_per_conn"])),
                          "slowdown": float(r["slowdown_vs_classical"] or 1), "n": int(r["n"]), "failed": int(r["failed"]),
                          "cpu_s_per_conn_master": round(float(r["cpu_s_master"]) / int(r["n"]), 3),
                          "cpu_s_per_conn_outstation": round(float(r["cpu_s_outstation"]) / int(r["n"]), 3),
                          "maxrss_kb_master": int(r["maxrss_kb_master"]), "maxrss_kb_outstation": int(r["maxrss_kb_outstation"])}
                fp = first_polls(proto, p, *CONFIGS[cfg], 0)
                d[cfg].update(p25_ms=q(fp, 0.25), p75_ms=q(fp, 0.75), over30s=sum(1 for x in fp if x > 30000))
        pc["loss0"][proto][p] = d
    pc["loss"][proto] = {}
    for p in PROFILES:
        for cfg in ("classical", "hybrid_kex", "pq44"):
            for loss in (1.0, 2.0, 5.0, 10.0):
                r = get(proto, p, cfg, loss)
                if r:
                    pc["loss"][proto].setdefault(p, {}).setdefault(cfg, {})[f"{loss:g}"] = {
                        "first_poll_ms": fnum(r["first_poll_ms_median"]), "first_poll_max_ms": fnum(r["first_poll_ms_max"]),
                        "n": int(r["n"]), "failed": int(r["failed"]),
                        "over30s": sum(1 for x in first_polls(proto, p, *CONFIGS[cfg], loss) if x > 30000)}
fast = [p for p in PROFILES if not p.startswith("radio")]
L0 = pc["loss0"]
pc["max_slowdown_fast"] = {pr: {cfg: max(L0[pr][p][cfg]["slowdown"] for p in fast) for cfg in ("hybrid_kex", "pq44", "pq65")} for pr in L0}
pc["max_added_ms_fast"] = {pr: {cfg: round(max(L0[pr][p][cfg]["first_poll_ms"] - L0[pr][p]["classical"]["first_poll_ms"] for p in fast), 1)
                                for cfg in ("hybrid_kex", "pq44", "pq65")} for pr in L0}
rss = [int(r[k]) for r in rows for k in ("maxrss_kb_master", "maxrss_kb_outstation") if r["proto"] == "dnp3"]
rssm = [int(r[k]) for r in rows for k in ("maxrss_kb_master", "maxrss_kb_outstation") if r["proto"] == "modbus"]
pc["raw_connections"] = len(raw)
pc["maxrss_kb_range"] = {"dnp3": [min(rss), max(rss)], "modbus": [min(rssm), max(rssm)]}

stats_p = ROOT / "paper/stats.json"
stats = json.loads(stats_p.read_text()); stats["phaseC"] = pc
stats_p.write_text(json.dumps(stats, indent=1))

# Table 2: loss-free median time to the first secured poll, both protocols, four configurations.
with open(ROOT / "paper/tables/table2_phaseC.csv", "w", newline="") as fh:
    w = csv.writer(fh, lineterminator="\n")
    w.writerow(["protocol", "profile"] + [f"{LABEL[c]} first poll ms (slowdown)" for c in ("classical", "hybrid_kex", "pq44", "pq65")] + ["pq44 bytes per connection"])
    for proto in ("dnp3", "modbus"):
        for p in PROFILES:
            d = L0[proto][p]
            w.writerow([proto, p] + [f'{d[c]["first_poll_ms"]} ({d[c]["slowdown"]})' for c in ("classical", "hybrid_kex", "pq44", "pq65")] + [d["pq44"]["bytes"]])

# Figure 6: loss-free median first-poll time per profile, DNP3 and Modbus panels, log scale.
S1, S2, S3, S4, INK2, GRID = "#257de0", "#f47230", "#00b894", "#6a4ce2", "#5f5f5f", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "figure.dpi": 200})
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), sharey=True)
series = (("classical", S1, "o"), ("hybrid_kex", S4, "s"), ("pq44", S2, "D"), ("pq65", S3, "^"))
for ax, proto, title in ((axes[0], "dnp3", "DNP3/TLS (OpenDNP3)"), (axes[1], "modbus", "Modbus/TLS (pymodbus)")):
    xs = range(len(PROFILES))
    for j, (cfg, col, mk) in enumerate(series):
        ys = [L0[proto][p][cfg]["first_poll_ms"] / 1000 for p in PROFILES]
        ax.scatter([x + (j - 1.5) * 0.13 for x in xs], ys, s=18, color=col, marker=mk, label=LABEL[cfg], edgecolor="white", linewidth=0.5, zorder=3)
    ax.set_yscale("log"); ax.set_xticks(list(xs)); ax.set_xticklabels([SHORT[p] for p in PROFILES], rotation=45, ha="right", fontsize=7.5)
    ax.set_title(title, fontsize=9); ax.grid(True, axis="y", which="major", color=GRID, lw=0.6); ax.set_axisbelow(True)
axes[0].set_ylabel("Median time to first secured poll (s)")
axes[0].legend(frameon=False, fontsize=7, loc="upper left")
fig.tight_layout()
if not FINAL: fig.text(0.995, 0.005, "DRAFT - not verified", ha="right", va="bottom", fontsize=7, color="#b00020")
fig.savefig(ROOT / "paper/figures/fig6_phaseC_stacks.png"); plt.close(fig)
print(json.dumps({k: pc[k] for k in ("cells", "cells_planned", "connections", "failed", "missing_cells", "max_slowdown_fast", "max_added_ms_fast")}, indent=1))
