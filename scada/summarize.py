#!/usr/bin/env python3
"""Summarize Phase C rows (real OpenDNP3 / pymodbus over post-quantum TLS).

Usage: python3 scada/summarize.py data/raw/phaseC_*.jsonl   [--out data/processed/phaseC_summary.csv]
Per cell (proto, profile, loss, sig, group): connections, failures (Wilson 95% interval), median
TLS handshake time, median time to the first secured poll response (DNP3: handshake + integrity
poll; Modbus: handshake + first FC03), bytes netem carried, CPU and peak RSS of each end, and the
slowdown of the median first poll against the classical ECDSA + X25519 cell of the same protocol,
profile and loss.
"""
import argparse, csv, json, math, statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--out", default=str(ROOT / "data/processed/phaseC_summary.csv"))
a = ap.parse_args()


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - h), min(1.0, c + h))


conns, cells, out_cells = defaultdict(list), {}, {}
for f in a.files:
    for line in open(f):
        r = json.loads(line)
        prof, loss = r["label"].split("|")
        key = (r["proto"], prof, float(loss.replace("loss", "")), r["sig"], r["group"])
        if r.get("outstation_cell"):    # scada/run_cell_remote.sh: the RTU host's own CPU / memory line
            out_cells[key] = r
        else:
            (cells.__setitem__(key, r) if r.get("cell") else conns[key].append(r))

med = lambda xs: round(st.median(xs), 2) if xs else ""
rows = []
for key in sorted(conns):
    rs = conns[key]; ok = [r for r in rs if r.get("ok")]
    first = [r["handshake_ms"] + r["integrity_ms"] if r["proto"] == "dnp3" else r["first_poll_ms"] for r in ok]
    c = dict(cells.get(key, {})); lo, hi = wilson(len(rs) - len(ok), len(rs))
    if key in out_cells:
        c["cpu_s_outstation"] = out_cells[key].get("cpu_s_outstation")
        c["maxrss_kb_outstation"] = out_cells[key].get("maxrss_kb_outstation")
    nb = (c.get("netem_bytes_fwd") or 0) + (c.get("netem_bytes_rev") or 0)
    rows.append(dict(proto=key[0], profile=key[1], loss_pct=key[2], sig=key[3], group=key[4], n=len(rs),
                     failed=len(rs) - len(ok), fail_lo=round(lo, 3), fail_hi=round(hi, 3),
                     handshake_ms_median=med([r["handshake_ms"] for r in ok]), first_poll_ms_median=med(first),
                     first_poll_ms_max=round(max(first), 2) if first else "",
                     netem_bytes_per_conn=round(nb / len(rs)) if nb and rs else "",
                     cpu_s_master=c.get("cpu_s_master", ""), maxrss_kb_master=c.get("maxrss_kb_master", ""),
                     cpu_s_outstation=c.get("cpu_s_outstation", ""), maxrss_kb_outstation=c.get("maxrss_kb_outstation", "")))
base = {(r["proto"], r["profile"], r["loss_pct"]): r["first_poll_ms_median"] for r in rows
        if r["sig"] == "ecdsa-p256" and r["group"] == "x25519"}
for r in rows:
    b = base.get((r["proto"], r["profile"], r["loss_pct"]))
    r["slowdown_vs_classical"] = round(r["first_poll_ms_median"] / b, 2) if b and r["first_poll_ms_median"] != "" else ""
Path(a.out).parent.mkdir(parents=True, exist_ok=True)
with open(a.out, "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
tot = sum(r["n"] for r in rows); bad = sum(r["failed"] for r in rows)
print(f"{len(rows)} cells, {tot} connections, {bad} failed -> {a.out}")
