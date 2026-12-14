#!/usr/bin/env python3
"""Summarise Phase A handshakes and build link-model scenarios.

Reads   data/raw/phaseA_handshakes.jsonl, data/raw/cert_sizes.jsonl
Writes  data/processed/handshake_summary.csv   one row per configuration
        data/processed/scenarios.txt           flights for bin/linksim
        data/processed/build_checks.json       counts used by the QA report
"""
import csv, json, statistics as st
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/processed"
OUT.mkdir(parents=True, exist_ok=True)

KEX_CLASS = {"x25519": "classical", "secp256r1": "classical", "X25519MLKEM768": "hybrid",
             "SecP256r1MLKEM768": "hybrid", "MLKEM512": "pure PQ", "MLKEM768": "pure PQ", "MLKEM1024": "pure PQ"}
SIG_CLASS = {"rsa2048": "classical", "ecdsa-p256": "classical", "mldsa44": "PQ", "mldsa65": "PQ"}

rows = [json.loads(l) for l in open(RAW / "phaseA_handshakes.jsonl")]
groups = defaultdict(list)
for r in rows:
    key = (r["sig"], r["group"], r["mode"], r["tickets"], r["mtls"])
    groups[key].append(r)

def med(xs): return st.median(xs)
def p95(xs):
    xs = sorted(xs); return xs[int(0.95 * (len(xs) - 1))]

summary, scen_lines, checks = [], [], {"raw_rows": len(rows), "configs": len(groups),
                                       "neg_group_mismatch": 0, "resume_failures": 0,
                                       "flight_count_variants": {}, "byte_spread_max": 0}
for key, rs in sorted(groups.items()):
    sig, group, mode, tickets, mtls = key
    nfl = [len(r["flights"]) for r in rs]
    common_n = max(set(nfl), key=nfl.count)
    checks["flight_count_variants"][f"{sig}|{group}|{mode}|{tickets}|{mtls}"] = sorted(set(nfl))
    rs_n = [r for r in rs if len(r["flights"]) == common_n]
    flights = []
    for i in range(common_n):
        b = [r["flights"][i][1] for r in rs_n]; c = [r["flights"][i][2] for r in rs_n]
        checks["byte_spread_max"] = max(checks["byte_spread_max"], max(b) - min(b))
        flights.append((rs_n[0]["flights"][i][0], med(b), med(c)))
    mism = sum(1 for r in rs if r["neg_group"].lower() != group.lower())
    checks["neg_group_mismatch"] += mism
    reused = sum(r["reused"] for r in rs)
    if mode == "resumed" and reused != len(rs): checks["resume_failures"] += len(rs) - reused
    up = sum(f[1] for f in flights if f[0] == 0); down = sum(f[1] for f in flights if f[0] == 1)
    app = rs[0]["app"]
    s = dict(sig=sig, sig_class=SIG_CLASS[sig], group=group, kex_class=KEX_CLASS[group], mode=mode,
             tickets=tickets, mtls=mtls, n=len(rs), flights=common_n,
             f1_bytes=flights[0][1], f2_bytes=flights[1][1] if common_n > 1 else 0,
             f3_bytes=flights[2][1] if common_n > 2 else 0, f4_bytes=flights[3][1] if common_n > 3 else 0,
             bytes_master_to_rtu=up, bytes_rtu_to_master=down, bytes_total=up + down,
             cpu_client_med_us=med([r["cpu_client_us"] for r in rs]), cpu_client_p95_us=p95([r["cpu_client_us"] for r in rs]),
             cpu_server_med_us=med([r["cpu_server_us"] for r in rs]), cpu_server_p95_us=p95([r["cpu_server_us"] for r in rs]),
             heap_client_med=med([r["peak_heap_client"] for r in rs]), heap_server_med=med([r["peak_heap_server"] for r in rs]),
             reused_share=reused / len(rs), peer_sig=rs[0]["peer_sig"],
             dnp3_req_plain=app["dnp3_req"][0], dnp3_req_tls=app["dnp3_req"][1],
             dnp3_resp_plain=app["dnp3_resp"][0], dnp3_resp_tls=app["dnp3_resp"][1],
             modbus_req_plain=app["modbus_req"][0], modbus_req_tls=app["modbus_req"][1],
             modbus_resp_plain=app["modbus_resp"][0], modbus_resp_tls=app["modbus_resp"][1])
    summary.append(s)
    # Link-model scenarios: the poll request rides with the client's last flight; the poll
    # response follows the server's last (post-handshake ticket) flight.
    for proto in ("dnp3", "modbus"):
        fl = [list(f) for f in flights]
        last_c = max(i for i, f in enumerate(fl) if f[0] == 0)
        fl[last_c][1] += app[f"{proto}_req"][1]
        if fl[-1][0] == 1 and len(fl) - 1 > last_c: fl[-1][1] += app[f"{proto}_resp"][1]
        else: fl.append([1, app[f"{proto}_resp"][1], 0.0])
        sid = f"{sig}|{group}|{mode}|{tickets}|mtls{mtls}|{proto}"
        scen_lines.append(sid + " " + " ".join(f"{d}:{b:.0f}:{c:.1f}" for d, b, c in fl))

# Unsecured reference polls (no TLS): request then response.
app = rows[0]["app"]
for proto in ("dnp3", "modbus"):
    scen_lines.append(f"plaintext|none|none|none|mtls0|{proto} 0:{app[proto + '_req'][0]}:0 1:{app[proto + '_resp'][0]}:0")

with open(OUT / "handshake_summary.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(summary[0].keys())); w.writeheader(); w.writerows(summary)
(OUT / "scenarios.txt").write_text("\n".join(scen_lines) + "\n")
certs = [json.loads(l) for l in open(RAW / "cert_sizes.jsonl")]
checks["cert_der_bytes"] = {c["sig"]: c["der_bytes"] for c in certs}
(OUT / "build_checks.json").write_text(json.dumps(checks, indent=1))
print(f"{len(rows)} handshakes -> {len(summary)} configurations, {len(scen_lines)} scenarios")
