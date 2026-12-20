# Hardware guide: Raspberry Pi and srsRAN private LTE (v1.1 plan)

Version 2 of the build guide, December 20, 2026. The first version (December 10, 2026) was written
before this repository existed; this one matches the repository as of v1.0.0 plus the two-host
runner `scada/run_cell_remote.sh`. It is the plan for the **hardware phase**, whose results will go
into release **v1.1.0** (a new version of Zenodo record 10.5281/zenodo.25175790; see
[section 10](#10-results-into-v110)).

**Status:** nothing in this guide has been run on a Raspberry Pi or an SDR yet. Steps marked
**(unverified)** are estimates to check on the real hardware. The software parts it relies on, the
Docker image, the Phase C cell runner and the two-host runner, were run on x86-64 (the two-host
runner across two Linux network namespaces, December 20, 2026). Prices are in US dollars, approximate,
as of December 2026.

Contents: [1. What exists and what this adds](#1-what-exists-and-what-this-adds) ·
[2. Bill of materials](#2-bill-of-materials) ·
[3. Raspberry Pi setup](#3-raspberry-pi-setup) ·
[4. Step 1: Pi CPU and memory](#4-step-1-pi-cpu-and-memory-no-link) ·
[5. Step 2: laptop and Pi over Ethernet](#5-step-2-laptop-and-pi-over-ethernet) ·
[6. Step 3 (optional): srsRAN virtual LTE in software](#6-step-3-optional-a-real-lte-stack-over-a-virtual-radio) ·
[7. Step 4: cabled LTE link, 900 MHz and 450 MHz](#7-step-4-cabled-lte-link-at-900-mhz-and-450-mhz) ·
[8. Post-quantum crypto notes](#8-post-quantum-crypto-notes) ·
[9. Measurement checklist](#9-measurement-checklist) ·
[10. Results into v1.1.0](#10-results-into-v110) ·
[11. Open questions](#11-open-questions)

## 1. What exists and what this adds

| Part | Where | Done in v1.0.0 |
|---|---|---|
| Phase A: real handshakes in memory (OpenSSL 3.6.1), TCP link model | `code/` | yes, x86-64 server |
| Phase B: the handshake harness over real kernel TCP and `tc netem` | `phaseB/` | yes, 924 connections, x86-64 |
| Phase C: OpenDNP3 and pymodbus over post-quantum TLS 1.3 and netem | `scada/`, Docker image | yes, 9,660 connections, 9 profiles, Windows PC (WSL2) |
| Emulated-link run, incl. OpenSSL 3.4 + oqs-provider comparison | `emulated/` | yes, x86-64 cloud VM |
| **Pi CPU and memory**, Pi as the RTU | this guide, steps 1 and 2 | **no** |
| **Real radio link** (private LTE at 900 MHz and 450 MHz, cabled) | this guide, steps 3 and 4 | **no** |

The hardware phase answers what the software phases cannot: how much CPU and memory ML-DSA and
ML-KEM cost on a field-class ARM processor, and whether a real LTE radio link (scheduling, HARQ
retransmissions, a real core network) behaves like the netem profiles.

What changed since the first version of this guide:

- **One Docker image runs everything.** The Debian 13 virtual machine of the first version is no
  longer needed for the software runs: `docker compose` (see `docs/RUN_ANYWHERE.md`) gives the same
  image on Windows (WSL2), macOS, Linux and, in principle, a 64-bit Raspberry Pi. It contains
  OpenSSL **3.6.1** with native ML-KEM and ML-DSA, patched OpenDNP3 3.1.2, pymodbus 3.16.3,
  `bin/pqbench` and a test PKI.
- **The link profiles are fixed** in `code/link_profiles.csv` (nine, including `lte450` and
  `microwave-licensed`; sources in `docs/LINK_PROFILES.md`). The first version's guessed table is
  replaced by them.
- **Certificates come from the repository** (`scada/prep_certs.sh`: root, intermediate and leaf for
  ECDSA P-256, ML-DSA-44 and ML-DSA-65), not from hand-written `openssl req` loops.
- **The older-OpenSSL comparison is done** in `emulated/` (OpenSSL 3.4.8 + liboqs 0.16.0 +
  oqs-provider 0.12.0, `emulated/common/build_openssl34.sh`). On the Pi it is optional.
- **Two-host runs have a script:** `scada/run_cell_remote.sh` (and the `hw` service in
  `compose.yaml`) runs the same DNP3 / Modbus cells with the RTU on one machine and the master on
  another, over whatever link joins them, and writes rows that `scada/summarize.py` reads like
  any other Phase C rows.

### Roles and topology

The **RTU (outstation)** is the TLS server and sits at the field end; the **master** is the TLS
client at the control-centre end. This is how all phases already run (`scada/README.md`).

```
 Step 2:  [master: laptop] ---- Ethernet (+ netem on both ends) ---- [RTU: Pi]
 Step 3:  [master: main namespace] -- srsENB -- ZMQ "radio" -- srsUE -- [RTU: namespace rtu-lte]
 Step 4:  [master: laptop / mini PC] -- Open5GS + srsENB -- B210 -- coax + 60 dB -- LTE modem -- [RTU: Pi]
```

Only the Pi is measured for CPU and memory. The eNodeB, core and any netem run on the laptop or a
mini PC, so their load never lands on the Pi.

## 2. Bill of materials

The full build costs about $3,600 with a USRP B210, or about $1,700 with a cheaper SDR. Raspberry Pi
prices rose in 2026 because of memory costs: a Pi 5 4GB is $85 and an 8GB is $130
([Tom's Hardware, Oct 2026](https://www.tomshardware.com/raspberry-pi/component-shortages-drive-raspberry-pi-prices-up-by-up-to-23-percent-escalating-lpddr4-lpddr5-costs-trigger-the-third-price-hike-of-the-year)).

| Item | Qty | Approx. cost (USD) | Notes |
|---|---|---|---|
| [USRP B210](https://www.ettus.com/all-products/UB210-KIT/) SDR | 1 | 2,387 | 70 MHz to 6 GHz, covers 450 MHz and 900 MHz. The SDR srsRAN tests most. |
| Budget SDR instead: bladeRF 2.0 micro xA4 or LimeSDR Mini 2.0 | 1 | 400 to 550 (unverified) | Works with srsRAN through SoapySDR; less stable in srsRAN's Pi app note. |
| x86 mini PC for eNodeB and core | 1 | 400 to 700 (unverified) | 4+ cores, USB 3.0, Ubuntu 22.04 or 24.04. A spare laptop with USB 3.0 also works. |
| Raspberry Pi 5, 4GB | 2 | 170 | One RTU; the second is a spare or a Pi master for Pi-to-Pi runs. 4GB is enough. |
| Pi 5 27 W power supply, active cooler, 32 GB microSD | 2 sets | 65 (unverified) | The cooler matters: throttling distorts CPU timings. |
| [sysmoISIM-SJA5](https://shop.sysmocom.de/SIM/) programmable SIMs, 10-pack with ADM keys | 1 | 95 (EUR 80.92) | Programmed with pySim. The shop is closed Dec 20, 2026 to Jan 8, 2027. |
| USB PC/SC smart-card reader | 1 | 20 (unverified) | For writing the SIM keys. |
| LTE modem for the RTU: Quectel EG25-G (band 8) on a USB adapter | 1 | 100 (unverified) | For 450 MHz a band 31 module instead (section 7). |
| RF path: SMA cables, 2-way splitter, fixed attenuators (about 60 dB total, 2 W rated), DC block | 1 set | 150 to 250 (unverified) | Keeps the link cabled so nothing radiates. Rated down to 400 MHz. |
| Gigabit switch and Ethernet cables | 1 | 30 | Joins the Pis, laptop and mini PC. |
| Shielded RF box (optional) | 1 | 200 to 1,000 (unverified) | Only for antennas instead of cables. |

Every software part is free and open source: OpenSSL (Apache 2.0), OpenDNP3 (Apache 2.0, archived
upstream since 2022), pymodbus (BSD), srsRAN 4G (AGPLv3), Open5GS (AGPLv3), liboqs and oqs-provider
(MIT, optional).

## 3. Raspberry Pi setup

Use **Raspberry Pi OS Lite 64-bit (Trixie, Debian 13)**. It ships OpenSSL 3.5, which has ML-KEM,
ML-DSA and X25519MLKEM768 natively, so native builds work too. Use 64-bit: liboqs demoted 32-bit ARM
to tier 3, and the Docker image is built for arm64.

1. Flash the card with Raspberry Pi Imager. Hostname `rtu` (and `master` for a second Pi), SSH with a
   key, no Wi-Fi, so no traffic leaks onto another interface.
2. Update, install the tools, fix the clock speed, and quiet the system:
   ```bash
   sudo apt update && sudo apt full-upgrade -y
   sudo apt install -y git chrony tcpdump sysstat time iproute2
   echo performance | sudo tee /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor
   sudo systemctl disable --now bluetooth avahi-daemon ModemManager   # re-enable ModemManager on the RTU in step 4 if it drives the modem
   vcgencmd get_throttled   # must stay throttled=0x0 during runs
   ```
3. Give the wired port a static address on a test subnet, for example `10.10.0.2/24` for the RTU
   and `10.10.0.1/24` for the laptop:
   ```bash
   sudo nmcli con mod "Wired connection 1" ipv4.method manual ipv4.addresses 10.10.0.2/24
   sudo nmcli con up "Wired connection 1"
   ```
4. Sync time with chrony against the laptop or mini PC, so logs from both ends line up.
5. Install Docker Engine with Docker's instructions for Debian
   (https://docs.docker.com/engine/install/debian/), then `sudo usermod -aG docker $USER` and log out
   and in. Load netem once (it is only needed for shaped runs): `sudo modprobe sch_netem`.
6. Get the repository (public, no sign-in needed) and build the image:
   ```bash
   git clone https://github.com/foikwuogu/pqc-scada-testbed.git ~/pqc-scada-testbed
   cd ~/pqc-scada-testbed
   docker compose build          # builds OpenSSL 3.6.1 and OpenDNP3 for arm64: hours on a Pi (unverified)
   docker compose run --rm testbed check
   docker compose run --rm testbed smoke     # must end with "18 connections, 0 failed"
   ```
   The arm64 build has not been tried on a Pi. If it fails or is too slow, build the image on an
   arm64 machine (an Apple Silicon Mac) with `docker buildx build --platform linux/arm64`, or use the
   native build below.

**Native build instead of Docker** (uses the Pi's own OpenSSL 3.5 for everything):

```bash
sudo apt install -y build-essential cmake ninja-build libssl-dev python3-venv
openssl version                                   # 3.5.x
make OPENSSL_PREFIX=/usr                          # bin/pqbench, bin/linksim
OPENSSL_PREFIX=/usr scada/build_opendnp3.sh       # bin/dnp3-master, bin/dnp3-outstation
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python3 -c 'import ssl; print(ssl.OPENSSL_VERSION)'   # must be 3.5 or later
scada/check_env.sh
```

A native build measures OpenSSL 3.5 (Trixie) rather than the 3.6.1 of the other phases; record the
version in the results (section 9). Bytes on the wire are the same; CPU may differ slightly.

## 4. Step 1: Pi CPU and memory (no link)

The cheapest hardware result, and the one reviewers asked about: the same measurements as Phases A
and C, on the Pi's Cortex-A76.

**Phase A on the Pi** (handshake CPU and heap per configuration). `code/01_run_phaseA.sh` writes over
the committed x86-64 files in `data/raw/`, so move its output aside straight away:

```bash
ITERS=50 ./code/01_run_phaseA.sh                  # native build; about an hour (unverified)
mkdir -p data/raw/hardware
mv data/raw/phaseA_handshakes.jsonl data/raw/hardware/phaseA_handshakes_pi5.jsonl
mv data/raw/cert_sizes.jsonl data/raw/hardware/cert_sizes_pi5.jsonl
mv data/raw/ENVIRONMENT.txt data/raw/hardware/ENVIRONMENT_pi5.txt
git checkout data/raw/                            # restore the v1.0.0 files
```

With Docker the same works inside the container:
`docker compose run --rm testbed bash -c 'ITERS=50 ./code/01_run_phaseA.sh && mkdir -p data/raw/hardware && for f in phaseA_handshakes cert_sizes; do mv data/raw/$f.jsonl data/raw/hardware/${f}_pi5.jsonl; done && mv data/raw/ENVIRONMENT.txt data/raw/hardware/ENVIRONMENT_pi5.txt'`
(the container's `data/` is your `data/`, so run `git checkout data/raw/` afterwards too).

**Phase C on the Pi alone** (both ends on the Pi, real stacks over netem, CPU and peak memory of the
master and the outstation per cell). Start with the loopback smoke, then a subset:

```bash
# 18 configurations x 30 connections, both ends on 127.0.0.1 (pure CPU and memory, no link)
docker compose run --rm -e PQ_HOST=pi5-loopback -e PQ_SHAPE=0 testbed matrix scada/cells_loopback.txt
# one shaped cell, then the full plan (378 cells; a day or more on a Pi, unverified)
docker compose run --rm -e PQ_HOST=pi5 testbed cell dnp3 lte450 0 mldsa44 X25519MLKEM768 30
docker compose run --rm -e PQ_HOST=pi5 testbed matrix
docker compose run --rm -e PQ_HOST=pi5 testbed summarize data/raw/phaseC_pi5.jsonl --out data/processed/hardware/phaseC_pi5_summary.csv
```

The container writes `data/raw/phaseC_pi5-loopback.jsonl` and `data/raw/phaseC_pi5.jsonl`. Move them
into `data/raw/hardware/` when the runs are done
(`mkdir -p data/raw/hardware && mv data/raw/phaseC_pi5*.jsonl data/raw/hardware/`): the v1.0.0
analysis scripts and the dashboard read every `data/raw/phaseC_*.jsonl`, and hardware rows must not
change the v1.0.0 results. Both ends
share the Pi's four cores here, so this gives CPU and memory per connection, not a field topology;
step 2 separates the two ends.

## 5. Step 2: laptop and Pi over Ethernet

The Pi is the RTU, the laptop is the master, joined by one Ethernet cable or the switch. Link
profiles are put on the cable with netem on both ends, so every profile in
`code/link_profiles.csv` can be run with real Pi CPU at the RTU.

**1. One PKI on both hosts.** Each image build makes its own random test PKI, so export it once and
copy it to the other host. On the laptop:

```bash
docker compose run --rm -v "$PWD/certs-shared:/out" testbed bash -c "cp -r certs/. /out/ && chown -R $(id -u):$(id -g) /out"
scp -r certs-shared rtu:~/pqc-scada-testbed/
```

`certs-shared/` is ignored by git (it holds test private keys). Native builds use `certs/` the same
way: run `scada/prep_certs.sh` on one host and copy `certs/` to the other.

**2. Shape the cable** (skip for an unshaped Ethernet baseline). netem only shapes outgoing traffic,
so each host shapes its own direction. Use the interface names of your machines:

```bash
# laptop (master -> RTU direction)
sudo phaseB/shape_host.sh eth0 lte450 fwd 1        # profile lte450, 1 % loss
# Pi (RTU -> master direction)
sudo phaseB/shape_host.sh eth0 lte450 rev 1
# undo on both:  sudo tc qdisc del dev eth0 root
```

`shape_host.sh` sets rate, delay and loss but not the MTU. The netem runs of Phase C also set
MTU = MSS + 52 from `code/link_profiles.csv`: for `radio-9k6` and `radio-19k2` (MSS 536) set
`sudo ip link set eth0 mtu 588` on both hosts to match them (and back to 1500 afterwards); the other
profiles use MSS 1400, close to Ethernet's own.

On Windows, the laptop end runs in WSL2: shaping `eth0` inside WSL2 shapes WSL2's virtual adapter, and
the Pi must be reachable from WSL2 (WSL "mirrored" networking mode, or a Linux laptop) (unverified).
A Linux laptop, or the Intel Mac running an Ubuntu VM with a bridged adapter, is simpler.

**3. Run a cell.** The label is `PROFILE|lossL`; use a profile name that says it is the Pi run, for
example `pi-lte450`. Start the RTU first:

```bash
# Pi (RTU): stays up until Ctrl+C, then writes its own CPU / peak memory line
docker compose run --rm hw outstation dnp3 pi-lte450 1 mldsa44 X25519MLKEM768 data/raw/hardware/phaseC_pi-rtu.jsonl
# laptop (master): 30 connections to the Pi at 10.10.0.2; PQ_IFACE records the bytes on the cable
docker compose run --rm -e PQ_IFACE=eth0 hw master dnp3 pi-lte450 1 mldsa44 X25519MLKEM768 30 data/raw/hardware/phaseC_lab-master.jsonl 10.10.0.2
# then Ctrl+C on the Pi
```

Repeat for each signature (`ecdsa-p256`, `mldsa44`, `mldsa65`), group (`x25519`, `X25519MLKEM768`,
`MLKEM768`) and protocol (`dnp3`, `modbus`); the outstation has to be restarted for each, because it
serves one group and one certificate type. Natively the same commands are
`scada/run_cell_remote.sh outstation ...` and `scada/run_cell_remote.sh master ...`.

**4. Summarize both hosts together** (copy the Pi's file to the laptop first):

```bash
scp rtu:~/pqc-scada-testbed/data/raw/hardware/phaseC_pi-rtu.jsonl data/raw/hardware/
docker compose run --rm testbed summarize data/raw/hardware/phaseC_lab-master.jsonl data/raw/hardware/phaseC_pi-rtu.jsonl --out data/processed/hardware/phaseC_hw_summary.csv
```

`cpu_s_outstation` and `maxrss_kb_outstation` in that summary are the Pi's; the other columns are the
same as in the netem runs, with `netem_bytes_per_conn` counting the bytes on the interface named in
`PQ_IFACE`.

The handshake-only harness also runs across the two hosts, as described in `phaseB/README.md`
section 4 (`bin/pqbench server` on the Pi, `bin/pqbench client` on the laptop).

## 6. Step 3 (optional): a real LTE stack over a virtual radio

Before buying RF parts, srsRAN 4G can run a complete LTE link in software on one Linux machine: the
eNodeB and a software UE (srsUE) exchange radio samples over ZeroMQ instead of an SDR
([srsRAN ZMQ app note](https://docs.srsran.com/projects/4g/en/latest/app_notes/source/zeromq/source/index.html)).
TLS records then cross a real LTE user plane (scheduling, HARQ, GTP tunnel). This needs native Linux
(or a Linux VM), not Docker Desktop. srsRAN 4G is at release 23.11; it may not compile with the
newest compilers, in which case build it in an Ubuntu 22.04 container or VM (unverified).

```bash
sudo apt install -y build-essential cmake libfftw3-dev libmbedtls-dev \
  libboost-program-options-dev libconfig++-dev libsctp-dev libzmq3-dev
git clone https://github.com/srsRAN/srsRAN_4G.git && cd srsRAN_4G
cmake -B build && make -C build -j"$(nproc)"     # check that CMake finds libZEROMQ
sudo make -C build install && sudo srsran_install_configs.sh user

sudo ip netns add rtu-lte
sudo srsepc                                      # terminal 1: core (subscriber in user_db.csv)
srsenb --rf.device_name=zmq --rf.device_args="fail_on_disconnect=true,tx_port=tcp://*:2000,rx_port=tcp://localhost:2001,id=enb,base_srate=23.04e6"   # terminal 2
sudo srsue --rf.device_name=zmq --rf.device_args="tx_port=tcp://*:2001,rx_port=tcp://localhost:2000,id=ue,base_srate=23.04e6" --gw.netns=rtu-lte   # terminal 3
ping 172.16.0.2                                  # the UE (RTU side) gets 172.16.0.2
```

Then the two-host runner works across the namespaces, with the native build of section 3:

```bash
cd ~/pqc-scada-testbed
sudo -E env PATH="$PATH" ip netns exec rtu-lte scada/run_cell_remote.sh outstation dnp3 zmq-lte 0 mldsa44 X25519MLKEM768 data/raw/hardware/phaseC_zmq-rtu.jsonl
PQ_IFACE=srs_spgw_sgi scada/run_cell_remote.sh master dnp3 zmq-lte 0 mldsa44 X25519MLKEM768 30 data/raw/hardware/phaseC_zmq-master.jsonl 172.16.0.2
```

(`srs_spgw_sgi` is srsEPC's tunnel interface on the core side (unverified: check with `ip link`.)
ZMQ mode supports one eNodeB and one UE, and the eNodeB must be restarted after the UE detaches, so
restart all three for each batch. The ZMQ radio follows LTE timing but adds no radio impairments; loss
can be added with netem on `tun_srsue` inside `rtu-lte`. CPU numbers from this step are laptop
numbers, not Pi numbers.

## 7. Step 4: cabled LTE link at 900 MHz and 450 MHz

A 4G LTE link with srsRAN 4G 23.11 and the Open5GS core, cabled, at a 900 MHz band first and then
band 31 (450 MHz). LTE first, because commercial modems for those bands are LTE and srsRAN 4G works
well with them. Transmitting in licensed bands without a licence is illegal in the US (and in most
countries): **everything stays on coax through the attenuators.**

### Choosing the band

| Band | Frequencies (MHz) | US status | UE modem | Notes |
|---|---|---|---|---|
| Band 106 (US 900 MHz broadband) | UL 896-901, DL 935-940 | US utility 900 MHz LTE band, 3 MHz channels | Few modules (unverified) | Truest match for "900 MHz licensed" in the US, but not in srsRAN 4G's band table: needs a code patch. |
| Band 8 (900 MHz) | UL 880-915, DL 925-960 | Not a US band; cable only | Quectel EG25-G and most global modules | Easiest 900 MHz link, close to band 106. Use a 3 MHz cell (`n_prb = 15`) to match band 106. |
| Band 31 (450 MHz) | UL 452.5-457.5, DL 462.5-467.5 | Used by utilities abroad, e.g. the German energy sector ([Quectel LTE 450 paper](https://market.quectel.com/d/file/download/Quectel_LTE_450_WP_FINAL_for_Release.pdf)) | Quectel EC200S-EN (Cat 1), BG95-M4 (Cat M) | Cable only. In srsRAN 4G's band table (DL from 462.5 MHz at EARFCN 9870, [phy_common.c](https://github.com/srsran/srsRAN_4G/blob/master/lib/src/phy/common/phy_common.c)). Matches the `lte450` profile. |

Frequencies are from 3GPP TS 36.101; check them before configuring. Order: band 8 with a 3 MHz cell,
then band 31 (the project's real 450 MHz link), then band 106 if srsRAN can be patched for it. All use
one SDR, so switching is a configuration change.

### Wiring the RF path

1. USRP B210 `TX/RX` port to one side of a 2-way splitter, `RX2` port to the other side (FDD LTE sends
   and receives at the same time on two frequencies).
2. Splitter common port through about 60 dB of fixed attenuation and a DC block to the modem's main
   antenna port.
3. Terminate the modem's diversity port with a 50-ohm load, or attenuate it the same way.
4. Start with the lowest eNodeB TX gain and raise it until the modem attaches with RSRP around -80 to
   -90 dBm (unverified).

### Core network: Open5GS

Open5GS is maintained, has a web UI for subscribers and a 5G core for later. On the mini PC (Ubuntu),
following the Open5GS "your first LTE" tutorial:

```bash
sudo add-apt-repository ppa:open5gs/latest && sudo apt install -y open5gs
# mme.yaml: MCC 001, MNC 01 (test network); S1AP address 127.0.0.1 if the eNodeB runs on this box
```

srsEPC (one binary, a CSV subscriber file) is fine for a single modem too.

### SIM cards

1. Program each sysmoISIM-SJA5 with pySim using the ADM key from the card sheet: IMSI
   (001 01 xxxxxxxxxx), Ki and OPc.
2. Add the same IMSI, Ki and OPc as a subscriber in Open5GS (web UI, port 9999) or in srsEPC's
   `user_db.csv`.
3. Set the APN in Open5GS and on the modem (`AT+CGDCONT=1,"IP","internet"`).

### eNodeB: srsRAN 4G with the B210

Build srsRAN 4G from source with UHD on the mini PC. Key `enb.conf` lines:

```ini
[enb]
mcc = 001
mnc = 01
mme_addr = 127.0.0.1
n_prb = 15           # 3 MHz; 25 = 5 MHz (widest for band 31)
[rf]
device_name = uhd
device_args = type=b200,master_clock_rate=23.04e6
tx_gain = 50         # start low, cabled
rx_gain = 40
```

In `rr.conf` set `dl_earfcn`: band 8 is 3450-3799 (3600 = 942.5 MHz DL), band 31 is 9870-9919
(9895 = 465.0 MHz DL, 455.0 MHz UL). Both band starts are in srsRAN's band table.

### UE side on the RTU Pi

Plug the modem (on its USB adapter) into the RTU Pi. Most Quectel modules appear as a USB network
interface; bring it up with ModemManager (`sudo systemctl enable --now ModemManager`, then
`mmcli -m 0 --simple-connect="apn=internet"`) or Quectel's `quectel-CM`. Open5GS gives the modem an
address in 10.45.0.0/16 by default; add a route on the mini PC so the master reaches it, and check with
`ping` and `iperf3` before any TLS run.

**Band 31 UE, two options** (open question, section 11):
- **A band 31 modem** (Quectel EC200S-EN, Cat 1). Sold mainly for European LTE 450 networks; US stock
  may need an import order. Confirm B31 on the exact part's datasheet. Avoid Cat M: srsRAN 4G's eNodeB
  serves Cat M devices poorly (unverified).
- **srsUE on a second SDR** (bladeRF or LimeSDR, $400-550). Works on any band in srsRAN's table, so
  band 31 is certain. Run srsUE on a laptop, not the Pi, and route the RTU Pi through it over Ethernet,
  so srsUE's CPU load stays off the measured Pi.

### Running the cells over the radio link

Same commands as step 2, with no netem (the radio is the link) and a profile name that names the band
and cell width:

```bash
# Pi (RTU), behind the modem
docker compose run --rm hw outstation dnp3 b31-5mhz 0 mldsa44 X25519MLKEM768 data/raw/hardware/phaseC_b31-rtu.jsonl
# mini PC or laptop (master), next to the core
docker compose run --rm -e PQ_IFACE=ogstun hw master dnp3 b31-5mhz 0 mldsa44 X25519MLKEM768 30 data/raw/hardware/phaseC_b31-master.jsonl 10.45.0.2
```

(`ogstun` is Open5GS's user-plane interface, and 10.45.0.2 an example modem address; check both with
`ip addr` (unverified).) Log the radio state once per batch: `mmcli -m 0 --signal-setup=5` then
`mmcli -m 0 --signal-get` on the Pi (RSRP, RSRQ, SNR), plus the eNodeB's MCS and BLER from its console
(`t` in srsenb). Loss on a real link is not set by you: record it, and label the cell `loss0`.

The same netem profile, run in step 2 over Ethernet (`pi-lte450`), gives the direct
emulation-versus-radio comparison for `lte450`.

### Later: 5G instead of LTE

The srsRAN Project (5G NR gNodeB) works with the same B210 and the Open5GS 5G core; its development now
appears to continue as OCUDU under the Linux Foundation (release 26.10, October 2026). 5G needs a
5G-capable modem ($200-400, unverified) and 5G-band support at the wanted frequencies, so it waits until
the LTE results are in.

## 8. Post-quantum crypto notes

- **Native first.** OpenSSL 3.5 and later implement ML-KEM, ML-DSA and the hybrid groups
  `X25519MLKEM768` and `SecP256r1MLKEM768`. The Docker image uses OpenSSL 3.6.1, as in Phases A-C; the
  Pi's own OpenSSL is 3.5. Quick check on any host, with the repository's test PKI:
  ```bash
  openssl list -tls-groups | tr ':' '\n' | grep -i mlkem
  # RTU
  openssl s_server -accept 4433 -tls1_3 -cert certs/mldsa44/server.pem -key certs/mldsa44/server.key \
    -cert_chain certs/mldsa44/inter.pem -groups X25519MLKEM768:MLKEM768:X25519 -www
  # master: expect "Verification: OK", "Signature type: mldsa44", "Negotiated TLS1.3 group: X25519MLKEM768"
  openssl s_client -connect 10.10.0.2:4433 -tls1_3 -groups X25519MLKEM768 -CAfile certs/mldsa44/root.pem -brief </dev/null
  ```
  (Checked across two network namespaces with OpenSSL 3.6.1 on December 20, 2026.)
- **oqs-provider is optional.** On OpenSSL 3.5+ it switches off its own ML-KEM and ML-DSA. To add
  algorithms OpenSSL lacks: `WITH_OQS=1 scada/build_opendnp3.sh` builds liboqs 0.16.0 + oqs-provider
  0.12.0 (0.12.0 does not build against liboqs 0.17.0).
- **Older OpenSSL comparison** (OpenSSL 3.4 + liboqs + oqs-provider): already measured in `emulated/`.
  To repeat it on the Pi, use `emulated/common/build_openssl34.sh` (installs to `/opt/openssl-3.4`;
  unverified on arm64) and the `emulated/` harness. Both ends of a run must use the same stack.
- **Same key exchange set as Phase C:** `x25519`, `X25519MLKEM768`, `MLKEM768`; certificates
  `ecdsa-p256`, `mldsa44`, `mldsa65`; mutual TLS 1.3, no resumption (OpenDNP3 and pymodbus send no
  tickets).

## 9. Measurement checklist

For every batch, keep these next to the rows (one `data/raw/hardware/ENVIRONMENT_<host>.txt` per machine and link):

- Hardware and software: `uname -a`, Pi model and RAM (`cat /proc/device-tree/model`), `openssl version`,
  `docker image inspect pqc-scada-testbed:phasec --format '{{.Id}}'` or the native build, git commit
  (`git rev-parse HEAD`).
- Thermal state before and after: `vcgencmd measure_temp`, `vcgencmd get_throttled` (discard runs that
  are not `0x0`).
- Link: profile and loss for netem; band, EARFCN, `n_prb`, TX/RX gain, attenuation, RSRP/SNR for radio.
- Optional packet capture on both ends, to separate radio retransmissions from TLS overhead:
  `sudo tcpdump -i <if> -w run.pcap port 20001 or port 8802`, then `tshark -r run.pcap -q -z conv,tcp`.

What the scripts already record per cell: handshake and first-poll times per connection, failures,
CPU seconds and peak RSS of each end (GNU time), and bytes on the link (netem counters, or the
`PQ_IFACE` interface counters in two-host runs).

## 10. Results into v1.1.0

v1.0.0 (Zenodo 10.5281/zenodo.25175790) stays as it is: it is the version cited in the submitted
IJCIP manuscript. Hardware results go into **v1.1.0**, a new version of the same Zenodo record (it
gets its own DOI; the concept DOI links all versions).

1. All hardware files go under `data/raw/hardware/` and `data/processed/hardware/`; never overwrite or
   add to the v1.0.0 files in `data/raw/` (the v1.0.0 scripts read every `data/raw/phaseC_*.jsonl`).
2. Summaries: `scada/summarize.py` on the hardware files into `data/processed/hardware/`; then
   `python3 scripts/checksums.py` (it also covers the two `hardware/` folders) to refresh `SHA256SUMS`.
3. Fill in `CHANGELOG.md` (the v1.1.0 section is ready) and `paper/zenodo_metadata_v1.1.0.json`.
4. Release steps: `docs/ZENODO_V1.1.0.md`. Nothing is uploaded or published until the authors decide.

## 11. Open questions

- [ ] Band 31 UE: an imported band 31 modem (cheaper, if one can be found), or srsUE on a second SDR
      (about $400-550, certain to work)?
- [ ] Pi 5 only, or also a Pi 4 / Compute Module as a slower field-class point?
- [ ] Laptop for the master in step 2: a Linux machine is simplest; the Windows PC needs WSL2 mirrored
      networking (unverified).

Decided earlier (December 10, 2026): the testbed is in the United States; the budget including a USRP
B210 fits; the 450 MHz link is a real band 31 link, cabled; P-256 is a second classical baseline;
OpenDNP3 stays despite being archived; the OpenSSL 3.4 + oqs-provider comparison is in.

## Sources

[liboqs releases](https://github.com/open-quantum-safe/liboqs/releases) ·
[oqs-provider releases](https://github.com/open-quantum-safe/oqs-provider/releases) ·
[OpenSSL 3.5 release notes](https://openssl-library.org/news/openssl-3.5-notes) ·
[srsRAN 4G ZMQ app note](https://docs.srsran.com/projects/4g/en/latest/app_notes/source/zeromq/source/index.html) ·
[srsRAN 4G on Raspberry Pi 4](https://docs.srsran.com/projects/4g/en/latest/app_notes/source/pi4/source/index.html) ·
[srsRAN 4G release notes](https://docs.srsran.com/projects/4g/en/latest/general/source/2_release_notes.html) ·
[Raspberry Pi prices, Oct 2026](https://www.tomshardware.com/raspberry-pi/component-shortages-drive-raspberry-pi-prices-up-by-up-to-23-percent-escalating-lpddr4-lpddr5-costs-trigger-the-third-price-hike-of-the-year) ·
[USRP B210](https://www.ettus.com/all-products/UB210-KIT/) ·
[sysmocom SIM shop](https://shop.sysmocom.de/SIM/) ·
[Quectel LTE 450 paper](https://market.quectel.com/d/file/download/Quectel_LTE_450_WP_FINAL_for_Release.pdf) ·
[OpenDNP3 repository](https://github.com/dnp3/opendnp3) ·
[Docker Engine on Debian](https://docs.docker.com/engine/install/debian/)
