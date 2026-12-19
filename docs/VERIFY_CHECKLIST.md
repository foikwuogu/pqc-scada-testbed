# Verification checklist (complete before any release or submission)

Initial and date each line in your own copy. `scripts/publish_gate.py` checks the mechanical
items; these are yours.

## Reproduce
- [ ] Build on your own Linux machine with OpenSSL >= 3.5 (`make`), run 01-05; `qa_report.txt` ends "ALL CHECKS PASSED"
- [ ] Byte counts in `handshake_summary.csv` match this release to within about 25 bytes (ECDSA and RSA signature lengths vary by a few bytes)
- [ ] Modelled times in `linkmodel.csv` match to within tens of milliseconds and failure shares to within 0.1 point (only measured CPU time varies; the model itself is seeded)
- [ ] Every number in the README table and both manuscripts re-read against `paper/stats.json`

## Phase B (required before submission)
- [x] Phase B on a Linux VM (Claude desktop VM on desktop-97dt35g, rootless runner): 6 profiles x 0/1/5% loss, 789 connections, 2026-12-14; supplementary 135 connections (10 per 9.6 kbps cell, fully-PQ cells), 924 total, 2026-12-14
- [ ] Laptop + Raspberry Pi run with `phaseB/shape_host.sh` for at least radio-9k6 and lte-m
- [x] `phaseB/compare.py` run; ratios and Fig. 5 written into the manuscript (Section IV-G); loss conclusions revised
- [ ] Read the revision made for the peer review (docs/RESPONSE_TO_REVIEWERS.md): new III-B equations, III-C link sources, Table III, IV-B CPU sensitivity, IV-D/IV-G intervals, terminology; agree or edit
- [ ] Raspberry Pi CPU and memory figures added to Section IV-B

## Judgment calls to own (edit, or record your agreement)
- [ ] Link profiles in `docs/LINK_PROFILES.md` (rates, delays, MSS, half duplex for radios, 8 B framing)
- [ ] 30 s connection timeout as the failure threshold (10 s also recorded)
- [ ] DNP3 integrity poll and response contents; Modbus FC03 x 10 registers
- [ ] Two-level PKI with the intermediate sent; same algorithm at every level
- [ ] Mutual TLS as the main case (IEC 62351-3)
- [ ] The claim in Section II-D that no prior study covers these links: docs/LITERATURE_REVIEW.md records the search; confirm
- [x] References [13] and [14] completed (2026-12-14); 12 references added ([29]-[40]); source types labelled

## Before it goes public
- [x] Co-author names, affiliations and emails in `AUTHORS.json` (supplied 2026-12-13)
- [x] Co-authors have verified their items (confirmed by the lead author, 2026-12-13)
- [x] Co-author CRediT roles recorded in `AUTHORS.json` (supplied by the lead author, 2026-12-19; ORCIDs still to add if they have them)
- [ ] Manuscripts rewritten in your own voice (all [VERIFY] notes resolved 2026-12-14)
- [ ] AI-use statement matches the journal's policy and what actually happened
- [ ] Regenerate with `--final` (figures and manuscripts); `python3 scripts/publish_gate.py .` passes
- [ ] Evidence log row written the day of release
