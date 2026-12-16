#!/usr/bin/env python3
"""
summarize.py - turn results/raw.csv into results/summary.csv and results/summary.md.

summary.csv: one row per (run, profile, loss, kem, cert) with success rate,
handshake-time percentiles, time to first response, CPU, heap, and bytes.
summary.md: the headline tables. Standard library only.

Slowdown ratios carry a 95 % bootstrap confidence interval (ratio of medians,
2,000 resamples). A ratio whose interval includes 1.00 is not distinguishable
from the baseline and is printed as "~1 (n.s.)".
"""
import csv
import json
import random
import os
import statistics as st
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "results", "handshake")
KEMS = ["x25519", "p256", "x25519mlkem768", "mlkem768"]
CERTS = ["ecdsa-p256", "mldsa44", "mldsa65"]
KEM_LBL = {"x25519": "X25519", "p256": "ECDHE P-256", "x25519mlkem768": "X25519MLKEM768", "mlkem768": "ML-KEM-768"}
CERT_LBL = {"ecdsa-p256": "ECDSA P-256", "mldsa44": "ML-DSA-44", "mldsa65": "ML-DSA-65"}
PROF_ORDER = ["microwave_licensed", "private_lte", "lte_public", "lte450",
              "radio900_25k", "radio_12k5", "satellite_geo"]


def pct(xs, p):
    if not xs:
        return float("nan")
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def med(xs):
    return st.median(xs) if xs else float("nan")


def boot_ratio(a, b, reps=2000, seed=7):
    """95 % bootstrap CI of median(a) / median(b)."""
    if len(a) < 3 or len(b) < 3:
        return float("nan"), float("nan")
    rng = random.Random(seed)
    rs = []
    for _ in range(reps):
        ma = st.median(rng.choices(a, k=len(a)))
        mb = st.median(rng.choices(b, k=len(b)))
        rs.append(ma / mb)
    return pct(rs, 2.5), pct(rs, 97.5)


def host_note():
    try:
        m = [json.loads(l) for l in open(os.path.join(RES, "run_meta.jsonl"))][0]
        return f"{m.get('cpu_model', '').strip()} ({m.get('cpus')} vCPU, {m.get('machine')}, Linux {m.get('kernel')})"
    except (OSError, ValueError, IndexError):
        return "the benchmark host"


def f(x, nd=0):
    if x != x:  # nan
        return "-"
    return f"{x:,.{nd}f}"


VARIANT_LBL = {"baseline": "baseline (full handshake, leaf only, TCP_NODELAY, IW10)",
               "resume": "PSK resumption (session ticket)", "fullchain": "full chain (root CA also sent)",
               "nagle": "Nagle on (no TCP_NODELAY)", "initcwnd20": "initial window 20 segments",
               "ossl34": "OpenSSL 3.4 + oqs-provider"}


def mitigation_section(midx, profs):
    L = ["## 6. Mitigations and crypto backend (RQ4), nominal loss\n",
         "Each variant ran as its own cell at the same time as a fresh baseline cell, with the same loss seed. "
         "Cell: median time to first response in ms, and the ratio to that baseline [95 % bootstrap CI]; "
         "**n.s.** = the interval includes 1.00.\n"]
    variants = [v for v in VARIANT_LBL if any(k[0] == v for k in midx)]
    show = [("x25519", "ecdsa-p256"), ("x25519mlkem768", "ecdsa-p256"), ("x25519mlkem768", "mldsa44"),
            ("x25519mlkem768", "mldsa65")]
    for p in profs:
        if not any(k[1] == p for k in midx):
            continue
        L.append(f"**{p}**\n")
        L.append("| Variant | " + " | ".join(f"{KEM_LBL[k]} + {CERT_LBL[c]}" for k, c in show) + " |")
        L.append("|---|" + "---:|" * len(show))
        for v in variants:
            cells = []
            for k, c in show:
                o, b = midx.get((v, p, k, c)), midx.get(("baseline", p, k, c))
                if not o:
                    cells.append("-"); continue
                if v == "baseline" or not b or not b["_tot"] or not o["_tot"]:
                    cells.append(f(o["first_response_ms_p50"])); continue
                r = o["first_response_ms_p50"] / b["first_response_ms_p50"]
                lo, hi = boot_ratio(o["_tot"], b["_tot"])
                tag = "n.s." if lo <= 1.0 <= hi else f"{r:.2f}x [{lo:.2f}-{hi:.2f}]"
                cells.append(f"{f(o['first_response_ms_p50'])} ({tag})")
            L.append(f"| {VARIANT_LBL[v]} | " + " | ".join(cells) + " |")
        L.append("")
    ref = next((p for p in ["microwave_licensed", "private_lte"] if any(k[1] == p for k in midx)), None)
    if ref:
        L.append(f"### Bytes and CPU per handshake by variant (`{ref}`)\n")
        L.append("| Variant | Combination | TLS bytes (client view) | IP bytes on wire | Client CPU ms | Server CPU ms | resumed |")
        L.append("|---|---|---:|---:|---:|---:|---:|")
        for v in variants:
            for k, c in show:
                o = midx.get((v, ref, k, c))
                if o:
                    L.append(f"| {v} | {KEM_LBL[k]} + {CERT_LBL[c]} | {f(o['tls_hs_bytes'])} | {f(o['wire_bytes_p50'])} | "
                             f"{f(o['cli_cpu_us_p50'] / 1000, 2)} | {f(o['srv_cpu_us_p50'] / 1000, 2)} | {o['resumed_share']:.0%} |")
        L.append("\n_With --resume the server also sends a new ticket after each handshake; TLS bytes count the client's "
                 "view of the handshake. CPU from the cloud VM, not a Raspberry Pi._\n")
    return L


def main():
    rows = list(csv.DictReader(open(os.path.join(RES, "raw.csv"))))
    groups = defaultdict(list)
    for r in rows:
        run = r["run"] if r["run"] != "mitigation" else f"mitigation:{r.get('variant') or 'baseline'}"
        groups[(run, r["profile"], float(r["loss_pct"]), r["kem"], r["cert"])].append(r)

    out = []
    for key, rs in groups.items():
        run, prof, loss, kem, cert = key
        ok = [r for r in rs if r["ok"] == "1"]
        hs = [float(r["handshake_ms"]) for r in ok]
        tot = [float(r["handshake_ms"]) + float(r["app_rtt_ms"]) for r in ok]  # time to first response
        num = lambda k, src=ok: [float(r[k]) for r in src if r[k] not in ("", "-1")]
        wire = [int(r["wire_c2s_bytes"]) + int(r["wire_s2c_bytes"]) for r in ok if r["wire_c2s_bytes"]]
        # retransmissions: a handshake that put >500 B more on the wire than the leanest one of its cell
        # (same TLS content) retransmitted something; with 0 % loss that retransmission was spurious
        retx = sum(1 for w in wire if w - min(wire) > 500) / len(wire) if wire else float("nan")
        pkts = [int(r["wire_c2s_pkts"]) + int(r["wire_s2c_pkts"]) for r in ok if r["wire_c2s_pkts"]]
        tls = [int(r["cli_hs_out"]) + int(r["cli_hs_in"]) for r in ok]
        n = len(rs)
        out.append({
            "run": run.split(":")[0], "variant": run.split(":")[1] if ":" in run else "baseline",
            "backend": rs[0].get("backend") or "openssl-3.5-native",
            "profile": prof, "loss_pct": loss, "kem": kem, "cert": cert, "n": n,
            "success_rate": len(ok) / n,
            "success_10s": sum(1 for t in tot if t <= 10000) / n,
            "success_15s": sum(1 for t in tot if t <= 15000) / n,
            "success_30s": sum(1 for t in tot if t <= 30000) / n,
            "hs_ms_p50": med(hs), "hs_ms_p90": pct(hs, 90), "hs_ms_max": max(hs) if hs else float("nan"),
            "first_response_ms_p50": med(tot), "first_response_ms_p90": pct(tot, 90),
            "first_response_ms_p99": pct(tot, 99),
            "resumed_share": sum(1 for r in ok if r.get("resumed") == "1") / n,
            "cli_cpu_us_p50": med(num("cli_cpu_us")), "srv_cpu_us_p50": med(num("srv_cpu_us")),
            "cli_peak_heap_kb": med(num("cli_peak_heap")) / 1024, "srv_peak_heap_kb": med(num("srv_peak_heap")) / 1024,
            "tls_hs_bytes": med(tls), "wire_bytes_p50": med(wire), "wire_pkts_p50": med(pkts),
            "retransmission_share": retx,
            "_tot": tot,
            "errors": ";".join(sorted({r["error"] for r in rs if r["ok"] != "1" and r["error"]})),
        })
    order = {p: i for i, p in enumerate(PROF_ORDER)}
    out.sort(key=lambda o: (["nominal", "sweep", "mitigation"].index(o["run"]), o["variant"], order.get(o["profile"], 99), o["loss_pct"],
                            KEMS.index(o["kem"]), CERTS.index(o["cert"])))
    with open(os.path.join(RES, "summary.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=[k for k in out[0] if not k.startswith("_")])
        w.writeheader()
        for o in out:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in o.items() if not k.startswith("_")})

    idx = {(o["run"], o["profile"], o["loss_pct"], o["kem"], o["cert"]): o for o in out if o["run"] != "mitigation"}
    midx = {(o["variant"], o["profile"], o["kem"], o["cert"]): o for o in out if o["run"] == "mitigation"}
    profs = [p for p in PROF_ORDER if any(o["profile"] == p for o in out)]
    combos = [(k, c) for k in KEMS for c in CERTS]
    L = []
    L.append("# Handshake benchmark results\n")
    L.append("Generated by `scripts/summarize.py` from `raw.csv`. Full TLS 1.3 handshakes with mutual "
             "authentication, one new TCP connection each. Times are medians.\n")

    nominal = {o["profile"]: o["loss_pct"] for o in out if o["run"] == "nominal"}
    if nominal:
        L.append("## 1. Time to first response at each link's nominal loss (median ms)\n")
        L.append("From the master opening TCP to the RTU's first reply arriving: TCP connect + TLS handshake + one "
                 "64-byte request/response. With mutual TLS the client's certificate is only checked by the server "
                 "after the client finishes, so this is the delay before the first poll can be answered. "
                 "Handshake-only times (`hs_ms_p50`) are in `summary.csv`.\n")
        L.append("| Key exchange | Certificate | " + " | ".join(profs) + " |")
        L.append("|---|---|" + "---:|" * len(profs))
        for k, c in combos:
            cells = []
            for p in profs:
                o = idx.get(("nominal", p, nominal.get(p), k, c))
                cells.append(f(o["first_response_ms_p50"]) if o else "-")
            L.append(f"| {KEM_LBL[k]} | {CERT_LBL[c]} | " + " | ".join(cells) + " |")
        L.append("\n_Nominal loss per profile: " + ", ".join(f"{p} {nominal[p]}%" for p in profs if p in nominal) + "._\n")

        L.append("## 2. Slowdown in time to first response versus X25519 + ECDSA P-256 (ratio of medians, nominal loss)\n")
        L.append("Ratio [95 % bootstrap CI]. **~1 (n.s.)** means the interval includes 1.00: the difference is "
                 "within run-to-run noise. On `microwave_licensed` the whole exchange takes about 10 ms, so "
                 "scheduling jitter of the user-space emulator on a shared VM (a few ms) is the same size as "
                 "any real difference; read that column for bytes, not for time.\n")
        L.append("| Key exchange | Certificate | " + " | ".join(profs) + " |")
        L.append("|---|---|" + "---:|" * len(profs))
        ratios = []
        for k, c in combos:
            cells = []
            for p in profs:
                o = idx.get(("nominal", p, nominal.get(p), k, c))
                b = idx.get(("nominal", p, nominal.get(p), "x25519", "ecdsa-p256"))
                if not (o and b and b["first_response_ms_p50"]):
                    cells.append("-"); continue
                r = o["first_response_ms_p50"] / b["first_response_ms_p50"]
                if (k, c) == ("x25519", "ecdsa-p256"):
                    cells.append("1.00 (base)"); continue
                lo, hi = boot_ratio(o["_tot"], b["_tot"])
                sig = not (lo <= 1.0 <= hi)
                ratios.append({"profile": p, "kem": k, "cert": c, "ratio": round(r, 4), "ci_lo": round(lo, 4),
                               "ci_hi": round(hi, 4), "significant": int(sig), "n": o["n"], "n_base": b["n"]})
                cells.append(f"{r:.2f}x [{lo:.2f}-{hi:.2f}]" if sig else f"~1 (n.s.) [{lo:.2f}-{hi:.2f}]")
            L.append(f"| {KEM_LBL[k]} | {CERT_LBL[c]} | " + " | ".join(cells) + " |")
        L.append("")
        if ratios:
            with open(os.path.join(RES, "slowdown_ci.csv"), "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(ratios[0])); w.writeheader(); w.writerows(ratios)

    # bytes and CPU are link-independent: take the fastest lossless link available
    ref = next((p for p in ["microwave_licensed", "private_lte"] if p in nominal), profs[0] if profs else None)
    if ref:
        L.append(f"## 3. Size and cost per handshake (from `{ref}`, both sides, mutual TLS)\n")
        L.append("| Key exchange | Certificate | TLS bytes | Bytes on wire (IP) | Packets | Client CPU ms | Server CPU ms | Client peak heap KB | Server peak heap KB |")
        L.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
        for k, c in combos:
            o = idx.get(("nominal", ref, nominal.get(ref), k, c))
            if not o:
                continue
            L.append(f"| {KEM_LBL[k]} | {CERT_LBL[c]} | {f(o['tls_hs_bytes'])} | {f(o['wire_bytes_p50'])} | "
                     f"{f(o['wire_pkts_p50'])} | {f(o['cli_cpu_us_p50'] / 1000, 2)} | {f(o['srv_cpu_us_p50'] / 1000, 2)} | "
                     f"{f(o['cli_peak_heap_kb'])} | {f(o['srv_peak_heap_kb'])} |")
        L.append(f"\n_CPU and heap were measured on {host_note()}, a cloud virtual machine, **not on a Raspberry Pi**. "
                 "They show relative cost between algorithms only; field-device figures need the Pi run._\n")

    sweep_losses = sorted({o["loss_pct"] for o in out if o["run"] == "sweep"})
    if sweep_losses:
        show = [("x25519", "ecdsa-p256"), ("p256", "ecdsa-p256"), ("x25519mlkem768", "ecdsa-p256"),
                ("x25519mlkem768", "mldsa44"), ("mlkem768", "mldsa65")]
        L.append("## 4. Loss sweep: share answered within 10 s / within 30 s / at all (60 s timeout)\n")
        L.append("Each cell: share of attempts whose first response arrived within 10 s, within 30 s, and at all. "
                 "n per cell is in `summary.csv`. A 10 s cut-off is coarse when medians sit close to it "
                 "(the 12.5 kHz radio with ML-DSA): see the ECDF figure for the full distribution. "
                 "Loss applied independently per packet in both directions.\n")
        for p in profs:
            if not any(o["profile"] == p and o["run"] == "sweep" for o in out):
                continue
            L.append(f"**{p}**\n")
            L.append("| Key exchange + certificate | " + " | ".join(f"{l:g}% loss" for l in sweep_losses) + " |")
            L.append("|---|" + "---:|" * len(sweep_losses))
            for k, c in show:
                cells = []
                for l in sweep_losses:
                    o = idx.get(("sweep", p, l, k, c))
                    cells.append(f"{o['success_10s']:.0%} / {o['success_30s']:.0%} / {o['success_rate']:.0%}" if o else "-")
                L.append(f"| {KEM_LBL[k]} + {CERT_LBL[c]} | " + " | ".join(cells) + " |")
            L.append("")
        L.append("### Time to first response under loss: median (90th percentile), ms, successful handshakes only\n")
        for p in profs:
            if not any(o["profile"] == p and o["run"] == "sweep" for o in out):
                continue
            L.append(f"**{p}**\n")
            L.append("| Key exchange + certificate | " + " | ".join(f"{l:g}%" for l in sweep_losses) + " |")
            L.append("|---|" + "---:|" * len(sweep_losses))
            for k, c in show:
                cells = [(f(idx[("sweep", p, l, k, c)]["first_response_ms_p50"]) + " (" +
                          f(idx[("sweep", p, l, k, c)]["first_response_ms_p90"]) + ")")
                         if ("sweep", p, l, k, c) in idx else "-" for l in sweep_losses]
                L.append(f"| {KEM_LBL[k]} + {CERT_LBL[c]} | " + " | ".join(cells) + " |")
            L.append("")
    sp = [o for o in out if o["run"] == "sweep" and o["loss_pct"] == 0.0 and o["retransmission_share"] > 0.2]
    if sp:
        L.append("## 5. Spurious retransmissions on half-duplex links (0 % loss)\n")
        L.append("Share of handshakes that retransmitted although the link lost nothing. On the half-duplex radios "
                 "the ACKs for one side's flight wait behind the other side's flight on the shared channel, the "
                 "sender's retransmission timer fires, and the duplicate segments occupy the channel further. "
                 "Whether this happens shifts a handshake by roughly 0.2-1.5 s, which is why the share answered "
                 "within 10 s does not fall monotonically with loss when the median sits near 10 s.\n")
        L.append("| Profile | Key exchange | Certificate | Retransmitted at 0 % loss | Median ms |")
        L.append("|---|---|---|---:|---:|")
        for o in sp:
            L.append(f"| {o['profile']} | {KEM_LBL[o['kem']]} | {CERT_LBL[o['cert']]} | {o['retransmission_share']:.0%} | "
                     f"{f(o['first_response_ms_p50'])} |")
        L.append("")
    if midx:
        L += mitigation_section(midx, profs)
    open(os.path.join(RES, "summary.md"), "w").write("\n".join(L) + "\n")
    print(f"wrote {RES}/summary.csv and summary.md ({len(out)} cells, {len(rows)} handshakes)")


if __name__ == "__main__":
    main()
