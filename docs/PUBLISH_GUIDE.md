# Publish guide: PQC SCADA Link Test Bed

Status (December 20, 2026): v1.0.0 is released. The repository is **public**, the Zenodo record
10.5281/zenodo.25175790 (v1.0.0) is **published**, and the paper was **submitted to IJCIP** on
December 19, 2026 (manuscript IJCIP-D-26-01406). Sections 1 to 4 below record how that was done. The
next release, v1.1.0, carries the hardware results: build guide `docs/HARDWARE_GUIDE.md`, release
steps `docs/ZENODO_V1.1.0.md`, changes `CHANGELOG.md`.

Original status (December 19, 2026): the repository existed and was private; the Zenodo DOI was
reserved but not published; nothing had been submitted. The chosen venue is
**IJCIP** (Elsevier). Every step below is the authors' own, and none should start until
`docs/VERIFY_CHECKLIST.md` is complete and the gate passes:
`python3 scripts/publish_gate.py . --allow-draft-in docs/VERIFY_CHECKLIST.md docs/PUBLISH_GUIDE.md docs/BUILD_SPEC.md scripts/ code/`
(those files only describe the markers; the scripts in `code/` print DRAFT tags only without `--final`,
and their other hits are array indexing, not placeholders).

## 1. Author steps (done December 19, 2026)

Co-author CRediT roles (`AUTHORS.json`), competing-interest and funding statements
(`paper/declarations.json`) and the link profiles were supplied or confirmed by the lead author, the
second-round review comments were addressed (`docs/RESPONSE_TO_REVIEWERS_R2.md`), DRAFT markers were
removed and the figures and manuscripts rebuilt with `--final`. The gate is clear. Still open: ORCIDs
of the co-authors, if they have them, and every co-author's approval of the final text.

Optional extra runs on your own PC (strengthen the statistics; not needed for the current numbers).
After merging, `git pull` and `docker compose build`, then:

```bash
# the half-duplex / bursty-loss emulation on a second machine (151 jobs, about 1-2 hours)
docker compose run --rm -e PQ_HOST=pc testbed emu-matrix
# 30 connections per lossy cell, real OpenDNP3 over netem, 9.6 and 19.2 kbps radio (3-4 hours)
docker compose run --rm -e PQ_HOST=radio30 testbed matrix scada/cells_radio30.txt
```
Results land in `data/raw/emu_pc.jsonl` and `data/raw/phaseC_radio30.jsonl`; send them back to be
added to the analysis.

## 2. Make the repository public and turn on the dashboard

1. github.com/foikwuogu/pqc-scada-testbed > Settings > General > Danger zone > Change visibility > Public.
   This cannot be fully undone (forks and caches may remain), so do it only after section 1.
2. Settings > Pages > Build and deployment > Source: **GitHub Actions**; then Actions > **pages** >
   **Run workflow** on `main`. The dashboard appears at https://foikwuogu.github.io/pqc-scada-testbed/
3. Optional: Settings > Code security > enable CodeQL default setup (free once public).
4. Create a release: Releases > Draft a new release > tag `v1.0.0` on `main`.

## 3. Zenodo: fill the draft that holds the reserved DOI

The DOI is already in `CITATION.cff`, the README and both manuscripts. It resolves only once that draft
is published. Do **not** turn on the GitHub-Zenodo integration for this repository: it mints a new DOI
per release, which would not match the paper.

1. Make the archive after the final build: `git archive --format=zip --prefix=pqc-scada-testbed/ -o pqc-scada-testbed-v1.0.0.zip v1.0.0`
2. Create a token at zenodo.org > Account > Applications > Personal access tokens, scopes
   `deposit:write` and `deposit:actions`. Keep it in the shell only:
   ```bash
   export ZENODO_TOKEN=...        # never write it to a file
   python3 scripts/zenodo_deposit.py --draft-id 25175790 --expect-doi 10.5281/zenodo.25175790 \
       --files pqc-scada-testbed-v1.0.0.zip --metadata paper/zenodo_metadata.json
   ```
   Creators come from `AUTHORS.json`. The script stops if the draft's reserved DOI is not the one in
   the paper. (Trying it first on sandbox.zenodo.org with `--sandbox` needs a sandbox draft of its own.)
3. Open the draft on zenodo.org and check it. Publishing **cannot be undone** (files are frozen, the
   DOI is permanent). Publish at submission, or keep it a draft until acceptance: the reserved DOI
   stays the same. Publish by rerunning with `--publish`, or with the Publish button.
4. Or do it all in the web UI: Upload > your drafts > open the draft, upload the zip, copy the fields
   from `paper/zenodo_metadata.json`, Publish.

## 4. Submit to IJCIP (Elsevier Editorial Manager)

Read the current Guide for Authors on the journal's page (sciencedirect.com, "International Journal of
Critical Infrastructure Protection") before submitting; it overrides this list.

- [ ] Manuscript: `paper/manuscript_IJCIP.docx` from the `--final` build (title, authors with
      affiliations and ORCIDs, abstract, keywords, Highlights, body, declarations, references)
- [ ] Highlights as a separate file if the system asks for one (3 to 5 bullets, each at most 85 characters)
- [ ] Figures as separate high-resolution files: `paper/figures/*.png`; tables: `paper/tables/*.csv`
      pasted as editable tables in the manuscript
- [ ] CRediT statement, competing-interest declaration (Elsevier's declaration tool may ask for a
      separate file), funding statement, generative-AI declaration: all in the manuscript's back matter
- [ ] Data availability: GitHub URL and https://doi.org/10.5281/zenodo.25175790 (public and published
      by then, or give reviewers the Zenodo draft link)
- [ ] Cover letter: the question, the main result, that code and data are open, that the work is not
      under review elsewhere; suggest 3 to 5 reviewers if asked (people you have not worked with)
- [ ] Every co-author has read the final version and agreed to submission
- [ ] Save the manuscript number and confirmation email; write the evidence-log row

The TII version (`paper/manuscript_TII.docx`) is a fallback only. Never submit the same results to two
journals at once.

## 5. Hardware phase (after submission): Raspberry Pi and a real 450 MHz link

The full build guide, with parts list, Pi setup, srsRAN / Open5GS and the band 8 and band 31 cabled LTE
link, is **`docs/HARDWARE_GUIDE.md`**. In short:

1. **Pi CPU and memory** (Pi 4 or 5, 64-bit Raspberry Pi OS or Ubuntu Server 24.04 arm64): install
   Docker, clone the repo and run `docker compose build`, `docker compose run --rm testbed check`, then
   `docker compose run --rm -e PQ_HOST=pi testbed matrix` (or a subset of cells). The image builds for
   arm64 as on Apple Silicon; the Pi build has not been tried yet and will take hours. Alternatively run
   Phase A natively on the Pi: `ITERS=50 ./code/01_run_phaseA.sh`, keeping `data/raw/ENVIRONMENT.txt`.
2. **Laptop + Pi over Ethernet**: `phaseB/README.md` section 4 (Pi = outstation, laptop = master,
   `phaseB/shape_host.sh` on both ends).
   For the real SCADA stacks across the two hosts use `scada/run_cell_remote.sh` (Docker:
   `docker compose run --rm hw outstation ...` on the Pi, `... hw master ...` on the laptop), with the
   same `certs-shared/` PKI on both; `docs/HARDWARE_GUIDE.md` section 5.
3. **Real 450 MHz link**: replace netem with the radio pair or a band-31 private LTE cell (srsRAN),
   running the same Phase C cells across the real link with `scada/run_cell_remote.sh` (RTU on the Pi
   behind the modem, master next to the core); record the radio settings in an `ENVIRONMENT_*.txt`.
   (`PQ_SHAPE=0` is not for this: it puts both ends on 127.0.0.1 of one machine.)
4. Results go in a new version (v1.1.0) of Zenodo record 25175790: new raw files under `data/raw/`,
   summaries, `CHANGELOG.md`, `paper/zenodo_metadata_v1.1.0.json`, then
   `scripts/zenodo_deposit.py --new-version-of 25175790`. Step by step: `docs/ZENODO_V1.1.0.md`.

## 6. Evidence log (O-1 / NIW files)

For each step record: date, artifact, venue, URL / DOI / manuscript ID, status, saved
confirmation file.

## Results dashboard on GitHub Pages

The workflow `.github/workflows/pages.yml` publishes `dashboard/index.html` to
https://foikwuogu.github.io/pqc-scada-testbed/ on every push to `main` that touches the dashboard or
the emulated-run results. It is skipped while the repository is private (Pages for private
repositories needs a paid plan). After making the repository public, once:

1. Settings > Pages > Build and deployment > Source: **GitHub Actions**.
2. Actions > **pages** > **Run workflow** (branch `main`).

The page is live a minute later. It contains only the dashboard, which is built from the committed
results in `emulated/results/`.
