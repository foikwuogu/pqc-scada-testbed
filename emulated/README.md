# Emulated-link run: real TLS, DNP3 and Modbus stacks over seven link profiles

> Part of the PQC SCADA Link Test Bed (see the [top-level README](../README.md)). This folder is a
> self-contained test bed: real OpenSSL 3.5 handshakes (`hs_bench`), patched OpenDNP3 3.1.2 and
> pymodbus 3.16.3, run over a user-space link emulator (`common/linkemu.py`) because the host had no
> `sch_netem`. Run on an x86-64 cloud VM, December 2026: 39,480 TLS handshakes and 15,540 DNP3/Modbus
> connections, at least 30 repetitions per test case. Results are in [results/](results/); browse
> them in the [dashboard](../dashboard/index.html). Run all commands below from this folder.

An open, automated testbed that measures what post-quantum TLS 1.3 costs SCADA traffic
on the links that actually reach field devices.

* **Key exchange:** X25519 and ECDHE P-256 (classical baselines), X25519MLKEM768 (hybrid), ML-KEM-768 (pure)
* **Certificates:** ECDSA P-256, ML-DSA-44, ML-DSA-65 (mutual TLS, as IEC 62351-3 and the Modbus/TCP Security spec require)
* **Traffic:** a bare TLS handshake tool (`hs_bench`), DNP3/TLS (OpenDNP3) and Modbus/TLS (pymodbus)
* **Links:** licensed microwave, private LTE, public LTE, LTE 450, 900 MHz 64 kbps and 12.5 kHz 19.2 kbps
  licensed narrowband radio, GEO satellite, each at its nominal loss and over a 0–10 % loss sweep
* **Mitigations:** PSK session resumption, full chain vs leaf only, Nagle on/off, TCP initial window 10 vs 20,
  and OpenSSL 3.5 native PQC vs OpenSSL 3.4 + liboqs/oqs-provider
* **Metrics:** time to first response, handshake time, poll latency, bytes and packets on the wire,
  CPU time and peak heap per handshake, share answered within 10 s / 30 s / at all

Everything is free and open source and runs in software on one machine (phase 1). The same scripts
drive two Raspberry Pis and a real srsRAN link later (phase 2).

**Results of the published run:** [`results/handshake/summary.md`](results/handshake/summary.md),
[`results/scada/summary.md`](results/scada/summary.md), figures in [`results/figures/`](results/figures/)
(PDF + PNG, and the CSV behind every figure in `results/figures/data/`).

## Quick start

### Any laptop with Docker (macOS Intel or Apple Silicon, Windows 11, Linux)

```bash
docker build -f docker/Dockerfile -t pqc-scada-testbed .         # ~15 min: OpenSSL 3.5, liboqs, oqs-provider, OpenDNP3
docker run --rm --privileged -e QUICK=1 -v "$PWD/results-quick:/testbed/results" pqc-scada-testbed   # ~10 min check
docker run --rm --privileged -v "$PWD/results:/testbed/results" pqc-scada-testbed                    # full run, 3-4 h
```

On Windows PowerShell write `-v "${PWD}/results:/testbed/results"`. `--privileged` lets the container
create network namespaces and TUN devices for the link emulator. Docker Desktop runs a Linux VM, so the
emulation is identical on every host OS.

### Linux (Ubuntu 24.04, Debian 13, or WSL2)

```bash
sudo apt install build-essential cmake ninja-build git iproute2 python3-venv perl time zip
sudo make deps          # OpenSSL 3.5.10 + liboqs 0.16.0 + oqs-provider 0.12.0 + patched OpenDNP3 3.1.2 -> /opt/pqc
make build certs        # hs_bench, DNP3 master/outstation, Python venv, test PKIs
make smoke              # loopback: every protocol x key exchange x certificate (no root needed)
sudo make ossl34        # optional: OpenSSL 3.4 + oqs-provider backend for the comparison
sudo -E make all        # the whole experiment, summaries, figures and the Zenodo package
```

`make quick` runs a 10-minute version. `make figures`, `make summaries` and `make zenodo` rebuild
outputs from an existing `results/` folder without rerunning anything.

## What one command does

`scripts/run_all.sh` (called by `make all` and by the Docker image):

| Step | What | Samples per test case |
|---|---|---|
| 1 | Handshake matrix, low-latency links (microwave, private LTE, public LTE, LTE 450), nominal loss, **one cell at a time** | 100 |
| 2 | Handshake loss sweep 0/1/2/5/10 %, low-latency links | 30 |
| 3–4 | DNP3 + Modbus, low-latency links: all 12 combinations at nominal loss, 5 combinations in the loss sweep | 30 connections |
| 5 | Handshake + DNP3/Modbus, narrowband radios and GEO, nominal + sweep, in parallel | 30 (40 for the 12.5 kHz radio at nominal loss) |
| 6 | Mitigations and crypto backend at nominal loss, each beside a fresh baseline cell | 50 fast links, 30 slow links |
| – | `handshake/summarize.py`, `scada/summarize_scada.py`, `analysis/make_figures.py`, `scripts/package_zenodo.sh` | |

Every test case has at least 30 repetitions. Low-latency profiles run alone because CPU contention
on the host shows up directly in their 10–50 ms timings; narrowband-radio and GEO cells are dominated by
serialisation and propagation delay, so they run in parallel. Within a cell, combinations are interleaved
in shuffled batches of five, and every cell records its loss seed.

## Repository layout

```
profiles.json             link profiles; every assumed value is listed in the profile's "guess" array
common/
  build_stack.sh          OpenSSL 3.5 + liboqs + oqs-provider + patched OpenDNP3 into /opt/pqc
  build_openssl34.sh      OpenSSL 3.4 + liboqs + oqs-provider into /opt/openssl-3.4 (comparison backend)
  env.sh                  source before running anything (PQC_OQS=0: native OpenSSL only, the default)
  make_certs.sh           ECDSA P-256 / ML-DSA-44 / ML-DSA-65 PKIs (root + RTU + master)
  linkemu.py              user-space link emulator (rate, delay, jitter, loss, half duplex, per-packet airtime)
  netem.sh                the same profiles with tc netem, for real hosts and Raspberry Pis
  netns_setup.sh          master/RTU network-namespace pair
handshake/
  src/hs_bench.c          TLS 1.3 handshake client/server: timing, CPU, heap, bytes; --resume, --send-root, --nagle
  run_bench.py            handshake matrix, loss sweep and mitigation variants -> results/handshake/raw.csv
  summarize.py            summary.csv, summary.md, slowdown_ci.csv
scada/
  dnp3/                   DNP3/TLS master and outstation on OpenDNP3
  modbus/                 Modbus/TLS master and RTU on pymodbus (pqc_tls.py selects groups and sigalgs)
  patches/                OpenDNP3 3.1.2 patch: group/sigalg selection, TCP_NODELAY, leaf-only chain
  run_scada.py            DNP3 + Modbus over the profiles, nominal + loss sweep -> results/scada/raw.jsonl
  summarize_scada.py      summary.csv, summary.md
  run_local_matrix.sh     loopback smoke test (make smoke)
analysis/make_figures.py  all figures, PDF + PNG + CSV
scripts/run_all.sh        the whole experiment
scripts/package_zenodo.sh data deposit in dist/ (uploads nothing)
docker/Dockerfile         one image for everything
zenodo/                   data README, data licence, Zenodo metadata
```

## Link profiles

`master` = TLS client (control centre), `rtu` = TLS server (field device). On cellular links the RTU is
the handset, so the radio uplink is `rtu_to_master`. Delay is one-way.

> **Assumed values.** Each profile in `profiles.json` has a `guess` array that names every field that is
> an assumption rather than a measurement or datasheet value, and a `sources` array for the rest. Replace
> the guessed fields with your own field measurements before quoting results as representative of a real
> link. The table marks them with *(assumed)*.

| Profile | RTU→master | master→RTU | One-way delay | Nominal loss | Basis |
|---|---|---|---|---|---|
| `microwave_licensed` | 100 Mbps *(assumed)* | 100 Mbps *(assumed)* | 0.5 ms *(assumed)* | 0 % *(assumed)* | near-ideal reference for licensed 6–11 GHz PtP |
| `private_lte` | 9.8 Mbps | 43 Mbps | 6 ms *(assumed reading of 11.6 ms as RTT)* | 0 % | srsRAN eNB + srsEPC measurement ([WONS 2023][wons]) |
| `lte_public` | 8 Mbps | 30 Mbps *(assumed)* | 30 ms *(assumed)* | 0.1 % *(assumed)* | US upload 6.8–14.4 Mbps ([Opensignal 2025][os]) |
| `lte450` | 1 Mbps *(assumed)* | 4 Mbps *(assumed)* | 25 ms *(assumed)* | 0.1 % *(assumed)* | narrow 1.4–5 MHz LTE 450 carriers ([u-blox][ublox]) |
| `radio900_25k` | 64 kbps *(assumed)* | shared, half duplex | 20 ms + 15 ms keying/packet *(assumed)* | 0.5 % *(assumed)* | 25 kHz licensed radio: 40/80/120 kbps over the air ([GE MDS Orbit][mds]) |
| `radio_12k5` | 19.2 kbps | shared, half duplex | 20 ms + 20 ms keying/packet *(assumed)* | 1 % *(assumed)* | 12.5 kHz 9.6–20 kbps, 25 kHz legacy 19.2 kbps ([GE MDS Orbit][mds]) |
| `satellite_geo` | 3 Mbps *(assumed)* | 20 Mbps *(assumed)* | 300 ms | 0.5 % *(assumed)* | ~600 ms minimum GEO RTT ([Kachooei et al., LCN 2023][lcn]); no TCP accelerator |

Jitter and queue sizes are assumed for every profile. The narrowband radios are half duplex with a fixed
per-packet keying time, which `linkemu.py` models and tc netem cannot.

[os]: https://insights.opensignal.com/reports/2025/06/usa/mobile-network-experience
[wons]: https://dl.ifip.org/db/conf/wons2023/wons2023/1570863894.pdf
[ublox]: https://www.u-blox.com/en/technologies/lte-450
[mds]: https://www.gevernova.com/grid-solutions/sites/default/files/resources/products/brochures/mds/GEA35829-MDS-Orbit-Licensed-Solutions-Brochure-0825.pdf
[lcn]: https://web.cs.wpi.edu/~claypool/papers/search-lcn-23/paper.pdf

## Method and validity controls

* **Full handshakes, mutual TLS 1.3, no resumption, no 0-RTT** in the baseline (resumption is a separate variant).
* **Exact pinning:** each side offers only the group and signature algorithm under test, so a mismatch fails instead of falling back.
* **Leaf-only chains** (`SSL_MODE_NO_AUTO_CHAIN`): by default OpenSSL also sends the root from its verify store, 4–6 KB extra per side with ML-DSA. The `fullchain` variant measures that cost.
* **Session tickets off** in the baseline: OpenSSL's default two tickets each carry the client certificate (+8.7 KB with ML-DSA-44).
* **TCP_NODELAY on both ends:** Nagle plus delayed ACK costs one round trip with ML-DSA flights and ~40 ms per DNP3 poll. The `nagle` variant measures it.
* **oqs-provider off** unless a test needs it (it adds ~15 ms per TLS context). All main results use OpenSSL 3.5's native ML-KEM and ML-DSA.
* **Statistics:** medians with 95 % bootstrap confidence intervals (2,000 resamples). A slowdown whose interval includes 1.00 is reported as not significant (n.s.) rather than as a speed-up or slow-down. This matters on licensed microwave, where the whole exchange takes ~10 ms and emulator scheduling jitter on a shared VM is a few ms.
* **Threshold metrics:** share answered within 10 s, within 30 s and at all (60 s timeout per handshake; 60–180 s per request for DNP3/Modbus, by link). Medians close to 10 s make the 10 s share jumpy, so ECDF figures show the full distribution.
* **CPU and peak heap** are measured with the thread CPU clock and OpenSSL's allocator hooks **on the host that ran the experiment** (for the published run, an x86-64 cloud VM, recorded in `results/*/run_meta.jsonl`). They are **not Raspberry Pi figures**: they compare algorithms, they do not predict field-device cost. DNP3/Modbus rows add whole-process CPU and peak RSS per combination from GNU `time`.

* **DNP3 master task start timeout raised.** OpenDNP3 drops a queued master task that cannot start within 10 s (`taskStartTimeout`). On the 19.2 kbps radio the master's start-up exchanges after a large ML-DSA handshake can take longer, and the first integrity poll then failed with `FAILURE_START_TIMEOUT` although the TLS session was fine (an earlier run lost up to 5 of 30 connections per cell this way). The master now uses the request timeout for this too; raising the outstation's confirm timeouts did not help. Field masters on narrowband links need the same setting.
* **Spurious retransmissions on half-duplex radios.** Even at 0 % loss, ACKs queued behind the other direction's flight can arrive after the TCP retransmission timer fires. `handshake/summary.md` section 5 reports the share of handshakes affected; it explains why the share answered within 10 s on the 12.5 kHz radio is not monotonic in loss.

## Known limits

* **Emulated links.** The cloud host used for the published run has no `sch_netem`, so all links go through `common/linkemu.py`, which reproduces netem's model (per-packet loss, rate, delay, jitter, drop-tail queue) and adds half duplex and per-packet airtime. Being Python, it adds roughly 1–3 ms per exchange. Still to do: repeat a subset with tc netem on a Debian 13 VM (`common/netem.sh`) and compare medians.
* **Independent loss.** Loss is independent per packet, like `netem loss X%`. Real radio loss is bursty; `linkemu.py` supports a Gilbert–Elliott model through a `gilbert_elliott` block in a profile, not used here.
* **No intermediate CA** is modelled; chains are root + leaf.
* **Satellite** has no performance-enhancing proxy.
* **Resumption** uses stateless tickets. With mutual TLS each ticket carries the client certificate, so a resumed ClientHello is ~6 KB with ML-DSA-44. Stateful (server-cached) tickets would be smaller but need a shared session cache.
* **OpenDNP3 3.1.2** is archived (2022). It builds with GCC 13 and OpenSSL 3.5 with deprecation warnings. Its TLS client verifies the chain but not the hostname.
* **Phase 2** (two Raspberry Pi 5 boards, srsRAN band 8 then band 31 / LTE 450) is not part of these results.

## Raspberry Pis or two Linux hosts (phase 2)

On Raspberry Pi OS Trixie / Debian 13 the system OpenSSL is already 3.5:

```bash
SKIP_OPENSSL=1 PREFIX=/usr/local common/build_stack.sh       # oqs-provider + OpenDNP3 only
make -C handshake/src OPENSSL_PREFIX=/usr
sudo common/netem.sh apply eth0 radio900_25k rtu            # on the RTU Pi
sudo common/netem.sh apply eth0 radio900_25k master         # on the master Pi
```

Then run `hs_bench server` / `hs_bench client`, or the DNP3/Modbus programs, as `run_bench.py` and
`run_scada.py` do. Add the Pis' addresses to the certificates with `SAN_EXTRA="IP:..." common/make_certs.sh`.

## Versions

| Component | Version |
|---|---|
| OpenSSL | 3.5.10 LTS (native ML-KEM, ML-DSA, X25519MLKEM768) |
| liboqs / oqs-provider | 0.16.0 / 0.12.0 (0.12.0 does not build against liboqs 0.17.0) |
| Comparison backend | OpenSSL 3.4.8 + liboqs 0.16.0 + oqs-provider 0.12.0 |
| OpenDNP3 | 3.1.2 + `scada/patches/opendnp3-3.1.2-pqc.patch` |
| pymodbus / Python | 3.16.3 / 3.12 or newer (published run: 3.13; Docker image: 3.12) |
| matplotlib / NumPy | 3.11.2 / 2.5.5 |

## Licence and citation

Code: MIT, as the rest of the repository ([../LICENSE](../LICENSE); [third-party notes](NOTICE)).
Data and figures: CC BY 4.0 ([zenodo/LICENSE-DATA](zenodo/LICENSE-DATA)). How to cite: [../CITATION.cff](../CITATION.cff).
Contributions: [CONTRIBUTING.md](CONTRIBUTING.md).
