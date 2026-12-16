#!/usr/bin/env python3
"""Modbus/TLS RTU (server / field device) on the PQC TLS stack.

  source common/env.sh
  .venv/bin/python scada/modbus/rtu.py --group hybrid --sig mldsa44 [--port 802]
"""
import argparse, logging, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import pqc_tls

ap = argparse.ArgumentParser()
ap.add_argument("--group", default="hybrid", help=f"{list(pqc_tls.GROUPS)} or an OpenSSL group name")
ap.add_argument("--sig", default="mldsa44", help=f"{list(pqc_tls.SIGALGS)}")
ap.add_argument("--host", default="127.0.0.1", help="address to listen on (the link runs pass --host 10.9.0.2)")
ap.add_argument("--port", type=int, default=802)   # IANA port for Modbus/TLS
ap.add_argument("--certdir")
args = ap.parse_args()
pqc_tls.configure(args.group, args.sig)
import asyncio  # after configure(): asyncio imports ssl

from pymodbus.datastore import ModbusDeviceContext, ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import StartAsyncTlsServer

logging.basicConfig(level=logging.INFO, format="%(asctime)s rtu %(message)s")

async def main():
    # 100 coils / discrete inputs / holding regs / input regs, like a small RTU.
    # pymodbus 3.16: block start address 1 == protocol address 0.
    dev = ModbusDeviceContext(
        di=ModbusSequentialDataBlock(1, [0] * 100),
        co=ModbusSequentialDataBlock(1, [0] * 100),
        hr=ModbusSequentialDataBlock(1, list(range(100))),
        ir=ModbusSequentialDataBlock(1, [1000 + i for i in range(100)]),
    )
    ctx = ModbusServerContext(devices=dev, single=True)
    logging.info("OpenSSL %s, group=%s sig=%s, listening %s:%d",
                 pqc_tls.openssl_version(), args.group, args.sig, args.host, args.port)
    await StartAsyncTlsServer(context=ctx, address=(args.host, args.port),
                              sslctx=pqc_tls.context("server", args.sig, args.certdir))

asyncio.run(main())
