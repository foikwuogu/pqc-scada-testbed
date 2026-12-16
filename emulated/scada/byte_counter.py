#!/usr/bin/env python3
"""Transparent TCP relay that counts bytes per connection and direction.
Put it between master and RTU to get bytes on the wire (TCP payload, i.e. TLS
records; add ~40-52 B per segment for IP/TCP headers).

  byte_counter.py --listen 9802 --to 127.0.0.1:8802 --out results/bytes.jsonl --tag modbus/hybrid/mldsa44

The first flight sizes are recorded too: c2s_first = ClientHello flight,
s2c_first = ServerHello..Finished flight (cert chain is in here).
"""
import argparse, asyncio, json, time

ap = argparse.ArgumentParser()
ap.add_argument("--listen", type=int, required=True)
ap.add_argument("--to", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--tag", default="")
a = ap.parse_args()
host, port = a.to.rsplit(":", 1)

async def pipe(r, w, stats, key):
    first = True
    try:
        while data := await r.read(65536):
            stats[key] += len(data)
            if first:
                stats[key + "_first"] = len(data)  # approximate: first read on this direction
                first = False
            w.write(data); await w.drain()
    except ConnectionError:
        pass
    finally:
        w.close()

async def handle(cr, cw):
    sr, sw = await asyncio.open_connection(host, int(port))
    st = {"tag": a.tag, "t": time.time(), "c2s": 0, "s2c": 0}
    await asyncio.gather(pipe(cr, sw, st, "c2s"), pipe(sr, cw, st, "s2c"))
    with open(a.out, "a") as f:
        f.write(json.dumps(st) + "\n")

async def main():
    srv = await asyncio.start_server(handle, "127.0.0.1", a.listen)
    async with srv:
        await srv.serve_forever()

asyncio.run(main())
