# Publish guide: PQC SCADA Link Test Bed

Nothing has been pushed or submitted. Every step below is yours, and none should start until
`docs/VERIFY_CHECKLIST.md` is complete and the gate passes:
`python3 scripts/publish_gate.py . --allow-draft-in docs/VERIFY_CHECKLIST.md docs/PUBLISH_GUIDE.md docs/BUILD_SPEC.md scripts/`
(those files only describe the markers). Regenerate figures and manuscripts with `make data FINAL=--final` first.

## 1. GitHub (private now, public at submission)

1. Create **github.com/foikwuogu/pqc-scada-testbed** at github.com/new: **Private**, no README.
2. In the project folder:
   ```bash
   git add -A && git commit -m "PQC SCADA Link Test Bed v0.1.0"
   git branch -M main
   git remote add origin https://github.com/foikwuogu/pqc-scada-testbed.git
   git push -u origin main
   ```
   Or with a token (classic scope `repo`), set in the shell only: `export GITHUB_TOKEN=...` then
   `python3 scripts/publish_github.py . --repo pqc-scada-testbed --private --release v0.1.0`.
   The script runs the publish gate first and stops while any DRAFT or [VERIFY] remains.
3. Note: `data/raw/phaseA_handshakes.jsonl` is about 20 MB, under GitHub's 100 MB file limit.
4. At submission: Settings > General > Danger zone > Change visibility > Public.

## 2. Zenodo: reserved DOI 10.5281/zenodo.25175790

The DOI is already written into `CITATION.cff`, the README and both manuscripts. It resolves only
once the reserved draft record is published.

1. Log in at zenodo.org with ORCID 0009-0009-2222-1318 and open the draft record that holds the
   reserved DOI (Upload > your drafts).
2. Do **not** switch on the GitHub-Zenodo integration for this repository before that draft is
   published: the integration mints a new DOI for each GitHub release, which would not match the
   one already in the paper.
3. Upload the release zip (`git archive --format=zip --prefix=pqc-scada-testbed/ -o pqc-scada-testbed-v1.0.0.zip HEAD`
   after the `--final` rebuild), and set: creators in `AUTHORS.json` order with ORCIDs, title
   from `CITATION.cff`, resource type Software (or Dataset), licence CC BY 4.0 (note MIT for
   code in the description), keywords from the manuscript, related identifier = the GitHub URL,
   version 1.0.0.
4. Publish when you submit the paper (or keep it as a draft until acceptance; the reserved DOI
   stays the same). Record the publication date in your evidence log.

## 3. IEEE Transactions on Industrial Informatics

1. Read the current Information for Authors and AI-use policy on the journal's IEEE page; move
   `paper/manuscript_TII.docx` into the IEEE Word template (two-column) and check the page limit
   and the reference style.
2. Submit through the journal's ScholarOne Manuscripts site (linked from the IEEE TII page).
   Prepare: title, abstract, index terms, author list in `AUTHORS.json` order with ORCIDs, cover
   letter, figures as separate high-resolution files (`paper/figures/*.png`, regenerated with `--final`).
3. In the cover letter, state that code and data are available (GitHub link and https://doi.org/10.5281/zenodo.25175790)
   and that the paper is not under review elsewhere.
4. Save the manuscript ID and the submission confirmation PDF; write the evidence-log row.

## 4. IJCIP (only if TII declines, or as a separate, clearly different paper)

Do not submit the same results to both journals at once. Use `paper/manuscript_IJCIP.docx`
(it has Highlights and keywords in Elsevier style) through Elsevier Editorial Manager for the
International Journal of Critical Infrastructure Protection after a TII decision.

## 5. Evidence log (O-1 / NIW files)

For each step record: date, artifact, venue, URL / DOI / manuscript ID, status, saved
confirmation file. A row template is in your open-project-build evidence log.

## Results dashboard on GitHub Pages

The workflow `.github/workflows/pages.yml` publishes `dashboard/index.html` to
https://foikwuogu.github.io/pqc-scada-testbed/ on every push to `main` that touches the dashboard or
the emulated-run results. It is skipped while the repository is private (Pages for private
repositories needs a paid plan). After making the repository public, once:

1. Settings > Pages > Build and deployment > Source: **GitHub Actions**.
2. Actions > **pages** > **Run workflow** (branch `main`).

The page is live a minute later. It contains only the dashboard, which is built from the committed
results in `emulated/results/`.
