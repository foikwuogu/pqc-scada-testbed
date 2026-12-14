# Verification checklist (complete before any release or submission)

Initial and date each line in your own copy. `scripts/publish_gate.py` checks the mechanical
items; these are yours.

## Reproduce
- [ ] Build on your own Linux machine with OpenSSL >= 3.5 (`make`), run 01-05; `qa_report.txt` ends "ALL CHECKS PASSED"
- [ ] Byte counts in `handshake_summary.csv` match this release to within about 25 bytes (ECDSA and RSA signature lengths vary by a few bytes)
- [ ] Modelled times in `linkmodel.csv` match to within tens of milliseconds and failure shares to within 0.1 point (only measured CPU time varies; the model itself is seeded)
- [ ] Every number in the README table and both manuscripts re-read against `paper/stats.json`

## Phase B (required before submission)
- [ ] `phaseB/run_netem.sh` on a Linux laptop or VM for at least radio-9k6, radio-19k2, lte-m, geo-vsat at 0, 1 and 5% loss
- [ ] Laptop + Raspberry Pi run with `phaseB/shape_host.sh` for at least radio-9k6 and lte-m
- [ ] `phaseB/compare.py` run; measured / model ratios written into the manuscript; conclusions revised where they disagree
- [ ] Raspberry Pi CPU and memory figures added to Section IV-B

## Judgment calls to own (edit, or record your agreement)
- [ ] Link profiles in `docs/LINK_PROFILES.md` (rates, delays, MSS, half duplex for radios, 8 B framing)
- [ ] 30 s connection timeout as the failure threshold (10 s also recorded)
- [ ] DNP3 integrity poll and response contents; Modbus FC03 x 10 registers
- [ ] Two-level PKI with the intermediate sent; same algorithm at every level
- [ ] Mutual TLS as the main case (IEC 62351-3)
- [ ] The claim in Section II-D that no prior study covers these links: confirm with your own search
- [ ] References [13] and [14]: complete the citations (year; authors and venue)

## Before it goes public
- [x] Co-author names, affiliations and emails in `AUTHORS.json` (supplied 2026-12-13)
- [x] Co-authors have verified their items (confirmed by the lead author, 2026-12-13)
- [ ] Co-author CRediT roles (and ORCIDs, if they have them) recorded in `AUTHORS.json`
- [ ] Manuscripts rewritten in your own voice; every [VERIFY] resolved
- [ ] AI-use statement matches the journal's policy and what actually happened
- [ ] Regenerate with `--final` (figures and manuscripts); `python3 scripts/publish_gate.py .` passes
- [ ] Evidence log row written the day of release
