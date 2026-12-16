#!/usr/bin/env bash
# Runs every key-exchange x certificate combination for Modbus/TLS and DNP3/TLS on one
# machine (loopback, no link emulation) and writes results/smoke/local-matrix.jsonl + local-bytes.jsonl.
# Smoke test for the stack, not the benchmark: link profiles come from the benchmark scripts.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
source common/env.sh
mkdir -p results/smoke
GROUPS_=${GROUPS_:-"ecdhe p256 hybrid mlkem512 mlkem768 mlkem1024"}
SIGS=${SIGS:-"ecdsa-p256 mldsa44 mldsa65"}
CONNECTS=${CONNECTS:-10}; POLLS=${POLLS:-5}
PY=.venv/bin/python
OUT=results/smoke/local-matrix.jsonl; BYTES=results/smoke/local-bytes.jsonl
: > $OUT; : > $BYTES
cleanup() { pkill -f "scada/modbus/rtu.py" ; pkill -f scada/dnp3/build/dnp3-outstation ; pkill -f byte_counter.py ; } 2>/dev/null
trap cleanup EXIT
for g in $GROUPS_; do for s in $SIGS; do
  # Modbus/TLS
  $PY scada/modbus/rtu.py --group $g --sig $s --port 8802 >/tmp/rtu.log 2>&1 & sleep 1.2
  $PY scada/modbus/master.py --port 8802 --group $g --sig $s --connects $CONNECTS --polls $POLLS | grep summary >> $OUT
  $PY scada/byte_counter.py --listen 9802 --to 127.0.0.1:8802 --out $BYTES --tag "modbus/$g/$s" & sleep 0.6
  $PY scada/modbus/master.py --port 9802 --group $g --sig $s --connects 1 --polls 0 >/dev/null; sleep 0.3
  cleanup; sleep 0.3
  # DNP3/TLS
  scada/dnp3/build/dnp3-outstation --group $g --sig $s --certdir certs --port 20001 >/tmp/os.log 2>&1 & sleep 0.5
  scada/dnp3/build/dnp3-master --group $g --sig $s --certdir certs --port 20001 --connects $CONNECTS --polls $POLLS 2>/dev/null | grep summary >> $OUT
  $PY scada/byte_counter.py --listen 9001 --to 127.0.0.1:20001 --out $BYTES --tag "dnp3/$g/$s" & sleep 0.6
  scada/dnp3/build/dnp3-master --group $g --sig $s --certdir certs --port 9001 --connects 1 --polls 0 >/dev/null 2>&1; sleep 0.3
  cleanup; sleep 0.3
  echo "done $g $s" >&2
done; done
# table
$PY - <<'P'
import json, collections
rows = [json.loads(l) for l in open("results/smoke/local-matrix.jsonl")]
b = {}
for l in open("results/smoke/local-bytes.jsonl"):
    d = json.loads(l); b[d["tag"]] = d
print(f"{'proto':7} {'group':10} {'sig':11} {'ok/n':>6} {'hs ms':>7} {'c2s B':>7} {'s2c B':>7} {'s2c 1st':>8}")
for r in rows:
    k = f"{r['proto']}/{r['group']}/{r['sig']}"; x = b.get(k, {})
    print(f"{r['proto']:7} {r['group']:10} {r['sig']:11} {r['ok']:>3}/{r['ok']+r['failed']:<2} "
          f"{r['handshake_ms_median'] or float('nan'):7.2f} {x.get('c2s',0):7} {x.get('s2c',0):7} {x.get('s2c_first',0):8}")
P
