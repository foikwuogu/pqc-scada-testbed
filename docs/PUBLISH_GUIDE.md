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

## 2. Zenodo (at submission, or at acceptance)

1. Log in at zenodo.org with ORCID 0009-0009-2222-1318.
2. Account > GitHub > switch on `foikwuogu/pqc-scada-testbed`; then on GitHub draft a release,
   tag `v1.0.0`. Zenodo archives it and mints a DOI.
3. Edit the Zenodo record: creators from `AUTHORS.json` (with ORCIDs), license CC BY 4.0 for
   data plus MIT for code, keywords from the manuscript, related identifier = the GitHub URL.
4. Put the DOI in `CITATION.cff`, the README status line, both manuscripts (Data and Code
   Availability) and your evidence log the same day.

## 3. IEEE Transactions on Industrial Informatics

1. Read the current Information for Authors and AI-use policy on the journal's IEEE page; move
   `paper/manuscript_TII.docx` into the IEEE Word template (two-column) and check the page limit
   and the reference style.
2. Submit through the journal's ScholarOne Manuscripts site (linked from the IEEE TII page).
   Prepare: title, abstract, index terms, author list in `AUTHORS.json` order with ORCIDs, cover
   letter, figures as separate high-resolution files (`paper/figures/*.png`, regenerated with `--final`).
3. In the cover letter, state that code and data are available (GitHub link; Zenodo DOI if minted)
   and that the paper is not under review elsewhere.
4. Save the manuscript ID and the submission confirmation PDF; write the evidence-log row.

## 4. IJCIP (only if TII declines, or as a separate, clearly different paper)

Do not submit the same results to both journals at once. Use `paper/manuscript_IJCIP.docx`
(it has Highlights and keywords in Elsevier style) through Elsevier Editorial Manager for the
International Journal of Critical Infrastructure Protection after a TII decision.

## 5. Evidence log (O-1 / NIW files)

For each step record: date, artifact, venue, URL / DOI / manuscript ID, status, saved
confirmation file. A row template is in your open-project-build evidence log.
