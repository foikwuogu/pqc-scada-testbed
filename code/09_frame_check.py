#!/usr/bin/env python3
"""Independent check of the SCADA frames the harness sends (run after building bin/pqbench).

The harness builds its DNP3 and Modbus/TCP frames itself rather than through OpenDNP3 or
pymodbus. This script decodes them from their wire bytes with code written separately
from the harness (CRC computed bit-by-bit on the non-reflected polynomial, then reflected),
and checks every field against the protocol specifications:
  DNP3 (IEEE 1815): 0x0564 start, LENGTH = 5 + user data, a CRC-16/DNP after the 8-byte
  header and after every 16-byte data block; transport FIR/FIN; application READ of
  class 0-3 (g60v1-v4, qualifier 0x06) and a RESPONSE with g30v1 (32 points) and g1v2 (16).
  Modbus/TCP: MBAP protocol id 0, length field = bytes that follow, FC 0x03, quantity 10,
  byte count 20.
Writes data/processed/frame_check.txt and exits non-zero on any failure.
"""
import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def reflect(x, w):
    return int(f"{x:0{w}b}"[::-1], 2)

def crc16_dnp(data):
    """CRC-16/DNP: poly 0x3D65, reflected in and out, final XOR 0xFFFF (computed MSB-first)."""
    crc = 0
    for byte in data:
        crc ^= reflect(byte, 8) << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x3D65) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return reflect(crc, 16) ^ 0xFFFF

checks = []
def ok(name, cond):
    checks.append((name, bool(cond)))

ok("CRC-16/DNP known-answer test ('123456789' -> 0xEA82)", crc16_dnp(b"123456789") == 0xEA82)

frames = {}
for line in subprocess.run([str(ROOT / "bin/pqbench"), "frames"], capture_output=True, text=True, check=True).stdout.splitlines():
    name, hx = line.split(); frames[name] = bytes.fromhex(hx)

def dnp3_decode(f, label):
    ok(f"{label}: start bytes 0x05 0x64", f[0:2] == b"\x05\x64")
    length = f[2]; ud_len = length - 5
    ok(f"{label}: header CRC", int.from_bytes(f[8:10], "little") == crc16_dnp(f[0:8]))
    ud, o, blocks = b"", 10, 0
    while len(ud) < ud_len:
        m = min(16, ud_len - len(ud)); blk = f[o:o + m]
        ok(f"{label}: data block {blocks} CRC", int.from_bytes(f[o + m:o + m + 2], "little") == crc16_dnp(blk))
        ud += blk; o += m + 2; blocks += 1
    ok(f"{label}: frame length = 10 + user data + 2 per block ({len(f)} bytes)", o == len(f))
    return f[3], int.from_bytes(f[4:6], "little"), int.from_bytes(f[6:8], "little"), ud

ctrl, dst, src, ud = dnp3_decode(frames["dnp3_request"], "DNP3 request")
ok("DNP3 request: link control = primary, DIR=1, unconfirmed user data (0xC4)", ctrl == 0xC4)
ok("DNP3 request: transport FIR+FIN", ud[0] & 0xC0 == 0xC0)
ok("DNP3 request: application FIR+FIN, function 0x01 READ", ud[1] & 0xC0 == 0xC0 and ud[2] == 0x01)
objs = [(ud[i], ud[i + 1], ud[i + 2]) for i in range(3, len(ud), 3)]
ok("DNP3 request: objects g60v2, g60v3, g60v4, g60v1, all qualifier 0x06 (class 0-3 integrity poll)",
   sorted(objs) == sorted([(60, v, 6) for v in (1, 2, 3, 4)]))

ctrl, dst2, src2, ud = dnp3_decode(frames["dnp3_response"], "DNP3 response")
ok("DNP3 response: link control 0x44 (DIR=0, unconfirmed user data)", ctrl == 0x44)
ok("DNP3 response: addresses mirror the request", (dst2, src2) == (dst, src))
ok("DNP3 response: function 0x81 RESPONSE with 2-byte IIN", ud[2] == 0x81 and len(ud) > 5)
i = 5
g, v, q, start, stop = ud[i:i + 5]
ok("DNP3 response: g30v1 qualifier 0x00 range 0-31", (g, v, q, start, stop) == (30, 1, 0, 0, 31))
i += 5 + 32 * 5
g, v, q, start, stop = ud[i:i + 5]
ok("DNP3 response: g1v2 qualifier 0x00 range 0-15", (g, v, q, start, stop) == (1, 2, 0, 0, 15))
ok("DNP3 response: no trailing bytes", i + 5 + 16 == len(ud))

mq, mr = frames["modbus_request"], frames["modbus_response"]
for nm, f in (("request", mq), ("response", mr)):
    ok(f"Modbus {nm}: MBAP protocol id 0", f[2:4] == b"\x00\x00")
    ok(f"Modbus {nm}: MBAP length = bytes after the length field", int.from_bytes(f[4:6], "big") == len(f) - 6)
    ok(f"Modbus {nm}: function code 0x03", f[7] == 0x03)
ok("Modbus request: start 0, quantity 10", int.from_bytes(mq[8:10], "big") == 0 and int.from_bytes(mq[10:12], "big") == 10)
ok("Modbus response: byte count 20 = 2 x quantity", mr[8] == 20 and len(mr) == 9 + 20)
ok("Modbus response echoes the transaction and unit id", mr[0:2] == mq[0:2] and mr[6] == mq[6])

lines = [f"{'PASS' if c else 'FAIL'}  {n}" for n, c in checks]
lines.append(f"RESULT: {'ALL CHECKS PASSED' if all(c for _, c in checks) else 'FAILURES'} ({sum(c for _, c in checks)}/{len(checks)})")
(ROOT / "data/processed/frame_check.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(0 if all(c for _, c in checks) else 1)
