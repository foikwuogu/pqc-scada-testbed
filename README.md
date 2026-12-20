# PQC SCADA Link Test Bed

**Status: v1.0.0 (December 2026). Verified by the authors; revised after peer review (docs/RESPONSE_TO_REVIEWERS_R2.md).**
Zenodo DOI (v1.0.0): [10.5281/zenodo.25175790](https://doi.org/10.5281/zenodo.25175790). Changes: `CHANGELOG.md`.

Open test bed measuring what post-quantum TLS 1.3 (ML-KEM key exchange, ML-DSA certificates)
costs a secured SCADA poll (DNP3, Modbus/TCP) under IEC 62351-3-style mutual TLS, over the slow,
lossy links pipelines use: 9.6 / 19.2 kbps licensed radio, LTE-M, LTE Cat-1, private LTE,
licensed 450 MHz LTE, licensed microwave, GEO VSAT and LEO satellite.

- **Phase A (this release):** real handshakes with OpenSSL 3.6.1 (bytes per flight, CPU, heap),
  fed into a discrete-event TCP link model (time to first secured poll, failure share vs loss).
- **Phase B (kit included):** the same binary over real kernel TCP shaped by `tc netem`, on a
  Linux machine or a laptop + Raspberry Pi, to validate the model.
- **Phase C (kit included, `scada/`):** the real protocol stacks, OpenDNP3 (DNP3/TLS) and
  pymodbus (Modbus/TLS), over the same netem links, recording time to first poll, bytes, CPU
  and peak memory of both ends. **Run done (Dec 2026):** 9,660 connections in all 378 cells of
  `scada/cells.txt`, nine link profiles, 0-10 % loss, no timeouts, on a Windows PC with the Docker
  image (`docs/RUN_ANYWHERE.md`); two 10 % loss cells were rerun after a script fix (see
  `docs/LIMITATIONS.md`). Rows: `data/raw/phaseC_desktop-97dt35g.jsonl` and `phaseC_redo_*.jsonl`;
  summary: `data/processed/phaseC_summary.csv`; Fig. 6 and Table IV of the manuscripts.
- **Emulated-link run (`emulated/`, done):** real OpenSSL 3.5 handshakes, OpenDNP3 and pymodbus
  over seven link profiles (licensed microwave, private LTE, public LTE, LTE 450, 900 MHz 64 kbps
  and 12.5 kHz 19.2 kbps radio, GEO) through a user-space link emulator, with a 0-10 % loss sweep
  and mitigations (resumption, full chain, Nagle, initial window 20, OpenSSL 3.4 + oqs-provider).
  39,480 handshakes and 15,540 DNP3/Modbus connections, at least 30 per test case, on an x86-64
  cloud VM. Browse the results in the dashboard: open `dashboard/index.html` in a browser
  (one self-contained file, works offline), or, once the repository is public, at
  https://foikwuogu.github.io/pqc-scada-testbed/ (published by `.github/workflows/pages.yml`).
  See `emulated/README.md`.
- **Hardware phase (planned, v1.1.0):** Raspberry Pi 5 CPU and memory, laptop + Pi over Ethernet,
  and DNP3 / Modbus over a cabled private LTE link (srsRAN 4G + Open5GS, 900 MHz band 8 and
  450 MHz band 31). Build guide and commands: `docs/HARDWARE_GUIDE.md`; two-host runner
  `scada/run_cell_remote.sh` (`docker compose run --rm hw ...`). Release plan: `docs/ZENODO_V1.1.0.md`.

How each part of the project goal is covered, and the security checks: `docs/GOAL_AUDIT.md`.

## Headline results (from `paper/stats.json`)

| | ECDSA + X25519 | ECDSA + X25519MLKEM768 | ML-DSA-44 + X25519MLKEM768 |
|---|---|---|---|
| Full mutual-TLS handshake | 3.7 kB | 6.0 kB | 28.6 kB |
| First secured DNP3 poll, 9.6 kbps radio, no loss | 6.9 s | 9.7 s | 32.0 s |
| Same, LTE-M | 0.40 s | 0.46 s | 1.02 s |
| Same, GEO VSAT | 1.90 s | 1.94 s | 2.45 s |
| Resumed (stateful ticket), 9.6 kbps radio | 1.5 s | 5.3 s | 5.3 s |

Phase B (real Linux TCP over netem, 924 connections in 105 cells, `data/raw/phaseB_*.jsonl`):
measured / modelled time had a median ratio of 1.03 (bootstrap 95% CI 1.02-1.04, range 0.98-1.12)
without loss. ML-DSA-44 + X25519MLKEM768 on 9.6 kbps radio measured 28.5 s full duplex (n = 10);
fully post-quantum ML-KEM-768 28.2 s; ML-DSA-65 37.3 s and missed 30 s in 10 of 10; resumption with
a stateful ticket 4.0 s. At 5% loss 3 of 10 ML-DSA-44 attempts missed 30 s (Wilson CI 11-60%)
against 86% in the model. The two are contrasting estimates, not bounds on field performance.
Raspberry Pi run pending (steps: `docs/HARDWARE_GUIDE.md`).

Half-duplex emulation and sensitivity (1,510 connections over a user-space half-duplex, bursty-loss
emulator, `data/raw/emu_cloud.jsonl`; `code/11_sensitivity.py`): without loss the emulator matched the
half-duplex model for ML-DSA-44 (31.6 s vs 32.0 s on 9.6 kbps). Under loss the published model overstates
the tail; a variant with SACK recovery comes close. Failure shares for timeouts of 10/20/30/45/60 s are in
`data/processed/timeout_sensitivity.csv` and `data/processed/model_sensitivity.csv`. These are emulations,
not physical radio measurements.

Phase C (real OpenDNP3 and pymodbus over netem, 9,660 connections, `data/processed/phaseC_summary.csv`):
on 9.6 kbps radio the first secured DNP3 integrity poll took 5.1 s classical, 7.4 s with hybrid key
exchange, 26.2 s with ML-DSA-44 and 33.8 s with ML-DSA-65 (all 10 over 30 s); on the seven faster
profiles ML-DSA-44 added at most 0.54 s (LTE-M) and hybrid key exchange at most 60 ms.

With mutual TLS, OpenSSL's default stateless session ticket carries the client certificate:
4.4 kB per ticket with ML-DSA-44, against 79 bytes for a stateful ticket.

## Run it

Requirements: Linux, a C compiler, Python 3 (`pip install -r requirements.txt`), Node.js
(`npm ci`), CMake for Phase C, and
OpenSSL >= 3.5 headers and libraries (`openssl version`). For Phase B: root, iproute2 (`tc`),
the `sch_netem` kernel module.

```bash
make OPENSSL_PREFIX=/usr             # or the prefix of your OpenSSL >= 3.5 build
./code/01_run_phaseA.sh              # 44,800 handshakes, about 1 minute
python3 code/02_build.py             # summaries and link-model scenarios
./code/03_run_linkmodel.sh           # 16,200 model cells, about 10 s
python3 code/04_qa.py                # QA report; must end "ALL CHECKS PASSED"
python3 code/05_figures.py           # figures + paper/stats.json (add --final after verification)
python3 code/09_frame_check.py       # independent decoder checks the DNP3 / Modbus frames (39 checks)
./code/08_cpu_sensitivity.sh         # model with CPU time x1, x10, x50 (slower field processors)
python3 code/07_phaseB_summary.py    # Phase B (real Linux TCP over netem) vs model, adds to stats.json
python3 code/10_phaseC_summary.py    # Phase C (real OpenDNP3 / pymodbus over netem), adds to stats.json, Fig. 6
scada/build_opendnp3.sh              # Phase C: patched OpenDNP3 + DNP3 master/outstation (see scada/README.md)
node code/06_manuscript.js           # manuscripts from stats.json (add --final after verification)
```

Phase C on Windows, macOS or Linux (Docker, step by step): see `docs/RUN_ANYWHERE.md`.

Raspberry Pi, two hosts and real radio links (srsRAN private LTE): see `docs/HARDWARE_GUIDE.md`.

Phase B: see `phaseB/README.md`. Without root, use `phaseB/run_cell_userns.sh` / `phaseB/run_batch.sh` (unprivileged namespaces).

## Repository

```
code/      pqbench.c (handshake harness), linksim.c (link model), 01-06 pipeline, link_profiles.csv
data/raw/  phaseA_handshakes.jsonl, cert_sizes.jsonl, ENVIRONMENT.txt (Phase B results land here)
data/processed/  handshake_summary.csv, scenarios.txt, linkmodel.csv, qa_report.txt
paper/     stats.json, figures/, tables/, manuscript_TII.docx, manuscript_IJCIP.docx, references.md
phaseB/    run_netem.sh, shape_host.sh, compare.py, README.md
docs/      BUILD_SPEC, DESIGN, CODEBOOK, LIMITATIONS, LINK_PROFILES, VERIFY_CHECKLIST, NEXT_STEPS, PUBLISH_GUIDE,
           RUN_ANYWHERE, HARDWARE_GUIDE (Pi + srsRAN), ZENODO_V1.1.0
scada/     Phase C: OpenDNP3 + pymodbus over PQC TLS, netem cell runner, two-host runner, plan, summary
emulated/  Emulated-link run: its own harness (hs_bench, linkemu, Docker), results/ and figures/
dashboard/ index.html (results dashboard, open in a browser), build.py rebuilds it from emulated/results
scripts/   publish_gate.py, publish_github.py, zenodo_deposit.py, provenance.py
.github/   CI: build, sanitizers, QA, real-stack smoke test, gitleaks, shellcheck, bandit, cppcheck, audits
```

## Limitations

Read `docs/LIMITATIONS.md` first. In short: Phase A link timings are modelled; loss is
independent per packet; CPU figures come from an x86-64 server; link profiles are assumptions
anchored to public sources (`docs/LINK_PROFILES.md`).

## Security

See `SECURITY.md`. Every push runs the checks in `.github/workflows/ci.yml`.

## License and citation

Code: MIT (`LICENSE`). Data, figures and documents: CC BY 4.0 (`LICENSE-DATA`).
Cite with `CITATION.cff`. Authors: Friday Ogochukwu Ikwuogu (lead and maintainer), Ayodeji Olutosin Ejiade, Adedayo Adeyemi, Silas Abutu. Contact: fo.ikwuogu@gmail.com,
ORCID 0009-0009-2222-1318.
