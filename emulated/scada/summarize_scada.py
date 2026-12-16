#!/usr/bin/env python3
"""summarize_scada.py - results/scada/raw.jsonl -> summary.csv and summary.md. Standard library only.

Per connection: handshake_ms (TCP + full mutual TLS 1.3), first_data_ms (handshake + first poll:
DNP3 integrity poll, Modbus register read), poll_ms_median (later polls on the open session).
"""
import collections, csv, json, os, pathlib, random, statistics as st, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "scada"
ORDER = ["microwave_licensed", "private_lte", "lte_public", "lte450", "radio900_25k", "radio_12k5", "satellite_geo"]
G = {"ecdhe": "X25519", "p256": "ECDHE P-256", "hybrid": "X25519MLKEM768", "mlkem768": "ML-KEM-768"}
S = {"ecdsa-p256": "ECDSA P-256", "mldsa44": "ML-DSA-44", "mldsa65": "ML-DSA-65"}
GO, SO = list(G), list(S)


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100
    f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def boot_ratio(a, b, reps=2000, seed=7):
    if len(a) < 3 or len(b) < 3:
        return None, None
    rng = random.Random(seed)
    rs = sorted(st.median(rng.choices(a, k=len(a))) / st.median(rng.choices(b, k=len(b))) for _ in range(reps))
    return pct(rs, 2.5), pct(rs, 97.5)


def first_data(r):
    fp = r.get("integrity_ms") if r.get("proto") == "dnp3" else r.get("first_poll_ms")
    if r.get("handshake_ms") is None or fp is None:
        return None
    return r["handshake_ms"] + fp


def fmt(x, nd=0):
    return "-" if x is None else f"{x:,.{nd}f}"


def main():
    cells = collections.defaultdict(list)
    for l in open(RES / "raw.jsonl"):
        r = json.loads(l)
        run = r["run"] if r.get("variant", "default") == "default" else f"{r['run']}:{r['variant']}"
        cells[(run, r["profile"], float(r["loss_pct"]), r["proto"], r["group"], r["sig"])].append(r)
    rows = []
    for (run, p, loss, proto, g, s), rs in cells.items():
        ok = [r for r in rs if r.get("ok")]
        fd = [x for x in (first_data(r) for r in ok) if x is not None]
        hs = [r["handshake_ms"] for r in ok if r.get("handshake_ms") is not None]
        polls = [r["poll_ms_median"] for r in ok if r.get("poll_ms_median") is not None]
        flows = rs[0].get("wire_flows") or len(rs)
        n = len(rs)
        rows.append(dict(run=run, profile=p, loss_pct=loss, proto=proto, group=g, sig=s, n=n, ok=len(ok),
                         success_rate=round(len(ok) / n, 4),
                         first_data_10s=round(sum(1 for x in fd if x <= 10000) / n, 4),
                         first_data_30s=round(sum(1 for x in fd if x <= 30000) / n, 4),
                         handshake_ms_p50=pct(hs, 50), handshake_ms_p90=pct(hs, 90),
                         first_data_ms_p50=pct(fd, 50), first_data_ms_p90=pct(fd, 90),
                         poll_ms_p50=pct(polls, 50),
                         first_data_ms_p99=pct(fd, 99),
                         master_cpu_ms_per_conn=round(rs[0]["combo_master_cpu_s"] * 1000 / n, 2) if rs[0].get("combo_master_cpu_s") is not None else None,
                         rtu_cpu_ms_per_conn=round(rs[0]["combo_rtu_cpu_s"] * 1000 / n, 2) if rs[0].get("combo_rtu_cpu_s") is not None else None,
                         master_maxrss_kb=rs[0].get("combo_master_maxrss_kb"), rtu_maxrss_kb=rs[0].get("combo_rtu_maxrss_kb"),
                         kb_per_conn=round((rs[0].get("wire_c2s_bytes", 0) + rs[0].get("wire_s2c_bytes", 0)) / max(flows, 1) / 1024, 2),
                         errors="; ".join(sorted({str(r.get("error", "")) for r in rs if not r.get("ok")}))[:120],
                         _fd=fd))
    rows.sort(key=lambda r: (r["run"].split(":")[0] != "nominal", r["run"], ORDER.index(r["profile"]) if r["profile"] in ORDER else 99,
                             r["loss_pct"], r["proto"], GO.index(r["group"]), SO.index(r["sig"])))
    idx = {(r["run"], r["profile"], r["loss_pct"], r["proto"], r["group"], r["sig"]): r for r in rows}
    ratios = []
    for r in rows:
        b = idx.get((r["run"], r["profile"], r["loss_pct"], r["proto"], "ecdhe", "ecdsa-p256"))
        r["slowdown_first_data"] = r["ci_lo"] = r["ci_hi"] = None
        if b and b["_fd"] and r["_fd"] and b is not r:
            r["slowdown_first_data"] = round(st.median(r["_fd"]) / st.median(b["_fd"]), 4)
            lo, hi = boot_ratio(r["_fd"], b["_fd"])
            r["ci_lo"], r["ci_hi"] = (round(lo, 4), round(hi, 4)) if lo else (None, None)
    with open(RES / "summary.csv", "w", newline="") as fh:
        keys = [k for k in rows[0] if not k.startswith("_")]
        w = csv.DictWriter(fh, fieldnames=keys); w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items() if not k.startswith("_")})

    def ratio_cell(r):
        if r["slowdown_first_data"] is None:
            return "1.00 (base)" if (r["group"], r["sig"]) == ("ecdhe", "ecdsa-p256") else "-"
        lo, hi = r["ci_lo"], r["ci_hi"]
        if lo is not None and lo <= 1.0 <= hi:
            return f"~1 (n.s.)"
        return f"{r['slowdown_first_data']:.2f}x"

    md = ["# DNP3/TLS and Modbus/TLS over the link profiles", "",
          "Generated by `scada/summarize_scada.py` from `raw.jsonl`. Every connection is a new TCP connection with a "
          "full mutual TLS 1.3 handshake (no resumption), then a first poll (DNP3 integrity poll / Modbus read of 10 "
          "registers), more polls and one control (DNP3 CROB / Modbus write).", "",
          "*first data* = handshake + first poll, the delay before the master sees the RTU's data. "
          "*slowdown* = ratio of medians against X25519 + ECDSA P-256 for the same protocol and link; "
          "**~1 (n.s.)** = its 95 % bootstrap interval includes 1.00. KB/conn = IP bytes on the link per connection, "
          "both directions, including TCP/IP headers, retransmissions and the polls. Process CPU and peak RSS of the "
          "master and RTU (whole process, including start-up, on the cloud VM, not a Raspberry Pi) are in `summary.csv`.", ""]
    md += ["## 1. Nominal loss: all combinations", ""]
    for p in ORDER:
        pr = [r for r in rows if r["profile"] == p and r["run"] == "nominal"]
        if not pr:
            continue
        md += [f"### {p} (loss {pr[0]['loss_pct']:g} %)", "",
               "| protocol | key exchange | certificate | ok | handshake ms | first data ms | slowdown | poll ms | KB/conn |",
               "|---|---|---|---:|---:|---:|---:|---:|---:|"]
        for r in pr:
            md.append(f"| {r['proto']} | {G[r['group']]} | {S[r['sig']]} | {r['ok']}/{r['n']} | {fmt(r['handshake_ms_p50'])} | "
                      f"{fmt(r['first_data_ms_p50'])} | {ratio_cell(r)} | {fmt(r['poll_ms_p50'], 1)} | {r['kb_per_conn']:.1f} |")
        md.append("")
    sweep = [r for r in rows if r["run"] == "sweep"]
    if sweep:
        losses = sorted({r["loss_pct"] for r in sweep})
        combos = sorted({(r["group"], r["sig"]) for r in sweep}, key=lambda c: (GO.index(c[0]), SO.index(c[1])))
        md += ["## 2. Loss sweep: share of connections that delivered first data within 10 s / at all", "",
               "Loss is independent per packet, both directions. 'at all' = within the per-request timeout "
               "(60 s, 120 s on the 64 kbps radio and GEO, 180 s on the 12.5 kHz radio) and every poll and the control "
               "also succeeded.", ""]
        for p in ORDER:
            for proto in ("dnp3", "modbus"):
                if not any(r["profile"] == p and r["proto"] == proto for r in sweep):
                    continue
                md += [f"**{p}, {proto}**", "", "| key exchange + certificate | " + " | ".join(f"{l:g} %" for l in losses) + " |",
                       "|---|" + "---:|" * len(losses)]
                for g, s in combos:
                    cs = []
                    for l in losses:
                        r = idx.get(("sweep", p, l, proto, g, s))
                        cs.append(f"{r['first_data_10s']:.0%} / {r['success_rate']:.0%}" if r else "-")
                    md.append(f"| {G[g]} + {S[s]} | " + " | ".join(cs) + " |")
                md.append("")
        md += ["### First data under loss: median (90th percentile), ms", ""]
        for p in ORDER:
            for proto in ("dnp3", "modbus"):
                if not any(r["profile"] == p and r["proto"] == proto for r in sweep):
                    continue
                md += [f"**{p}, {proto}**", "", "| key exchange + certificate | " + " | ".join(f"{l:g} %" for l in losses) + " |",
                       "|---|" + "---:|" * len(losses)]
                for g, s in combos:
                    cs = []
                    for l in losses:
                        r = idx.get(("sweep", p, l, proto, g, s))
                        cs.append(f"{fmt(r['first_data_ms_p50'])} ({fmt(r['first_data_ms_p90'])})" if r else "-")
                    md.append(f"| {G[g]} + {S[s]} | " + " | ".join(cs) + " |")
                md.append("")
    tuned = [r for r in rows if r["run"].endswith(":dnp3_tuned")]
    if tuned:
        md += ["## 3. DNP3 with default vs raised application confirm timeouts", "",
               "OpenDNP3's outstation waits 5 s (default) for the master's application-layer confirm of a solicited or "
               "unsolicited response. On the narrowband radios a large ML-DSA client flight can hold the channel longer "
               "than that, the outstation's unsolicited start-up response and the integrity poll response collide, and "
               "the integrity poll fails although TLS is up. *tuned* = confirm timeouts raised to 60 s, as narrowband "
               "deployments usually configure. Cell: connections that succeeded, default -> tuned, and median first "
               "data (ms) default -> tuned.", "",
               "| profile | run | loss % | key exchange + certificate | succeeded | first data ms |",
               "|---|---|---:|---|---:|---:|"]
        for t in tuned:
            base = t["run"].split(":")[0]
            d = idx.get((base, t["profile"], t["loss_pct"], t["proto"], t["group"], t["sig"]))
            if not d:
                continue
            md.append(f"| {t['profile']} | {base} | {t['loss_pct']:g} | {G[t['group']]} + {S[t['sig']]} | "
                      f"{d['ok']}/{d['n']} -> {t['ok']}/{t['n']} | {fmt(d['first_data_ms_p50'])} -> {fmt(t['first_data_ms_p50'])} |")
        md.append("")
    (RES / "summary.md").write_text("\n".join(md) + "\n")
    print(f"wrote {RES}/summary.csv and summary.md ({len(rows)} cells, {sum(r['n'] for r in rows)} connections)")


if __name__ == "__main__":
    main()
