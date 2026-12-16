#!/usr/bin/env python3
"""Modbus/TLS master (client) on the PQC TLS stack. Prints one JSON line per
connection: connect+handshake time, poll round-trip times, failures.

  source common/env.sh
  .venv/bin/python scada/modbus/master.py --host 127.0.0.1 --group hybrid --sig mldsa44 --connects 10 --polls 20
"""
import argparse, json, sys, time, pathlib, statistics
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import pqc_tls

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=802)
ap.add_argument("--group", default="hybrid")
ap.add_argument("--sig", default="mldsa44")
ap.add_argument("--certdir")
ap.add_argument("--connects", type=int, default=5, help="fresh TLS connections (full handshakes)")
ap.add_argument("--polls", type=int, default=10, help="register reads per connection")
ap.add_argument("--timeout", type=float, default=10.0)
args = ap.parse_args()
pqc_tls.configure(args.group, args.sig)
import asyncio  # after configure(): asyncio imports ssl

from pymodbus.client import AsyncModbusTlsClient

async def one(i):
    ctx = pqc_tls.context("client", args.sig, args.certdir)
    rec = {"proto": "modbus", "group": args.group, "sig": args.sig, "i": i}
    client = AsyncModbusTlsClient(args.host, port=args.port, sslctx=ctx, timeout=args.timeout,
                                  retries=0, reconnect_delay=0)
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
        w = await client.write_register(5, 4242, device_id=1)   # one control write
        rec.update(ok=not w.isError(), first_poll_ms=round(rtts[0], 2) if rtts else None,
                   poll_ms_median=round(statistics.median(rtts), 2) if rtts else None,
                   poll_ms_max=round(max(rtts), 2) if rtts else None)
    except Exception as e:
        rec.update(ok=False, error=f"{type(e).__name__}: {e}")
    finally:
        client.close()
    print(json.dumps(rec), flush=True)
    return rec

async def main():
    res = [await one(i) for i in range(args.connects)]
    hs = [r["handshake_ms"] for r in res if r.get("ok")]
    print(json.dumps({"summary": True, "proto": "modbus", "group": args.group, "sig": args.sig,
                      "ok": len(hs), "failed": len(res) - len(hs),
                      "handshake_ms_median": round(statistics.median(hs), 2) if hs else None}), flush=True)

asyncio.run(main())
