#!/usr/bin/env python3
"""Build dashboard/index.html: one self-contained page (no network, no libraries) from the
emulated-link run in emulated/results/ and the Phase C netem run (data/processed/phaseC_summary.csv,
data/raw/phaseC_*.jsonl). Run from anywhere:  python3 dashboard/build.py"""
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE.parent / "emulated" / "results"
FIG = RES / "figures" / "data"
DATA = HERE.parent / "data"
KEM = {"x25519": "x25519", "X25519MLKEM768": "x25519mlkem768", "MLKEM768": "mlkem768"}
TABLES = ["ttfr_ratio_heatmap", "ttfr_by_link", "loss_completion", "scada_handshake", "scada_loss",
          "mitigations", "bytes_breakdown"]


def read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def kpis():
    hs = read(RES / "handshake" / "summary.csv")
    sc = read(RES / "scada" / "summary.csv")
    heat = read(FIG / "ttfr_ratio_heatmap.csv")
    sig = [r for r in heat if r["significant"] == "1"]
    worst = max(sig, key=lambda r: float(r["ratio"]))
    hybrid = next(r for r in heat if r["profile"] == "radio_12k5" and r["kem"] == "x25519mlkem768"
                  and r["cert"] == "ecdsa-p256")
    meta = [json.loads(line) for line in open(RES / "handshake" / "run_meta.jsonl") if line.strip()]
    start = min(m.get("started_utc", "9999") for m in meta)[:10]
    return {
        "handshakes": sum(int(r["n"]) for r in hs),
        "handshakes_ok": round(sum(int(r["n"]) * float(r["success_rate"]) for r in hs)),
        "scada": sum(int(r["n"]) for r in sc),
        "scada_ok": sum(int(r["ok"]) for r in sc),
        "worst": {k: worst[k] for k in ("profile", "kem", "cert")} | {"ratio": float(worst["ratio"])},
        "hybrid_radio": {"profile": "radio_12k5", "ratio": float(hybrid["ratio"])},
        "run_date": start,
    }


def phasec():
    """Phase C cells in the dot-chart shape: profile keys prefixed pc_, quartiles from the raw rows."""
    summ = DATA / "processed" / "phaseC_summary.csv"
    if not summ.exists():
        return [], {}
    times = {}
    for f in sorted((DATA / "raw").glob("phaseC_*.jsonl")):
        if "loopback" in f.name:
            continue
        for line in open(f):
            r = json.loads(line) if line.strip() else {}
            if not r or r.get("cell") or not r.get("ok"):
                continue
            prof, loss = r["label"].split("|")
            t = r["handshake_ms"] + r["integrity_ms"] if r["proto"] == "dnp3" else r["first_poll_ms"]
            times.setdefault((r["proto"], prof, float(loss[4:]), r["sig"], r["group"]), []).append(t)
    q = lambda xs, f: round(sorted(xs)[min(len(xs) - 1, int(f * (len(xs) - 1) + 0.5))], 2) if xs else ""
    out = []
    for r in read(summ):
        ts = times.get((r["proto"], r["profile"], float(r["loss_pct"]), r["sig"], r["group"]), [])
        out.append({"proto": r["proto"], "profile": "pc_" + r["profile"], "loss_pct": float(r["loss_pct"]),
                    "kem": KEM[r["group"]], "cert": r["sig"], "n": int(r["n"]), "n_ok": int(r["n"]) - int(r["failed"]),
                    "median_ms": float(r["first_poll_ms_median"]), "p25_ms": q(ts, 0.25), "p75_ms": q(ts, 0.75),
                    "max_ms": float(r["first_poll_ms_max"]), "slowdown": float(r["slowdown_vs_classical"] or 1)})
    k = {"cells": len(out), "connections": sum(r["n"] for r in out), "failed": sum(r["n"] - r["n_ok"] for r in out)}
    return out, k


def main():
    data = {t: read(FIG / f"{t}.csv") for t in TABLES}
    data["kpis"] = kpis()
    data["phasec"], data["kpis"]["phasec"] = phasec()
    page = (HERE / "template.html").read_text()
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    for key, val in (("/*STYLE*/", (HERE / "style.css").read_text()),
                     ("/*BODY*/", (HERE / "body.html").read_text()),
                     ("/*CHARTS*/", (HERE / "charts.js").read_text()),
                     ("/*APP*/", (HERE / "app.js").read_text()),
                     ("/*DATA*/", blob)):
        assert key in page, key
        page = page.replace(key, val, 1)
    out = HERE / "index.html"
    out.write_text(page)
    k = data["kpis"]
    print(f"wrote {out} ({out.stat().st_size // 1024} KB): {k['handshakes']:,} handshakes, {k['scada']:,} SCADA connections")


if __name__ == "__main__":
    main()
