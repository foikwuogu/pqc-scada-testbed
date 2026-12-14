#!/usr/bin/env python3
"""Compare Phase B measurements (real kernel TCP over tc netem) with the Phase A link model.

Usage: python3 phaseB/compare.py data/raw/phaseB_*.jsonl
Writes data/processed/phaseB_vs_model.csv and prints a summary.

The model is re-run for the exact profile and loss rate of each measurement cell, with the
half_duplex flag forced to 0 (netem cannot emulate a half-duplex radio).
"""
import csv, json, statistics as st, subprocess, sys, tempfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
files = sys.argv[1:] or sorted(str(p) for p in (ROOT / "data/raw").glob("phaseB_*.jsonl"))
if not files: sys.exit("no Phase B files found in data/raw/")
cells = defaultdict(list)
for f in files:
    for line in open(f):
        r = json.loads(line); prof, loss, tk = r["label"].split("|")
        cells[(r["sig"], r["group"], r["mode"], tk, prof, float(loss.replace("loss", "")) / 100)].append(r)

scen = {l.split()[0]: l.strip() for l in open(ROOT / "data/processed/scenarios.txt") if l.strip()}
profiles = list(csv.DictReader(open(ROOT / "code/link_profiles.csv")))
with tempfile.TemporaryDirectory() as td:
    pf = Path(td) / "p.csv"
    with open(pf, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=profiles[0].keys()); w.writeheader()
        for p in profiles: w.writerow({**p, "half_duplex": "0"})
    rows = []
    for (sig, grp, mode, tk, prof, loss), rs in sorted(cells.items()):
        sid = f"{sig}|{grp}|{mode}|{tk}|mtls1|dnp3"
        if sid not in scen: continue
        sf = Path(td) / "s.txt"; sf.write_text(scen[sid] + "\n")
        out = subprocess.run([str(ROOT / "bin/linksim"), str(sf), str(pf), f"{loss}", "2000", "1"], capture_output=True, text=True, check=True).stdout
        m = next(r for r in csv.DictReader(out.splitlines()) if r["profile"] == prof)
        ok = [r["t_first_poll_ms"] for r in rs if r["ok"]]
        in30 = [t for t in ok if t <= 30000]           # runs use a long client timeout; 30 s is applied here
        meas_med = st.median(ok) if ok else float("nan")
        rows.append(dict(sig=sig, group=grp, mode=mode, tickets=tk, profile=prof, loss=loss, n=len(rs),
                         measured_median_ms=round(meas_med, 1), model_median_ms=float(m["median_ms"]),
                         ratio_measured_to_model=round(meas_med / float(m["median_ms"]), 2) if ok and float(m["median_ms"]) > 0 else "",
                         measured_fail30=round(1 - len(in30) / len(rs), 3), model_fail30=float(m["fail30"]),
                         measured_tls_bytes=round(st.median(r["tls_tx"] + r["tls_rx"] for r in rs if r["ok"])) if ok else ""))
out = ROOT / "data/processed/phaseB_vs_model.csv"
with open(out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
ratios = [r["ratio_measured_to_model"] for r in rows if r["ratio_measured_to_model"] != ""]
print(f"{len(rows)} cells compared -> {out}")
if ratios: print(f"measured/model median ratio: median {st.median(ratios):.2f}, range {min(ratios):.2f}-{max(ratios):.2f}")
