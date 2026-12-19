# Publish guide: PQC SCADA Link Test Bed

Status (December 19, 2026): the repository exists and is **private**; the Zenodo DOI
10.5281/zenodo.25175790 is reserved but not published; nothing has been submitted. The chosen venue is
**IJCIP** (Elsevier). Every step below is the authors' own, and none should start until
`docs/VERIFY_CHECKLIST.md` is complete and the gate passes:
`python3 scripts/publish_gate.py . --allow-draft-in docs/VERIFY_CHECKLIST.md docs/PUBLISH_GUIDE.md docs/BUILD_SPEC.md scripts/ code/`
(those files only describe the markers; the scripts in `code/` print DRAFT tags only without `--final`,
and their other hits are array indexing, not placeholders).

## 1. What only the authors can do (the gate blocks until these are done)

1. **Co-author CRediT roles** (and ORCIDs, if any) in `AUTHORS.json`, replacing `[VERIFY: CRediT roles]`.
   Ask each co-author which roles they agree to. Roles: https://credit.niso.org/
2. **Competing interests and funding** in `paper/declarations.json` (both print in the manuscripts).
3. **Read both manuscripts** in full and agree or edit; tick the "Judgment calls" and
   "Before it goes public" items in `docs/VERIFY_CHECKLIST.md`.
4. **Link profiles**: confirm `docs/LINK_PROFILES.md`, then remove its `[VERIFY]` heading tag and the one in
   `docs/BUILD_SPEC.md`.
5. **Remove the DRAFT status line** at the top of `README.md` and the DRAFT banner in `docs/DESIGN.md`.
6. **Final build**: `make data FINAL=--final` (drops the DRAFT banners from figures and manuscripts), then
   rerun the gate until it prints no blockers. Commit and merge.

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

1. **Pi CPU and memory** (Pi 4 or 5, 64-bit Raspberry Pi OS or Ubuntu Server 24.04 arm64): install
   Docker, clone the repo and run `docker compose build`, `docker compose run --rm testbed check`, then
   `docker compose run --rm -e PQ_HOST=pi testbed matrix` (or a subset of cells). The image builds for
   arm64 as on Apple Silicon; the Pi build has not been tried yet and will take hours. Alternatively run
   Phase A natively on the Pi: `ITERS=50 ./code/01_run_phaseA.sh`, keeping `data/raw/ENVIRONMENT.txt`.
2. **Laptop + Pi over Ethernet**: `phaseB/README.md` section 4 (Pi = outstation, laptop = master,
   `phaseB/shape_host.sh` on both ends).
3. **Real 450 MHz link**: replace netem with the radio pair or a band-31 private LTE cell (srsRAN),
   running the same Phase C cells with `PQ_SHAPE=0` across the real link; record the radio settings in
   an `ENVIRONMENT_*.txt`.
4. Results go in a new version (v1.1.0): new raw files under `data/raw/`, rerun `make data`, and a
   new Zenodo version with `scripts/zenodo_deposit.py --new-version-of <record id>`.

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
