# Run the SCADA netem tests (Phase C) on Linux, Windows or macOS

Phase C runs the real DNP3 (OpenDNP3) and Modbus/TCP (pymodbus) stacks over post-quantum TLS 1.3,
across links shaped by Linux `tc netem`. netem is a Linux kernel feature, so on Windows and macOS
the tests run in a Linux container. One Docker image (`docker/Dockerfile`, driven by
`compose.yaml`) holds everything: OpenSSL 3.6.1 with native ML-KEM / ML-DSA, the patched
OpenDNP3 3.1.2, pymodbus 3.16.3, `bin/pqbench` and the certificates. The commands are the same on
all three systems; only the setup differs.

Results are written to `data/` in your copy of the repository, so they survive the container.

The repository is private for now, so `git clone` asks you to sign in: install the GitHub CLI and
run `gh auth login` first (then `gh repo clone foikwuogu/pqc-scada-testbed`), or download it from
GitHub with Code > Download ZIP and unpack it.

| Command (`docker compose run --rm testbed ...`) | What it does | Time |
|---|---|---|
| `check` | Says whether this machine can shape links with netem, and how to fix it if not | seconds |
| `smoke` | 18 real DNP3 / Modbus connections on loopback (no netem) | ~10 s |
| `netem-smoke` | 6 short cells over shaped private LTE and LTE 450 links, 1 % loss | ~1 min |
| `cell PROTO PROFILE LOSS SIG GROUP N` | One cell, rows appended to `data/raw/phaseC_docker-<cpu>.jsonl` | seconds to hours |
| `matrix` | The whole plan, `scada/cells.txt` (378 cells); stop with Ctrl+C and rerun to resume | many hours |
| `summarize` | Writes `data/processed/phaseC_summary.csv` from your rows | seconds |
| `bash` | A shell inside the container | |

PROFILE is a name from `code/link_profiles.csv` (radio-9k6, radio-19k2, lte-m, lte-cat1, geo-vsat,
leo, private-lte, lte450, microwave-licensed). SIG is ecdsa-p256, mldsa44 or mldsa65. GROUP is
x25519, X25519MLKEM768 or MLKEM768.

---

## Windows 10 / 11

Windows runs the container in WSL2, the Linux kernel built into Windows. The WSL2 kernel ships
netem as a module that must be loaded once after each restart.

1. **Install WSL2 with Ubuntu.** Open PowerShell as administrator and run:
   ```powershell
   wsl --install -d Ubuntu-24.04
   ```
   Restart when asked, open "Ubuntu 24.04" from the Start menu and choose a user name and password.
2. **Install Docker Desktop** from https://www.docker.com/products/docker-desktop/ (free for
   personal, education and small-business use). In Docker Desktop: Settings > General > "Use the
   WSL 2 based engine" on; Settings > Resources > WSL integration > turn on Ubuntu-24.04. Apply.
3. **Work inside Ubuntu**, not in PowerShell. Open the Ubuntu terminal and get the repository
   into the Linux file system (much faster than `/mnt/c`, and keeps Unix line ends):
   ```bash
   sudo apt update && sudo apt install -y git
   git clone https://github.com/foikwuogu/pqc-scada-testbed.git ~/pqc-scada-testbed
   cd ~/pqc-scada-testbed
   ```
4. **Load netem** (once after every Windows restart or `wsl --shutdown`):
   ```bash
   sudo modprobe sch_netem
   ```
   All WSL2 distributions and Docker Desktop share one kernel, so this also enables netem for the
   containers. From PowerShell the same is `wsl -d Ubuntu-24.04 -u root modprobe sch_netem`.
5. Continue with **[Run](#run-same-on-every-system)** below, in the Ubuntu terminal.

No Docker Desktop? Install Docker Engine inside Ubuntu instead
(`sudo apt install -y docker.io docker-compose-v2 && sudo usermod -aG docker $USER`, then close and
reopen the terminal); the steps are otherwise the same.

## macOS (Intel or Apple Silicon)

1. **Install Docker Desktop** from https://www.docker.com/products/docker-desktop/ and start it.
   Give it at least 4 CPUs and 8 GB of memory (Settings > Resources).
2. **Get the repository** in Terminal:
   ```bash
   git clone https://github.com/foikwuogu/pqc-scada-testbed.git ~/pqc-scada-testbed
   cd ~/pqc-scada-testbed
   ```
3. Continue with **[Run](#run-same-on-every-system)** below. The first command, `check`, tells
   you whether Docker Desktop's Linux VM has netem.
4. **If `check` reports `tc netem not available`**, use a full Ubuntu VM instead of Docker
   Desktop's VM. Multipass (free, open source) is the shortest way:
   ```bash
   brew install --cask multipass
   multipass launch 24.04 --name pqc --cpus 4 --memory 8G --disk 30G
   multipass shell pqc
   ```
   Inside the VM follow the **Linux** steps below. (Colima, `brew install colima docker
   docker-compose && colima start --cpu 4 --memory 8`, also works if its VM kernel has netem:
   load it with `colima ssh -- sudo modprobe sch_netem`, then run `check`.)

On Apple Silicon the image is built for arm64, and the results are tagged `docker-aarch64`.

## Linux (Ubuntu, Debian, Fedora, Raspberry Pi OS)

1. **Install Docker** (Ubuntu / Debian: `sudo apt install -y docker.io docker-compose-v2 git`,
   then `sudo usermod -aG docker $USER` and log out and in again).
2. **Load netem:** `sudo modprobe sch_netem` (add `sch_netem` to `/etc/modules` to keep it).
   Some cloud kernels leave it out; `sudo apt install linux-modules-extra-$(uname -r)` adds it on
   Ubuntu.
3. **Get the repository:**
   `git clone https://github.com/foikwuogu/pqc-scada-testbed.git && cd pqc-scada-testbed`
4. Continue with **[Run](#run-same-on-every-system)**.

The Ubuntu `sysctl` one-liner (`sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`) is
only needed when you run the scripts directly on Ubuntu 23.10+ without sudo and without Docker;
see [Without Docker](#linux-without-docker) below.

---

## Run (same on every system)

From the repository folder:

```bash
docker compose build                          # first time only: 10-20 minutes
docker compose run --rm testbed check         # must end with "READY: shaped (netem) runs will work."
docker compose run --rm testbed smoke         # must end with "18 connections, 0 failed"
docker compose run --rm testbed netem-smoke   # must end with "18 connections, 0 failed"
```

Then measure. Start with a single cell to see the timing, for example post-quantum DNP3 over
private LTE at 1 % loss, 30 connections:

```bash
docker compose run --rm testbed cell dnp3 private-lte 1 mldsa44 X25519MLKEM768 30
docker compose run --rm testbed cell dnp3 private-lte 1 ecdsa-p256 x25519 30     # classical baseline
docker compose run --rm testbed summarize
```

`data/processed/phaseC_summary.csv` then has, per cell, the median handshake and first-poll times,
failures with a 95 % interval, bytes on the wire, CPU and peak memory of both ends, and the slowdown
against the classical cell.

The full plan:

```bash
docker compose run --rm testbed matrix        # 378 cells; the 9.6 / 19.2 kbps radio cells take hours
docker compose run --rm testbed summarize
```

`matrix` is resumable: progress marks are kept in `data/raw/phaseC_progress_docker-<cpu>/`, so after
Ctrl+C, a reboot or a closed laptop lid, run the same command again and it continues. On Windows,
run `sudo modprobe sch_netem` again after a restart before resuming.

Options, passed with `-e`, for example `docker compose run --rm -e PQ_POLLS=10 testbed cell ...`:
`PQ_POLLS` (polls per connection, default 5), `PQ_TIMEOUT_MS` (per connect / request, default
60000), `PQ_HOST` (tag in the output file name, default `docker-<cpu>`).

## Troubleshooting

| Message | Fix |
|---|---|
| `tc netem not available` in `check` | Load the module on the machine that runs Docker: Linux / WSL2 `sudo modprobe sch_netem`; macOS see step 4 of the macOS section |
| `cannot create network namespaces in this container` | Run through `docker compose` (it sets `privileged: true`), or add `--privileged` to `docker run` |
| `bash\r: No such file or directory` or `$'\r': command not found` | The scripts got Windows line ends. Clone inside WSL (step 3 of Windows) or run `git config --global core.autocrlf input` and clone again. `.gitattributes` and the image build also correct this |
| `docker: command not found` in Ubuntu on Windows | Docker Desktop > Settings > Resources > WSL integration > turn on your Ubuntu |
| Build stops while cloning OpenSSL or OpenDNP3 | Network or proxy problem; run `docker compose build` again (finished steps are cached) |
| Cells on radio-9k6 / radio-19k2 report failures | Expected for large ML-DSA chains at higher loss: the 60 s timeout is part of the measurement |

## Linux without Docker

Needs OpenSSL >= 3.5 (Ubuntu 24.04 ships 3.0, so build 3.6.1), CMake and Python 3.

```bash
sudo apt install -y build-essential cmake ninja-build git iproute2 time python3-venv
git clone -q --depth 1 --branch openssl-3.6.1 https://github.com/openssl/openssl.git /tmp/openssl
(cd /tmp/openssl && ./Configure --prefix=/opt/openssl --libdir=lib no-docs no-tests && make -j"$(nproc)" && sudo make install_sw)
export LD_LIBRARY_PATH=/opt/openssl/lib PATH=/opt/openssl/bin:$PATH   # Python's ssl then loads 3.6.1
make OPENSSL_PREFIX=/opt/openssl
OPENSSL_PREFIX=/opt/openssl scada/build_opendnp3.sh
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
scada/prep_certs.sh
sudo modprobe sch_netem
sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0   # Ubuntu 23.10+ only, unless you use sudo below
scada/check_env.sh
scada/run_cell_userns.sh dnp3 private-lte 1 mldsa44 X25519MLKEM768 30 data/raw/phaseC_$(hostname).jsonl
scada/run_matrix.sh data/raw/phaseC_$(hostname).jsonl
python3 scada/summarize.py data/raw/phaseC_$(hostname).jsonl
```

Instead of the `sysctl` line you can run the two `scada/run_*` scripts with
`sudo -E env PATH="$PATH" ...`; as root they use a plain network namespace.

## What was tested

On 18 December 2026 the image was built from this repository and run (x86-64): `check`, `smoke`
(18 connections, 0 failed), `netem-smoke` (18 connections, 0 failed), single cells on radio-9k6,
radio-19k2, leo and lte-cat1 at 0-5 % loss, a resumed `matrix`, a Phase B cell, and the non-root
user-namespace path. The netem runs used an Ubuntu 24.04 kernel (6.8.0-155-generic) in an emulated
VM, so their timings are not measurements. Docker Desktop on Windows and macOS was not tested
directly: the WSL2 kernel configuration ships `sch_netem` as a module (`CONFIG_NET_SCH_NETEM=m`),
hence the `modprobe` step.
