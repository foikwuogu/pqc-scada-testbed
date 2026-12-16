#!/usr/bin/env python3
"""Modbus/TLS RTU (server / field device) on post-quantum TLS 1.3.

  python3 scada/modbus/rtu.py --group X25519MLKEM768 --sig mldsa44 [--port 8802] [--certdir certs]
"""
import argparse
import logging
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import pqc_tls  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--group", default="X25519MLKEM768", help="OpenSSL TLS group, e.g. x25519, X25519MLKEM768, MLKEM768")
ap.add_argument("--sig", default="mldsa44", help=f"one of {list(pqc_tls.SIGALGS)}")
ap.add_argument("--host", default="127.0.0.1", help="address to listen on (0.0.0.0 for all interfaces)")
ap.add_argument("--port", type=int, default=8802)   # IANA Modbus/TLS is 802 (privileged)
ap.add_argument("--certdir")
args = ap.parse_args()
pqc_tls.configure(args.group, args.sig)
import asyncio  # noqa: E402  (after configure(): asyncio imports ssl)

from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext  # noqa: E402
from pymodbus.server import StartAsyncTlsServer  # noqa: E402

logging.basicConfig(level=logging.WARNING, format="%(asctime)s rtu %(message)s")


async def main():
    # 100 coils / discrete inputs / holding registers / input registers, like a small RTU.
    dev = ModbusDeviceContext(
        di=ModbusSequentialDataBlock(1, [0] * 100),
        co=ModbusSequentialDataBlock(1, [0] * 100),
        hr=ModbusSequentialDataBlock(1, list(range(100))),
        ir=ModbusSequentialDataBlock(1, [1000 + i for i in range(100)]),
    )
    ctx = ModbusServerContext(devices=dev, single=True)
    print(f"rtu: {pqc_tls.openssl_version()} group={args.group} sig={args.sig} port={args.port}",
          file=sys.stderr, flush=True)
    await StartAsyncTlsServer(context=ctx, address=(args.host, args.port),
                              sslctx=pqc_tls.context("server", args.sig, args.certdir))

asyncio.run(main())
