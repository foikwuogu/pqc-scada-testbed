# Phase B: measure on real kernels (Linux, WSL2, Raspberry Pi)

Phase B runs the same `pqbench` binary over real TCP, with each link profile emulated by
`tc netem`, so the modelled timings in Phase A can be checked.

## 1. Requirements

- Linux with root, `iproute2` (`tc`, `ip`) and the `sch_netem` module (`sudo modprobe sch_netem`).
- OpenSSL >= 3.5 with development headers. Check with `openssl version`. If your distribution is
  older, build OpenSSL into `/opt/openssl` and run `make OPENSSL_PREFIX=/opt/openssl OPENSSL_LIB=/opt/openssl/lib64`:
  ```bash
  curl -LO https://github.com/openssl/openssl/releases/download/openssl-3.6.1/openssl-3.6.1.tar.gz
  tar xf openssl-3.6.1.tar.gz && cd openssl-3.6.1
  ./Configure --prefix=/opt/openssl && make -j"$(nproc)" && sudo make install_sw
  ```
- Python 3 for `compare.py`.

## 2. One machine (Linux laptop, VM, or a single Pi)

```bash
make                                              # builds bin/pqbench and bin/linksim
sudo phaseB/run_netem.sh "radio-9k6 radio-19k2 lte-m geo-vsat" "0 1 5" 30
python3 phaseB/compare.py                         # writes data/processed/phaseB_vs_model.csv
```
A full run of the defaults takes hours on the radio profiles (each handshake there takes tens of
seconds). Start with one profile and 10 iterations to check the setup.

## 3. Windows (WSL2)

WSL2 runs a real Linux kernel, but `sch_netem` is not available in every WSL kernel build. Test
first with `sudo tc qdisc add dev lo root netem delay 10ms && sudo tc qdisc del dev lo root`.
If that fails, use a Linux virtual machine (Hyper-V or VirtualBox) instead; the steps are the
same as section 2.

## 4. Laptop + Raspberry Pi (two hosts)

Raspberry Pi = outstation (TLS server), laptop = SCADA master (TLS client), wired Ethernet
between them. Build on both (`make`), copy the `certs/` folder from one to the other so both use
the same PKI, then for each profile and loss rate:

```bash
# Pi (outstation)
sudo phaseB/shape_host.sh eth0 radio-9k6 rev 1
./bin/pqbench server --dir certs --sig mldsa44 --group X25519MLKEM768 --port 20000 --app dnp3
# laptop (master)
sudo phaseB/shape_host.sh eth0 radio-9k6 fwd 1
./bin/pqbench client --dir certs --sig mldsa44 --group X25519MLKEM768 --host <pi-address> \
    --port 20000 --app dnp3 --iters 20 --label "radio-9k6|loss1|stateless" >> data/raw/phaseB_pi.jsonl
# undo shaping on both:  sudo tc qdisc del dev eth0 root
```

To record Pi CPU and memory for the paper, run Phase A on the Pi itself:
`ITERS=50 ./code/01_run_phaseA.sh` and keep `data/raw/ENVIRONMENT.txt` with the results.

## 5. What netem cannot do

netem shapes each direction separately, so it cannot reproduce a half-duplex radio; the radio
results are a full-duplex lower bound. `compare.py` therefore compares against the model with half
duplex switched off.

## 6. Without root (unprivileged namespaces)

On machines without sudo but with unprivileged user namespaces (Ubuntu and Debian default):

```bash
phaseB/run_cell_userns.sh lte-m 1 mldsa44 X25519MLKEM768 0 stateless 10 data/raw/phaseB_me.jsonl
phaseB/run_batch.sh data/raw/phaseB_me.jsonl 150     # works through phaseB/cells.txt in time slices
python3 phaseB/compare.py data/raw/phaseB_me.jsonl
```
The December 2026 run used exactly these scripts; `data/raw/ENVIRONMENT_phaseB.txt` describes it.
