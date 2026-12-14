---
title: "Response to Reviewers"
subtitle: "Post-Quantum TLS for SCADA Polling over Narrowband Radio, Cellular and Satellite Links: Handshake Cost, Failure Thresholds and Mitigations"
---

We thank the reviewer for a careful and constructive report. The revision addresses every point.
The main changes are listed first, followed by a point-by-point response. Section, table and
figure numbers refer to the revised manuscript.

# Summary of main changes

1. **Experimental validation completed on real TCP (Phase B).** We ran 924 connections in
   105 cells over real Linux 6.8 TCP (CUBIC, SACK, timestamps) with OpenSSL 3.6.1. The two
   endpoints ran in network namespaces shaped with tc netem to each link profile at 0, 1 and
   5% loss. Every 9.6 kbps radio cell now has 10 connections, and we added fully post-quantum
   cells (ML-KEM-768 with ML-DSA-44). New Section III-D, Section IV-G and Fig. 5.
2. **Configuration count corrected.** There are 112 configurations
   (7 groups × 4 certificate algorithms × 2 authentication modes × 2 ticket modes). Each runs
   in two handshake modes (full and resumed), giving 224 configuration-mode cells of
   200 handshakes each, 44,800 in total. The earlier text also misstated the per-mode count as
   100; it is 200 (Section III-A).
3. **Model stated mathematically.** Section III-B now gives equations (1)-(8): segmentation,
   serialization, the transmitter queue, loss, the congestion window, the RTO estimator, flight
   completion, the failure indicator and its confidence interval.
4. **Statistics added.**
   - Modeled failure probabilities carry Wilson 95% intervals (half-width at most 2.2 points,
     N = 2000). Modeled medians carry order-statistic intervals and quartiles.
   - Measured cells report ranges and Wilson intervals.
   - Model agreement is reported as a median ratio with a bootstrap 95% CI: 1.03 (1.02-1.04)
     without loss.
   - CPU time is reported as median and 95th percentile.
   - Fig. 3 shows the interval bands.
5. **Evidence basis made explicit.** New Table III states, for each result, whether it was
   measured on real software, measured on real TCP over emulated links, or modeled only. The
   discussion, limitations and conclusion now separate these.
6. **Terminology fixed.** The paper now names key exchange and authentication separately:
   classical; hybrid key exchange; post-quantum authentication with hybrid key exchange; and
   fully post-quantum (Section II-A). Fully post-quantum results were added to Table I,
   Fig. 1, Section IV-C and Section IV-G.
7. **References completed and strengthened.** [13] and [14] are completed, and [15] is marked
   as an expired draft. The 2009 trade-press satellite source is replaced. Twelve references are
   added: regulation, 3GPP, measurement studies, embedded and industrial PQC work, and
   statistics texts. Manufacturer data are labelled as such. All verification notes are
   removed.

# Point-by-point response

## Section 2: technical soundness

**2.1 Incomplete experimental validation; Phase B pending; verification notes.**
Phase B on real TCP is now complete (Summary, item 1).

- *Loss-free agreement.* Without loss, measured times agree with the model within a median 3%
  (95% CI 2-4%, range -2% to +12%, 39 cells).
- *9.6 kbps radio, ML-DSA-44.* On an emulated full-duplex 9.6 kbps radio, ML-DSA-44
  authentication with hybrid key exchange measured 28.5 s (range 28.0-28.5 s, n = 10). This
  revises our earlier statement that every attempt exceeds 30 s: that holds only for the
  modeled half-duplex radio (32.0 s). The abstract, Section IV-C and the conclusion now say so.
- *9.6 kbps radio, ML-DSA-65.* ML-DSA-65 measured 37.3 s and missed 30 s in 10 of 10 attempts.
- *Under loss.* Real TCP fails less often than the model: 3 of 10 attempts at 5% loss
  (Wilson CI 11-60%) against 86% modeled. Section IV-G explains why the model is an upper
  bound and netem a lower bound.
- *Limitation.* A real radio and a Raspberry Pi are not used. We state this in Table III and
  Section VI rather than claim it.
- *Verification notes.* All have been removed.

**2.2 224 versus 112 configurations.** The reviewer is correct. See Summary, item 2.

**2.3 Insufficient simulation details (congestion control, retransmission, loss, half duplex).**
Section III-B now lists every mechanism the model includes and those it omits (SACK, fast
retransmit, delayed ACK, Nagle), with equations (1)-(8) and their parameters. Half duplex is
modeled through a transmitter shared by data and ACKs (text after equation (2)). Section IV-G
measures what the omissions cost.

**2.4 Limited statistical reporting.** See Summary, item 4. Examples from Section IV-D (modeled,
19.2 kbps radio, ML-DSA-44): 4.3% failures at 2% loss (95% CI 3.5-5.3%), 27.5% at 5%
(25.6-29.5%) and 67.8% at 10% (65.7-69.8%). Monte Carlo trials use common random numbers across
configurations, so differences between configurations do not come from different loss
patterns.

**2.5 Feasibility on cellular and satellite should not be generalized.** The abstract,
discussion and conclusion now say "on the emulated cellular and satellite links" and "for the
configurations and link profiles studied". The discussion opens with a caveat on fading,
contention and vendor stacks.

**2.6 CPU and memory from x86-64 only; Raspberry Pi not reported.**

- *Constrained processors.* We did not obtain field-device measurements for this revision and
  say so. To bound the effect, a new CPU sensitivity analysis re-runs the model with every
  measured CPU time multiplied by 10 and by 50 (Section IV-B; `code/08_cpu_sensitivity.sh`).
- *Result.* At fifty times the CPU time:
  - the 9.6 kbps ML-DSA-44 time is unchanged at 32.0 s;
  - LTE-M rises from 1.02 s to 1.12 s;
  - low-earth-orbit satellite rises from 0.14 s to 0.24 s.

  Slow processors matter on fast links, not on the narrowband links where post-quantum
  handshakes cause failures.
- *Memory.* Heap figures are stated to describe OpenSSL, with a reference to embedded TLS
  stacks that run post-quantum TLS 1.3 in 256 KB of SRAM [33].
- *Raspberry Pi.* The two-host Pi kit is released and the Pi run is named as future work.

**2.7 Mathematical formulation of timing, loss and failure.** Equations (1)-(8) in
Section III-B.

## Section 3: comprehensiveness

**Replication detail.** Section III-A now gives the configuration arithmetic and the machine.
Section III-D gives the real-TCP procedure, sample sizes and statistics. The repository rebuilds
every number with `make data`, and the README lists each step.

**Measured versus modeled.** Table III; see also 2.5.

**Comparison of configurations.** Table I adds the fully post-quantum configurations and 95th
percentiles of CPU time. Section IV-A compares hybrid and pure key exchange directly.

## Section 4: references

| Reviewer point | Change |
|---|---|
| Incomplete references, verification notes | [13]: TU Darmstadt, 2022, with DOI. [14]: authors (Lamb, White), venue (ARSS program review, Apr. 2026) and report number. All notes removed. |
| Limited industrial literature | Added [36] Paul et al. (PQC in OPC UA, J. Computer Security 2022) and [37] Ponnuru et al. (hybrid ML-KEM authentication for DNP3-SAB, IEEE Trans. Consumer Electronics 2025). Section II-D rewritten. |
| Recent IIoT / constrained PQC work | Added [32]-[35] (mbed TLS on ARM, Cortex-M4 PQ TLS 1.3, KEMTLS on Cortex-M4, low-power IoT) and [38] (PQ TLS 1.3 at scale). New paragraph in Section II-B. |
| Network parameters justified more rigorously | New Section III-C. The 9.6 kbps radio rate rests on FCC regulation [29]: data equipment must carry ≥ 4,800 bit/s per 6.25 kHz, i.e. 9.6 kbps per 12.5 kHz channel. LTE-M rests on 3GPP UE category M1 [30]; GEO on [21]; LEO on an IMC measurement study [31]. |
| Distinguish source types | The header of the reference list classifies every source; manufacturer and operator data are labelled in each entry; `docs/LITERATURE_REVIEW.md` tabulates type and use. |
| Every source supports its claim | Each reference was re-checked against its source page on 13-14 December 2026. |

## Section 5: specific references

- **[16]-[18] (Ritron, Raveon, FreeWave).** These are kept only as examples of radios that meet
  the regulatory efficiency standard. They are labelled manufacturer data, and the rate itself
  now rests on [29].
- **[20] (Nordic).** This is kept, labelled as manufacturer data, beside 3GPP [30] and the GSMA
  [19], for the half-duplex Cat-M1 rates.
- **[21] (Via Satellite, 2009).** This is replaced by a 2022 measurement study of GEO links,
  which reports RTTs of 600 ms and more.
- **[14], [13].** These are completed (see Section 4 above).
- **[15].** This is marked as an expired Internet-Draft cited as historical background, next to
  the peer-reviewed studies of the same technique [9], [10].
- **Uncited [18] and [22].** Both are now cited in Section III-C.

## Section 8: comments to the author

| # | Comment | Where addressed |
|---|---|---|
| 1 | Complete Phase B | III-D, IV-G, Fig. 5, Table III (real TCP); Pi and real radio stated as not done (VI) |
| 2 | 224 vs 112 | III-A |
| 3 | Mathematical model | III-B, equations (1)-(8) |
| 4 | Confidence intervals | III-B, III-D, IV-B to IV-G, Fig. 3 |
| 5 | Network parameters | III-C, Table II, [29]-[31] |
| 6 | Terminology | II-A; labels in Table I and Figs. 1-4; abstract |
| 7 | Related work | II-B, II-D, [32]-[38] |
| 8 | References | Reference list, notes removed, uncited items cited |
| 9 | Measured vs simulated | Table III, V, VI, VII |
| 10 | Consistency | All figures regenerated from one stats file; QA and frame checks pass |

## Additional observations

**Executive Order 14412.** The introduction now separates the cases:

- The 2030 and 2031 deadlines apply to federal high-value assets and high-impact systems,
  including those of covered contractors.
- For critical infrastructure, the order directs CISA to assist owners and operators.
- Private pipeline operators are not directly subject to the federal dates.

**OpenSSL 3.6.1.** No change needed; thank you for confirming the release.

**Uncited references.** [18] and [22] are now cited (Section III-C).

**Missing equations.** See 2.7.

# Further checks added during the revision

- **SCADA frames.** The harness builds its DNP3 and Modbus/TCP frames itself. A separate decoder
  (`code/09_frame_check.py`) checks every field and CRC against IEEE 1815 and the Modbus/TCP
  specification, including a CRC-16/DNP known-answer test; 39 of 39 checks pass.
- **Data and code.** All raw data, the supplementary Phase B runs, scripts and the statistics
  code are in the repository and the Zenodo archive.
