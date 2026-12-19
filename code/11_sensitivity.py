#!/usr/bin/env python3
"""Sensitivity analyses requested in review: TCP model variants, timeout thresholds, and the
half-duplex / bursty-loss emulation over real Linux TCP.

Reads  data/processed/scenarios.txt, code/link_profiles.csv, bin/linksim,
       data/raw/phaseB_*.jsonl (netem), data/raw/emu_*.jsonl (user-space emulator),
       data/raw/phaseC_*.jsonl (real DNP3 / Modbus stacks)
Writes data/processed/model_sensitivity.csv, data/processed/timeout_sensitivity.csv,
       data/processed/emulation_summary.csv, paper/tables/table5_sensitivity.csv,
       paper/figures/fig7_timeout_sensitivity.png, paper/stats.json["sens"]
Run after 10_phaseC_summary.py and before 06_manuscript.js. Deterministic: the model is seeded,
the bootstrap uses a fixed seed.
"""
import csv, json, math, os, random, statistics as st, subprocess, sys, tempfile  # nosec B404
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

FINAL = "--final" in sys.argv
ROOT = Path(__file__).resolve().parents[1]
RUNS = int(os.environ.get("SENS_RUNS", "2000"))
TIMEOUTS = [10, 20, 30, 45, 60]
LOSSES = [0.0, 0.01, 0.02, 0.05, 0.10]
SCEN = {"classical": "ecdsa-p256|x25519|full|stateless|mtls1|dnp3",
        "hybrid": "ecdsa-p256|X25519MLKEM768|full|stateless|mtls1|dnp3",
        "pq44": "mldsa44|X25519MLKEM768|full|stateless|mtls1|dnp3",
        "pq65": "mldsa65|X25519MLKEM768|full|stateless|mtls1|dnp3",
        "pq44_resumed_stateful": "mldsa44|X25519MLKEM768|resumed|stateful|mtls1|dnp3"}
CFG_OF = {("ecdsa-p256", "x25519"): "classical", ("ecdsa-p256", "X25519MLKEM768"): "hybrid",
          ("mldsa44", "X25519MLKEM768"): "pq44", ("mldsa65", "X25519MLKEM768"): "pq65"}
# Model variants. "base" is the published model (half duplex for the radios).
VARIANTS = {
    "base": {},
    "sack": {"LS_SACK": "1"},
    "burst3": {"LS_GE_BURST": "3"},
    "noairloss": {"LS_AIRLOSS": "0"},
    "sack_noairloss": {"LS_SACK": "1", "LS_AIRLOSS": "0"},
    "turnaround20": {"LS_PKT_OVH_MS": "20"},
    "iw4": {"LS_IW": "4"},
    "rtomin1s": {"LS_RTOMIN": "1000"},
}


def wilson(k, n, z=1.96):
    if n == 0:
        return [0.0, 1.0]
    ph = k / n; d = 1 + z * z / n; c = (ph + z * z / (2 * n)) / d
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def run_model(env, profiles_csv, scen_file):
    e = dict(os.environ, LS_DUMP="1", **env)
    out = subprocess.run([str(ROOT / "bin/linksim"), scen_file, profiles_csv, ",".join(map(str, LOSSES)), str(RUNS), "1"],  # nosec B603
                         env=e, check=True, capture_output=True, text=True).stdout
    res = defaultdict(list)
    for r in csv.DictReader(out.splitlines()):
        t = float(r["t_ms"])
        res[(r["scenario"], r["profile"], round(float(r["loss"]), 4))].append(math.inf if t < 0 else t)
    return res


# ---- 1. model variants -------------------------------------------------------------------
tmp = Path(tempfile.mkdtemp())
scen_lines = [l for l in (ROOT / "data/processed/scenarios.txt").read_text().splitlines() if l.split(" ")[0] in SCEN.values()]
(tmp / "scen.txt").write_text("\n".join(scen_lines) + "\n")
prof_rows = list(csv.reader(open(ROOT / "code/link_profiles.csv")))
radios = [r for r in prof_rows[1:] if r[0] in ("radio-9k6", "radio-19k2")]
with open(tmp / "prof.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow(prof_rows[0][:7])
    for r in radios:
        w.writerow(r[:7])                                  # half duplex, as published
        w.writerow([r[0] + "-fd"] + r[1:6] + ["0"])        # the same radio in full duplex
model = {v: run_model(env, str(tmp / "prof.csv"), str(tmp / "scen.txt")) for v, env in VARIANTS.items()}
inv = {v: k for k, v in SCEN.items()}
rows = []
for v, res in model.items():
    for (sid, prof, loss), ts in sorted(res.items()):
        n = len(ts); fin = sorted(t for t in ts if math.isfinite(t))
        row = {"variant": v, "config": inv[sid], "profile": prof, "loss": loss, "runs": n,
               "median_s": round(sorted(ts)[n // 2] / 1000, 2) if math.isfinite(sorted(ts)[n // 2]) else "",
               "p95_s": round(sorted(ts)[int(0.95 * (n - 1))] / 1000, 2) if math.isfinite(sorted(ts)[int(0.95 * (n - 1))]) else ""}
        for T in TIMEOUTS:
            k = sum(1 for t in ts if not t <= T * 1000)
            row[f"fail{T}"] = round(k / n, 4); lo, hi = wilson(k, n); row[f"fail{T}_lo"], row[f"fail{T}_hi"] = lo, hi
        rows.append(row)
with open(ROOT / "data/processed/model_sensitivity.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
M = {(r["variant"], r["config"], r["profile"], r["loss"]): r for r in rows}

# ---- 2. measured connections: netem (Phase B), emulator, real stacks (Phase C) ------------
def load(pattern):
    return [json.loads(l) for f in sorted((ROOT / "data/raw").glob(pattern)) for l in open(f)]
pb = [r for r in load("phaseB_*.jsonl") if r["mode"] == "full" and r["label"].endswith("|stateless")]
emu = load("emu_*.jsonl")
pc = load("phaseC_desktop-*.jsonl") + load("phaseC_redo_*.jsonl")


def t_or_inf(r, key="t_first_poll_ms"):
    return r[key] if r.get("ok") and r.get(key, -1) > 0 else math.inf


meas = defaultdict(list)   # (source, config, profile, loss_pct, variant) -> times
for r in pb:
    prof, loss, _ = r["label"].split("|")
    c = CFG_OF.get((r["sig"], r["group"]))
    if c and prof.startswith("radio"):
        meas[("netem", c, prof, int(loss[4:]), "full")].append(t_or_inf(r))
for r in emu:
    parts = r["label"].split("|")
    prof, loss, dup = parts[:3]
    c = CFG_OF.get((r["sig"], r["group"]))
    var = "|".join([dup[4:]] + parts[3:])            # duplex|burst|turn|air|cc[|sysctl]
    meas[("emu", c, prof, int(loss[4:]), var)].append(t_or_inf(r))
for r in pc:
    if "cell" in r or r.get("proto") != "dnp3" or "i" not in r:
        continue
    prof, loss = r["label"].split("|")
    c = CFG_OF.get((r.get("sig"), r.get("group")))
    if c and prof.startswith("radio"):
        ok = r.get("ok") and r.get("integrity_ms", -1) > 0
        meas[("phaseC", c, prof, int(loss[4:]), "full")].append(r["handshake_ms"] + r["integrity_ms"] if ok else math.inf)

erows = []
for (src, c, prof, loss, var), ts in sorted(meas.items(), key=lambda kv: tuple(str(x) for x in kv[0])):
    if not ts:
        continue
    n = len(ts); s = sorted(ts); med = st.median(s)
    row = {"source": src, "config": c, "profile": prof, "loss_pct": loss, "variant": var, "n": n,
           "median_s": round(med / 1000, 2) if math.isfinite(med) else "",
           "min_s": round(s[0] / 1000, 2) if math.isfinite(s[0]) else "",
           "max_s": round(s[-1] / 1000, 2) if math.isfinite(s[-1]) else "",
           "not_finished": sum(1 for t in ts if not math.isfinite(t))}
    for T in TIMEOUTS:
        k = sum(1 for t in ts if not t <= T * 1000)
        row[f"fail{T}"] = round(k / n, 3); row[f"fail{T}_lo"], row[f"fail{T}_hi"] = wilson(k, n)
    erows.append(row)
with open(ROOT / "data/processed/timeout_sensitivity.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(erows[0])); w.writeheader(); w.writerows(erows)
E = {(r["source"], r["config"], r["profile"], r["loss_pct"], r["variant"]): r for r in erows}

# ---- 3. effect sizes: ratio of medians with a bootstrap 95% interval ---------------------
rng = random.Random(20261219)  # nosec B311 - seeded bootstrap resampling, not cryptography


def ratio_ci(a, b, B=4000):
    a = [x for x in a if math.isfinite(x)]; b = [x for x in b if math.isfinite(x)]
    if len(a) < 3 or len(b) < 3:
        return None
    rs = sorted(st.median(rng.choices(a, k=len(a))) / st.median(rng.choices(b, k=len(b))) for _ in range(B))
    return {"ratio": round(st.median(a) / st.median(b), 2), "ci95": [round(rs[int(0.025 * B)], 2), round(rs[int(0.975 * B) - 1], 2)]}


eff = {}
for prof in ("radio-9k6", "radio-19k2"):
    for loss in (0, 1, 2, 5):
        base = meas.get(("emu", "classical", prof, loss, "half|burst1|turn0|air1|cubic"), [])
        for c in ("hybrid", "pq44", "pq65"):
            x = ratio_ci(meas.get(("emu", c, prof, loss, "half|burst1|turn0|air1|cubic"), []), base)
            if x:
                eff[f"{c}_vs_classical|{prof}|{loss}"] = x

# ---- 4. stats for the manuscript ---------------------------------------------------------
def m(v, c, p, loss):
    return M.get((v, c, p, round(loss, 4)))


def e(c, p, loss, var="half|burst1|turn0|air1|cubic", src="emu"):
    return E.get((src, c, p, loss, var))


hd0 = {}
for prof in ("radio-9k6", "radio-19k2"):
    for c in ("classical", "hybrid", "pq44", "pq65"):
        r = E.get(("emu", c, prof, 0, "half|burst1|turn0|air1|cubic")); mm = m("base", c, prof, 0.0)
        if r and mm and r["median_s"] != "":
            hd0[f"{c}|{prof}"] = round(r["median_s"] / mm["median_s"], 3)
env_emu = (ROOT / "data/raw/ENVIRONMENT_emu.txt").read_text().strip().splitlines() if (ROOT / "data/raw/ENVIRONMENT_emu.txt").exists() else []
nf = {"bursty": sum(r["not_finished"] for r in erows if r["source"] == "emu" and "|burst3|" in r["variant"]),
      "independent": sum(r["not_finished"] for r in erows if r["source"] == "emu" and "|burst1|" in r["variant"])}
sens = {"environment": env_emu, "runs": RUNS, "hd_ratio_loss0": hd0, "emu_not_finished": nf, "timeouts": TIMEOUTS, "variants": list(VARIANTS), "effects": eff,
        "emu_connections": len(emu), "emu_jobs": len({(r["label"], r["sig"], r["group"]) for r in emu}),
        "emu_ok": sum(1 for r in emu if r.get("ok")), "model": {}, "measured": {}}
for v in VARIANTS:
    for c in SCEN:
        for p in ("radio-9k6", "radio-19k2", "radio-9k6-fd", "radio-19k2-fd"):
            for loss in LOSSES:
                r = m(v, c, p, loss)
                if r:
                    sens["model"][f"{v}|{c}|{p}|{loss}"] = {k: r[k] for k in r if k.startswith("fail") or k in ("median_s", "p95_s")}
for r in erows:
    sens["measured"][f"{r['source']}|{r['config']}|{r['profile']}|{r['loss_pct']}|{r['variant']}"] = {
        k: r[k] for k in r if k.startswith("fail") or k in ("n", "median_s", "min_s", "max_s", "not_finished")}
stats_p = ROOT / "paper/stats.json"
S = json.loads(stats_p.read_text()); S["sens"] = sens
stats_p.write_text(json.dumps(S, indent=1) + "\n")

# ---- 5. table and figure -----------------------------------------------------------------
(ROOT / "paper/tables").mkdir(exist_ok=True)
with open(ROOT / "paper/tables/table5_sensitivity.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["profile", "loss", "variant", "classical fail30", "pq44 median s", "pq44 fail20", "pq44 fail30", "pq44 fail45", "pq44 fail60", "pq65 fail30"])
    for p in ("radio-9k6", "radio-19k2"):
        for loss in (0.01, 0.05):
            for v in VARIANTS:
                a, b, c = m(v, "classical", p, loss), m(v, "pq44", p, loss), m(v, "pq65", p, loss)
                w.writerow([p, loss, v, a["fail30"], b["median_s"], b["fail20"], b["fail30"], b["fail45"], b["fail60"], c["fail30"]])

fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.6), sharey=True)
SERIES = (("Model, half duplex", ("model", "base", "radio-9k6"), "-", "o", "#1f77b4"),
          ("Model, full duplex", ("model", "base", "radio-9k6-fd"), "--", "o", "#ff7f0e"),
          ("Emulator, half duplex (real TCP)", ("emu", "half|burst1|turn0|air1|cubic"), "-", "s", "#2ca02c"),
          ("Emulator, half duplex, bursts of 3", ("emu", "half|burst3|turn0|air1|cubic"), "-", "D", "#d62728"),
          ("netem, full duplex (real TCP)", ("netem", "full"), "-", "^", "#9467bd"))
for ax, loss in zip(axes, (1, 5)):
    for lab, key, ls, mk, col in SERIES:
        r = m(key[1], "pq44", key[2], loss / 100) if key[0] == "model" else E.get((key[0], "pq44", "radio-9k6", loss, key[1]))
        if not r:
            continue
        ax.plot(TIMEOUTS, [r[f"fail{T}"] * 100 for T in TIMEOUTS], ls=ls, marker=mk, color=col, label=lab, ms=4, lw=1.2)
    ax.set_title(f"9.6 kbps radio, ML-DSA-44, {loss}% loss", fontsize=9)
    ax.set_xlabel("Timeout (s)"); ax.set_xticks(TIMEOUTS); ax.grid(alpha=0.3)
axes[0].set_ylabel("Connections not finished (%)")
hs = {l: h for a in axes for h, l in zip(*a.get_legend_handles_labels())}
fig.legend(list(hs.values()), list(hs.keys()), loc="lower center", ncol=3, fontsize=7, frameon=False)
fig.tight_layout(rect=(0, 0.13, 1, 1))
if not FINAL:
    fig.text(0.995, 0.005, "DRAFT - not verified", ha="right", va="bottom", fontsize=7, color="#b00020")
fig.savefig(ROOT / "paper/figures/fig7_timeout_sensitivity.png", dpi=300)
print(f"model rows {len(rows)}, measured rows {len(erows)}, emulator connections {len(emu)}")
