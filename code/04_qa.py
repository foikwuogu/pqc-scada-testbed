#!/usr/bin/env python3
"""QA report for the PQC SCADA link test bed. Writes data/processed/qa_report.txt.

Checks
 1. Counts: raw handshakes, configurations, scenarios, model rows.
 2. Protocol checks: negotiated group equals requested group; every resumption attempt resumed;
    one flight structure per configuration; byte spread across iterations.
 3. Named spot checks against the standards: key-share and ciphertext growth must equal the
    FIPS 203 encapsulation-key and ciphertext sizes; certificate-flight growth must equal the
    certificate DER growth plus the FIPS 204 signature-size growth.
 4. Model checks: every loss-free time is at least the serialization-plus-propagation lower
    bound; failure shares never fall as loss rises by more than Monte Carlo noise.
"""
import csv, json, math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / "data/processed"
lines, fails = [], 0
def out(s=""): lines.append(s)
def check(ok, msg):
    global fails
    out(("PASS  " if ok else "FAIL  ") + msg)
    if not ok: fails += 1

summ = list(csv.DictReader(open(P / "handshake_summary.csv")))
bc = json.load(open(P / "build_checks.json"))
lm = list(csv.DictReader(open(P / "linkmodel.csv")))
prof = {r["name"]: r for r in csv.DictReader(open(ROOT / "code/link_profiles.csv"))}
scen = {l.split()[0]: [tuple(float(x) for x in t.split(":")) for t in l.split()[1:]]
        for l in open(P / "scenarios.txt") if l.strip()}

out("QA REPORT - PQC SCADA Link Test Bed (Phase A)"); out("=" * 60)
out("1. Counts")
out(f"   raw handshakes ............ {bc['raw_rows']}")
out(f"   configurations ............ {bc['configs']}")
out(f"   link-model scenarios ...... {len(scen)}")
out(f"   link-model rows ........... {len(lm)}")
check(bc["raw_rows"] == bc["configs"] * 200, "every configuration has 200 handshakes")
check(len(lm) == len(scen) * len(prof) * 6, "model rows = scenarios x profiles x 6 loss rates")

out(""); out("2. Protocol checks")
check(bc["neg_group_mismatch"] == 0, f"negotiated group matched the requested group in all handshakes ({bc['neg_group_mismatch']} mismatches)")
check(bc["resume_failures"] == 0, f"every resumption attempt resumed ({bc['resume_failures']} failures)")
variants = set(tuple(v) for v in bc["flight_count_variants"].values())
check(variants == {(4,)}, f"every handshake had exactly 4 flights (no HelloRetryRequest); variants seen: {sorted(variants)}")
check(bc["byte_spread_max"] <= 64, f"flight sizes stable across iterations (max spread {bc['byte_spread_max']} bytes)")

def row(sig, group, mode="full", tickets="stateless", mtls="1"):
    return next(r for r in summ if r["sig"] == sig and r["group"] == group and r["mode"] == mode
                and r["tickets"] == tickets and r["mtls"] == mtls)

out(""); out("3. Named spot checks against FIPS 203 / FIPS 204")
EK = {"MLKEM512": 800, "MLKEM768": 1184, "MLKEM1024": 1568}
CT = {"MLKEM512": 768, "MLKEM768": 1088, "MLKEM1024": 1568}
base = row("ecdsa-p256", "x25519")
for g in EK:
    r = row("ecdsa-p256", g)
    dch = float(r["f1_bytes"]) - float(base["f1_bytes"]); dsh = float(r["f2_bytes"]) - float(base["f2_bytes"])
    # OpenSSL omits the 6-byte ec_point_formats extension when no elliptic-curve group is offered.
    check(abs(dch - (EK[g] - 32 - 6)) <= 4, f"{g}: ClientHello grew {dch:.0f} B; FIPS 203 ek {EK[g]} B replaces X25519 32 B, minus the 6 B ec_point_formats extension (expect {EK[g]-38})")
    check(abs(dsh - (CT[g] - 32)) <= 4, f"{g}: server flight grew {dsh:.0f} B; FIPS 203 ciphertext {CT[g]} B replaces 32 B (expect {CT[g]-32})")
r = row("ecdsa-p256", "X25519MLKEM768")
check(abs(float(r["f1_bytes"]) - float(base["f1_bytes"]) - 1178) <= 4, f"X25519MLKEM768: ClientHello grew {float(r['f1_bytes'])-float(base['f1_bytes']):.0f} B (expect 1178: 1184 B ek added to the X25519 share, minus 6 B ec_point_formats)")
check(abs(float(r["f2_bytes"]) - float(base["f2_bytes"]) - 1088) <= 4, f"X25519MLKEM768: server flight grew {float(r['f2_bytes'])-float(base['f2_bytes']):.0f} B (expect 1088: ciphertext added)")
SIG = {"mldsa44": 2420, "mldsa65": 3309}
der = bc["cert_der_bytes"]
for s in SIG:
    r = row(s, "x25519")
    d2 = float(r["f2_bytes"]) - float(base["f2_bytes"])
    dder = (der[s]["server_leaf"] + der[s]["intermediate"]) - (der["ecdsa-p256"]["server_leaf"] + der["ecdsa-p256"]["intermediate"])
    # ECDSA P-256 signatures are DER-encoded, about 70-72 bytes.
    exp = dder + SIG[s] - 71
    check(abs(d2 - exp) <= 8, f"{s}: server flight grew {d2:.0f} B; cert DER growth {dder} + FIPS 204 signature {SIG[s]} - ECDSA ~71 = {exp}")
    lf = der[s]["server_leaf"]
    check(abs(lf - der[s]["root"] - 100) < 200, f"{s}: leaf certificate is {lf} B DER (public key {1312 if s=='mldsa44' else 1952} B + signature {SIG[s]} B + fields)")

out(""); out("4. Link-model checks")
TCPIP = 52
bad = 0; worst = 0
for r in lm:
    if float(r["loss"]) != 0: continue
    pr = prof[r["profile"]]; fl = scen[r["scenario"]]
    rate = {0: float(pr["fwd_bps"]), 1: float(pr["rev_bps"])}; mss = int(pr["mss"]); l2 = float(pr["l2_bytes"]); owd = float(pr["owd_ms"])
    ser = sum((b + math.ceil(b / mss) * (TCPIP + l2)) * 8 / rate[int(d)] * 1000 for d, b, c in fl)
    syn = (TCPIP + l2) * 8 / rate[0] * 1000 + (TCPIP + l2) * 8 / rate[1] * 1000 + 2 * owd
    lb = ser + syn + len(fl) * owd
    t = float(r["median_ms"])
    if t < lb - 1: bad += 1
    worst = max(worst, t / lb)
check(bad == 0, f"every loss-free model time >= serialization + propagation lower bound ({bad} violations; max ratio {worst:.2f})")
series = defaultdict(list)
for r in lm: series[(r["scenario"], r["profile"])].append((float(r["loss"]), float(r["fail30"])))
nonmono = sum(1 for v in series.values() for a, b in zip(sorted(v), sorted(v)[1:]) if b[1] < a[1] - 0.03)
check(nonmono == 0, f"30 s failure share never falls by more than 3 points as loss rises ({nonmono} exceptions)")

out(""); out("5. Threshold counts quoted in documents are in paper/stats.json (built by 05_figures.py).")
out(""); out(f"RESULT: {'ALL CHECKS PASSED' if fails == 0 else str(fails) + ' CHECK(S) FAILED'}")
(P / "qa_report.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
