#!/usr/bin/env python3
"""Modbus/TLS master (client) on post-quantum TLS 1.3. One JSON line per connection:
TCP connect + TLS handshake time, first FC03 poll, poll round trips, one FC06 control write.

  python3 scada/modbus/master.py --host 127.0.0.1 --group X25519MLKEM768 --sig mldsa44 --connects 10 --polls 10
"""
import argparse
import json
import pathlib
import statistics
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import pqc_tls  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=8802)
ap.add_argument("--group", default="X25519MLKEM768")
ap.add_argument("--sig", default="mldsa44")
ap.add_argument("--certdir")
ap.add_argument("--connects", type=int, default=5, help="fresh TLS connections (full handshakes)")
ap.add_argument("--polls", type=int, default=10, help="FC03 reads of 10 registers per connection")
ap.add_argument("--timeout", type=float, default=30.0, help="seconds, per connect and per request")
ap.add_argument("--label", default="", help="copied into every JSON line (profile|loss|... in Phase C runs)")
args = ap.parse_args()
pqc_tls.configure(args.group, args.sig)
import asyncio  # noqa: E402  (after configure(): asyncio imports ssl)

from pymodbus.client import AsyncModbusTlsClient  # noqa: E402


async def one(i):
    ctx = pqc_tls.context("client", args.sig, args.certdir)
    rec = {"label": args.label, "proto": "modbus", "group": args.group, "sig": args.sig, "i": i}
    client = AsyncModbusTlsClient(args.host, port=args.port, sslctx=ctx, timeout=args.timeout, retries=0, reconnect_delay=0)
    t0 = time.perf_counter()
    try:
        ok = await asyncio.wait_for(client.connect(), args.timeout)
        rec["handshake_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        if not ok:
            raise ConnectionError("connect() returned False")
        rtts = []
        for _ in range(args.polls):
            t1 = time.perf_counter()
            rr = await client.read_holding_registers(0, count=10, device_id=1)
            if rr.isError():
                raise RuntimeError(str(rr))
            rtts.append((time.perf_counter() - t1) * 1000)
        w = await client.write_register(5, 4242, device_id=1)
        rec.update(ok=not w.isError(), first_poll_ms=round(rec["handshake_ms"] + rtts[0], 2) if rtts else None,
                   poll_ms_median=round(statistics.median(rtts), 2) if rtts else None,
                   poll_ms_max=round(max(rtts), 2) if rtts else None)
    except Exception as e:  # report every failure as a row; never abort the series
        rec.update(ok=False, error=f"{type(e).__name__}: {e}")
    finally:
        client.close()
    print(json.dumps(rec), flush=True)
    return rec


async def main():
    res = [await one(i) for i in range(args.connects)]
    hs = [r["handshake_ms"] for r in res if r.get("ok")]
    print(json.dumps({"summary": True, "label": args.label, "proto": "modbus", "group": args.group,
                      "sig": args.sig, "ok": len(hs), "failed": len(res) - len(hs),
                      "handshake_ms_median": round(statistics.median(hs), 2) if hs else None}), flush=True)
    return 0 if len(hs) == len(res) else 2

sys.exit(asyncio.run(main()))
