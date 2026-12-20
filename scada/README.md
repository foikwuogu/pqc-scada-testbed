# Phase C: real DNP3 and Modbus/TLS over post-quantum TLS 1.3

Phases A and B measure the TLS handshake with the `pqbench` harness, which builds the DNP3 and
Modbus frames itself. Phase C runs the **real protocol stacks** the project goal names:

| Protocol | Stack | Master (TLS client) | Outstation / RTU (TLS server) |
|---|---|---|---|
| DNP3 (IEEE 1815) over TLS | OpenDNP3 3.1.2, patched (`patches/`) | `bin/dnp3-master` | `bin/dnp3-outstation` |
| Modbus/TCP over TLS | pymodbus 3.16.3 | `scada/modbus/master.py` | `scada/modbus/rtu.py` |

Both use mutual TLS 1.3 only, the same PKI as Phases A and B (root -> intermediate -> leaf;
leaf + intermediate sent, root trusted), and select exactly one key-exchange group and one
signature algorithm per run: X25519 / X25519MLKEM768 / ML-KEM-768 x ECDSA P-256 / ML-DSA-44 /
ML-DSA-65 (any OpenSSL group name works). Every connection performs a full handshake, an
integrity poll (DNP3 Class 0/1/2/3) or FC03 read (Modbus), further polls and one control
(DNP3 CROB / Modbus FC06 write). No session resumption, no session tickets.

The OpenDNP3 patch adds TLS group and signature-algorithm selection to `TLSConfig`, sets
`TCP_NODELAY` (Nagle plus delayed ACK otherwise adds about 40 ms to every small DNP3 exchange)
and fixes an upstream bug where a bad cipher list was reported as success. OpenDNP3 is archived
upstream (end of life 2022); it is kept as the reference open DNP3 stack with TLS.

## Build

```bash
make OPENSSL_PREFIX=/usr                 # pqbench + linksim (OpenSSL >= 3.5)
OPENSSL_PREFIX=/usr scada/build_opendnp3.sh   # OpenDNP3 + bin/dnp3-master, bin/dnp3-outstation
python3 -m pip install -r requirements.txt    # pymodbus; Python's ssl must use OpenSSL >= 3.5
scada/prep_certs.sh                      # certs/<sig>/ for ecdsa-p256, mldsa44, mldsa65
```

`WITH_OQS=1 scada/build_opendnp3.sh` also builds liboqs 0.16.0 + oqs-provider 0.12.0, for
algorithms OpenSSL does not ship (for example composite ML-DSA certificates). All results use
OpenSSL's native ML-KEM / ML-DSA, which is what liboqs + oqs-provider used to supply before
OpenSSL 3.5; oqs-provider disables its own ML-KEM / ML-DSA on OpenSSL >= 3.5.

## Run

**Windows, macOS or Linux with Docker:** follow `docs/RUN_ANYWHERE.md`. In short:
`docker compose build`, then `docker compose run --rm testbed check`, `smoke`, `netem-smoke`,
`cell ...`, `matrix` and `summarize`. On Windows load netem first in WSL2 with
`sudo modprobe sch_netem`.

**Linux without Docker** (build steps above, then):

```bash
scada/check_env.sh                       # says what is missing for netem runs, and how to fix it
# one cell: protocol, link profile, loss %, certificate, group, connections
scada/run_cell_userns.sh dnp3 private-lte 1 mldsa44 X25519MLKEM768 30 data/raw/phaseC_$(hostname).jsonl
# the whole plan (scada/cells.txt: 378 cells; resumable; the radio cells take hours)
scada/run_matrix.sh data/raw/phaseC_$(hostname).jsonl
python3 scada/summarize.py data/raw/phaseC_$(hostname).jsonl    # -> data/processed/phaseC_summary.csv
```

`run_cell_userns.sh` uses the same rootless namespaces and netem shaping as Phase B
(`phaseB/run_cell_userns.sh`), so it needs Linux with unprivileged user namespaces and the
`sch_netem` module. Ubuntu 23.10 and later block unprivileged user namespaces through AppArmor;
allow them with `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0` (the Phase B runs
used Ubuntu 22.04, which allows them by default), or run the scripts as root, which uses a plain
network namespace instead (this is what the Docker container does). Per cell it records, besides one row per connection, the bytes netem carried
in each direction and the CPU seconds and peak RSS of the master and the outstation (GNU time).
On a Raspberry Pi outstation run the same scripts on the Pi to get Pi CPU and memory.
With the RTU and the master on two machines (Pi over Ethernet, srsRAN, a radio link) use
`scada/run_cell_remote.sh outstation|master ...` instead; see its header and `docs/HARDWARE_GUIDE.md`.

`PQ_SHAPE=0` skips the namespaces and netem and runs both ends on 127.0.0.1. That is how CI and
the committed loopback run (`data/raw/phaseC_loopback.jsonl`, 18 configurations x 30
connections, 0 failures; `data/processed/phaseC_loopback_summary.csv`) were made. Loopback
proves that every configuration works end to end in the real stacks; it measures no link.

## Known differences from Phases A and B

- The DNP3 master in OpenDNP3 verifies the outstation's certificate chain but not its name
  (OpenDNP3 has no host-name check); the Modbus master verifies both.
- OpenDNP3 and pymodbus send no session tickets, so Phase C is full handshakes only.
