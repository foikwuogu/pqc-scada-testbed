#!/usr/bin/env python3
"""Write scada/cells.txt, the Phase C plan: real OpenDNP3 / pymodbus traffic over netem.

Every key exchange (classical ECDHE X25519, hybrid X25519MLKEM768, pure ML-KEM-768) x every
certificate (ECDSA P-256, ML-DSA-44, ML-DSA-65) x both protocols x every link profile at 0% loss;
then a loss sweep (1, 2, 5, 10%) for three configurations. Connections per cell: 30 (design
minimum), 10 on the narrowband radios where one connection takes up to a minute.
Line format: PROTO PROFILE LOSS SIG GROUP CONNECTS
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
profiles = [r["name"] for r in csv.DictReader(open(ROOT / "code/link_profiles.csv"))]
GROUPS = ["x25519", "X25519MLKEM768", "MLKEM768"]
SIGS = ["ecdsa-p256", "mldsa44", "mldsa65"]
SWEEP = [("ecdsa-p256", "x25519"), ("ecdsa-p256", "X25519MLKEM768"), ("mldsa44", "X25519MLKEM768")]
n = lambda p: 10 if p.startswith("radio") else 30
lines = []
for proto in ("dnp3", "modbus"):
    for p in profiles:
        for s in SIGS:
            for g in GROUPS:
                lines.append(f"{proto} {p} 0 {s} {g} {n(p)}")
        for loss in (1, 2, 5, 10):
            for s, g in SWEEP:
                lines.append(f"{proto} {p} {loss} {s} {g} {n(p)}")
(ROOT / "scada/cells.txt").write_text("\n".join(lines) + "\n")
print(f"{len(lines)} cells -> scada/cells.txt")
