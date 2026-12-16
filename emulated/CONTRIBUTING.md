# Contributing

Thanks for helping. This testbed is meant to be rerun and extended by others, so the main rule is:
**every number in a figure or table must come from a script in this repository and a raw file in `results/`.**

## Before you open a pull request

```bash
make check            # Python byte-compiles, shell scripts parse
make build certs smoke   # loopback: all protocols x key exchanges x certificates connect
sudo -E make quick    # 10-minute run over two links; inspect results-quick/
```

## Kinds of contributions that help most

* **Field data for link profiles.** Replace a field listed in a profile's `guess` array in `profiles.json`
  with a measurement, remove it from `guess`, and add the source to `sources` and to the README table.
  Say how it was measured (tool, duration, time of day, location type).
* **New link profiles** (e.g. 450 MHz narrowband, LEO satellite, Wi-SUN mesh). Add the profile, cite the basis,
  mark every assumed value in `guess`.
* **New algorithms or mitigations.** Add a key-exchange name to `ALL_KEMS` in `handshake/run_bench.py` and
  `GROUPS` in `scada/modbus/pqc_tls.py` / `scada/dnp3/common.h`, or a variant to `VARIANT_FLAGS`.
* **Hardware runs** (Raspberry Pi, real radios) with `common/netem.sh` or real links. Put them in a new
  results folder and record the hardware in `run_meta.jsonl`.

## Conventions

* Keep the validity controls in the README (exact algorithm pinning, leaf-only chains, tickets off,
  TCP_NODELAY) unless the change is a deliberate, labelled variant.
* Do not commit private keys (`certs/` is ignored; `make certs` regenerates them) or scratch results.
* Python: standard library only in the runners and summarisers; matplotlib/NumPy only in `analysis/`.
* Shell: `bash`, `set -euo pipefail`.
* Report results as medians with confidence intervals; do not call a difference a speed-up when its
  interval includes 1.00.

## Licence

By contributing you agree that your code is licensed under the MIT License and your data under CC BY 4.0,
as the rest of the repository.
