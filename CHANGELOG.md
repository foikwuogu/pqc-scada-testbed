# Changelog

All notable changes to the PQC SCADA Link Test Bed. Versions match the GitHub tags and the versions
of Zenodo record 10.5281/zenodo.25175790.

## [1.1.0] - unreleased (hardware phase)

To be released with the Raspberry Pi and real-radio results. Release steps: `docs/ZENODO_V1.1.0.md`.

### Added
- `docs/HARDWARE_GUIDE.md`: Raspberry Pi and srsRAN private LTE build guide (bill of materials, Pi
  setup, laptop + Pi over Ethernet, srsRAN virtual LTE, cabled band 8 / band 31 LTE link with
  Open5GS), updated to the v1.0.0 repository (Docker image, OpenSSL 3.6.1, `code/link_profiles.csv`,
  Phase C commands).
- `scada/run_cell_remote.sh`: Phase C cells with the RTU and the master on two hosts joined by a real
  link (Pi over Ethernet, srsRAN, radio); records the RTU's own CPU seconds and peak memory and,
  with `PQ_IFACE`, the bytes on the link.
- `hw` service in `compose.yaml`: the same runner in the Docker image with host networking and a shared
  PKI in `certs-shared/`.
- `paper/zenodo_metadata_v1.1.0.json`: metadata for the v1.1.0 Zenodo version (has a VERIFY tag to
  fill in with what was actually run).
- `CHANGELOG.md` (this file).

### Changed
- `scada/summarize.py` joins the RTU host's CPU / memory line from `run_cell_remote.sh` to the
  master's cell. Output for the v1.0.0 files is byte-identical.
- `scripts/zenodo_deposit.py` refuses metadata that still contains a VERIFY tag.
- `scripts/checksums.py` also pins `data/raw/hardware/` and `data/processed/hardware/`, where the
  hardware results go (apart from the v1.0.0 records).
- `CITATION.cff` version corrected from 0.1.0 to 1.0.0 (released December 19, 2026).

### Results (to fill in)
- Raspberry Pi 5: Phase A handshake CPU / heap; Phase C on the Pi alone.
- Laptop master + Pi RTU over Ethernet with netem profiles.
- Cabled private LTE: band 8 (900 MHz) and band 31 (450 MHz).

## [1.0.0] - 2026-12-19

First release, cited by the IJCIP submission (manuscript IJCIP-D-26-01406).
Zenodo: https://doi.org/10.5281/zenodo.25175790. Git commit 95c06a6.

- Phase A: real TLS 1.3 handshakes in memory with OpenSSL 3.6.1 (44,800 handshakes, 112
  configurations) and a seeded discrete-event TCP link model.
- Phase B: the handshake harness over real Linux TCP and `tc netem` (924 connections), plus a
  half-duplex / burst-loss user-space emulator run (1,510 connections).
- Phase C: patched OpenDNP3 3.1.2 and pymodbus 3.16.3 over post-quantum TLS 1.3 and netem, nine link
  profiles, 378 cells, 9,660 connections; Docker image for Windows (WSL2), macOS and Linux.
- Emulated-link run with mitigations and the OpenSSL 3.4 + oqs-provider comparison (`emulated/`), and
  the results dashboard (`dashboard/`, GitHub Pages).
- Manuscripts (IJCIP, IEEE TII), responses to two review rounds, figures, tables, QA report.
