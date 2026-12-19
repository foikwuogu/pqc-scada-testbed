---
title: "Response to Reviewers (second round)"
subtitle: "Post-Quantum TLS for SCADA Polling over Narrowband Radio, Cellular and Satellite Links"
---

We thank the reviewer for a second careful report. We address the six major comments below.
Section, table and figure numbers refer to the revised manuscript. All new numbers are generated
from the committed data by `code/11_sensitivity.py` and written to `paper/stats.json`.

# Summary of changes

1. **Half-duplex and bursty-loss emulation on real TCP** (new Section III-F, Section IV-I). 1,510
   connections of the Phase B harness ran over a user-space emulator that shares one channel between
   both directions, charges airtime for lost frames, adds radio framing and optional turnaround time,
   and applies independent or bursty (Gilbert) loss. We call this emulation throughout, never physical
   validation.
2. **"Bound" language removed.** The model and the emulations are now described as contrasting
   estimates, in the reviewer's words (Abstract, Sections IV-D, IV-G, VI, Table III).
3. **Model sensitivity analysis.** Seven model variants (SACK recovery, bursty loss, no airtime for
   lost packets, SACK and no airtime, 20 ms turnaround, initial window 4, minimum RTO 1 s), each
   compared with real-TCP emulation (Section IV-I, Table V). The model is now presented as an
   intentionally simplified approximation of TCP (Section III-B).
4. **Timeout sensitivity.** Every model and measured result at 10, 20, 30, 45 and 60 s (Fig. 7,
   Table V, `data/processed/timeout_sensitivity.csv`, `data/processed/model_sensitivity.csv`).
5. **Statistics.** 30 connections per lossy cell on the 9.6 and 19.2 kbps radios in the emulation;
   Wilson intervals throughout; upper limits instead of "zero failures"; model and measurement
   uncertainty separated; effect sizes as ratios of medians with bootstrap intervals.
6. **Reproducibility.** SHA256SUMS for every raw record and derived table; a CI step that verifies
   the checksums and regenerates the Phase C tables from the raw data; flight counting explained.

# Point-by-point response

## Major Comment 1: Insufficient physical validation

We agree that no physical radio, cellular or satellite link was used, and the revision says so
plainly in the Limitations (Section VI): "no physical radio, cellular or satellite link and no
hardware-in-the-loop equipment was used." Physical radios were not available for this revision, so
we followed the reviewer's alternative and strengthened the model validation with a half-duplex
emulator and burst-loss scenarios, without describing them as physical validation.

*What was added.* The Phase B harness (real OpenSSL 3.6.1, real Linux TCP with CUBIC, SACK and
timestamps) now also runs over a user-space emulator that holds a TUN device in each of two network
namespaces (Section III-F). Unlike netem it puts both directions on one transmitter, as a half-duplex
radio does; it charges airtime for lost frames; it adds 8 bytes of framing and, optionally, a 20 ms
turnaround per packet; and it can apply bursty loss (a two-state Gilbert chain with the same mean
loss and a mean burst of three packets). We ran 1,510 connections: four configurations on both
narrowband radios at 0, 1, 2, 5% independent loss and 2, 5% bursty loss, 30 connections per lossy
cell, plus cells that isolate airtime accounting, SACK and the congestion-control algorithm.

*What it shows.*

- Without loss the emulator reproduces the modeled half-duplex times for the post-quantum
  handshakes: ML-DSA-44 at 9.6 kbps 31.6 s measured against 32.0 s modeled; ML-DSA-65 41.2 s against
  42.0 s; all four configurations at 19.2 kbps within 94-100% of the model. The 32.0 s half-duplex
  figure the reviewer questioned is therefore supported on real TCP, within the emulator's
  abstractions. For small classical handshakes at 9.6 kbps the model is 22% slower than the emulator;
  we report this and note that it makes the modeled post-quantum slowdown conservative.
- A 20 ms turnaround per packet adds 2.1 s to the ML-DSA-44 poll in the emulator and 2.2 s in the model.
- Under loss the published model overstates the tail (see Comment 3), and bursty loss produces most
  of the connections that never finish (12 of the 13 that had not finished after 90 s).

*What remains out of reach,* and is stated as such: contention among outstations, link-layer ARQ,
fading and real modem and SCADA-equipment behavior. The container image runs the same emulation
on any laptop (`docker compose run --rm testbed emu-matrix`), and the Raspberry Pi and real 450 MHz
runs are described as the next step.

## Major Comment 2: Overstatement of failure-rate bounds

Agreed. Every "upper bound / lower bound" statement about field failure rates has been removed. The
end of Section IV-G now reads, following the reviewer's wording: "The simulation and Linux network
emulation therefore provide two contrasting estimates of loss-related performance. Their differences
highlight uncertainty arising from TCP recovery behavior, packet-loss implementation and radio airtime
accounting, and these results should not be interpreted as rigorous bounds on field performance."
The Abstract, Section IV-D, Table III and the Limitations were changed to match.

## Major Comment 3: Insufficient justification of the TCP model

Section III-B now states that the model "is an intentionally simplified approximation of TCP, not a
representation of Linux TCP", and spells out its retransmission assumption (after a timeout it
resends every segment from the first unacknowledged one; no SACK, fast retransmit, tail-loss probe,
delayed ACK or Nagle).

*Sensitivity analysis.* `code/linksim.c` gained switches for SACK-based recovery (after RFC 6675),
bursty loss, airtime for lost packets, per-packet turnaround, initial window and minimum RTO. The
defaults reproduce the published model byte for byte. Section IV-I and Table V report all variants.

*Comparison with TCP implementations of different recovery behavior.* On real TCP we compared SACK
on and off, airtime charged or not, and CUBIC against BBR. For ML-DSA-44 on full-duplex 9.6 kbps
radio at 5% loss (share missing 30 s):

| Estimate | Share missing 30 s |
|---|---|
| netem (Phase B, n = 10) | 30% |
| Emulator, no airtime for lost frames (as netem), n = 30 | 20% (95% CI 9.5-37%) |
| Emulator, airtime charged, n = 30 | 57% (39-73%) |
| Emulator, no airtime, SACK disabled, n = 30 | 57% (39-73%) |
| Model, published | 86% |
| Model, SACK recovery | 64% |
| Model, no airtime | 84% |
| Model, SACK and no airtime | 45% |

*How the simplifications affect the reported failure probabilities.* Both TCP recovery and airtime
accounting move the result by tens of percentage points. On the half-duplex radio at 5% loss the
published model puts 72% of ML-DSA-44 attempts beyond 45 s and 29% beyond 60 s; the emulator measured
23% and 0% (upper limit 11%); the SACK variant gives 20% and 4%. On 19.2 kbps at 5% loss the published
model gives 28% (ML-DSA-44) and 73% (ML-DSA-65) beyond 30 s, the emulator 0% (upper limit 11%) and 3.3%.
The published model's loss results are therefore pessimistic, and the paper says so; its loss-free
results, which carry the main conclusions, agree with real TCP within a few percent. BBR instead of
CUBIC changed little (17% against 23% beyond 45 s).

## Major Comment 4: The 30-second timeout requires stronger justification

Every model and measured result is now reported at 10, 20, 30, 45 and 60 s, described in the paper as
thresholds chosen to span the range, not as verified industry defaults (Section III-F). Fig. 7 plots
the failure share against the timeout for ML-DSA-44 on 9.6 kbps radio, and Table V gives it for
both radios and all model variants. In summary: at 10 and 20 s every ML-DSA configuration misses on
9.6 kbps radio even without loss, and ML-DSA-65 also on 19.2 kbps; classical TLS and hybrid key
exchange finish within 10 s on both radios. At 45 and 60 s ML-DSA-44 completes on both radios without
loss and only the loss-driven tail remains. Under bursty loss a longer timeout recovers fewer
connections (ML-DSA-65 on 19.2 kbps at 5% loss: 17% beyond 60 s with bursts, 0% without). The real
OpenDNP3 stack at 10% loss on 9.6 kbps radio: 80% beyond 30 s, 20% beyond 45 s, 20% beyond 60 s (n = 10).
The Discussion now treats the timeout as a design parameter.

## Major Comment 5: Statistical validation needs strengthening

- *More repetitions where they matter.* All lossy cells of the new emulation on the 9.6 and 19.2 kbps
  radios have 30 connections (1,510 in total). A script for 30-connection Phase C cells on both radios
  over netem (`scada/cells_radio30.txt`) is included for a second machine; it was not part of this
  revision's numbers.
- *Confidence intervals.* Every measured failure share in the new sections carries a Wilson 95% interval.
- *Simulation vs experimental uncertainty.* Section III-F now states that model intervals express Monte
  Carlo error only (N = 2000) and say nothing about the model's structure, which the variants address,
  while measured intervals express the number of connections.
- *Zero failures.* Where no connection failed we give the upper limit of the interval (28% for 10
  connections, 11% for 30) and say that zero failures is not evidence of reliability (Sections III-F,
  IV-D, IV-I, VI).
- *Effect sizes.* Differences between configurations are given as ratios of medians with bootstrap
  95% intervals, e.g. ML-DSA-44 against classical TLS on the half-duplex 9.6 kbps emulator: 5.59×
  (5.57-5.60); all ratios are in `paper/stats.json` (`sens.effects`).

## Major Comment 6: Reproducibility and reference verification

- *Clean-environment reproduction.* Continuous integration builds OpenSSL 3.6.1, the harness and the
  model from source on a fresh GitHub runner for every change, regenerates the model and the QA
  report from the committed handshake records, runs the DNP3 and Modbus stacks, builds the container
  image and runs netem and emulator cells in it. A new step regenerates the Phase C summary and
  Table IV source from the raw records and fails if they differ from the committed files.
- *Checksums and release identifiers.* `SHA256SUMS` lists the SHA-256 of every raw record, processed
  table, the statistics file and the cell plans; `python3 scripts/checksums.py --check` verifies them,
  and CI runs it. The release is tagged v1.0.0 and archived under DOI 10.5281/zenodo.25175790.
- *Dependencies and parameters.* Versions are pinned (OpenSSL 3.6.1, OpenDNP3 3.1.2 with the patch,
  pymodbus 3.16.3, `requirements.txt`, `package-lock.json`, the Dockerfile); link profiles, cell plans
  and model variants are machine-readable files in the release.
- *References.* Every reference was checked against its source in December 2026 (recorded at the top
  of `paper/references.md`). For this revision all twelve DOIs were re-resolved against Crossref and
  doi.org; this corrected the title of [8] ("... of Web connections") and added the page range of [11].
  The two references added in this revision ([41], [42]) were checked against the publisher and 3GPP pages.
- *Four flights.* Section III-G now defines a flight as everything one side writes before it waits
  for the peer, counted at the memory BIO, and lists the four flights of a full mutual handshake
  (ClientHello; ServerHello through server Finished; client Certificate, CertificateVerify and Finished;
  NewSessionTicket) and of a resumed one (ClientHello with PSK; ServerHello, EncryptedExtensions and
  Finished; client Finished; NewSessionTicket). The ticket flight is counted because OpenSSL sends it
  on every connection and the poll response follows it.
