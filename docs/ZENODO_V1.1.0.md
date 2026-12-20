# Releasing v1.1.0 on Zenodo (hardware results)

Prepared December 20, 2026. **Nothing here has been uploaded or published.** v1.1.0 is a new
version of the existing Zenodo record **25175790** (v1.0.0, DOI 10.5281/zenodo.25175790). The v1.0.0
record is not changed: it stays the version cited in the IJCIP manuscript (IJCIP-D-26-01406). The new
version gets its own DOI; Zenodo's concept DOI links both versions.

Release it only after the hardware runs in `docs/HARDWARE_GUIDE.md` are done and checked, and after
the co-authors agree.

## Checklist

1. **Data in.** Hardware files only under `data/raw/hardware/` and `data/processed/hardware/`
   (`docs/HARDWARE_GUIDE.md` sections 4 to 7). No v1.0.0 file is changed or added to:
   `git diff --stat v1.0.0 -- data/` must list new files under `hardware/` only. (The v1.0.0 scripts
   and the dashboard read every `data/raw/phaseC_*.jsonl`, so hardware rows must stay out of `data/raw/`
   itself.)
2. **Summaries.** `python3 scada/summarize.py data/raw/hardware/<files> --out data/processed/hardware/phaseC_hw_summary.csv`,
   then `python3 scripts/checksums.py` to refresh `SHA256SUMS` (it covers the `hardware/` folders).
3. **Text.** Fill in the "Results" part of the `[1.1.0]` section of `CHANGELOG.md` and give it the
   release date; add a short hardware paragraph to `README.md`; replace the VERIFY sentence in
   `paper/zenodo_metadata_v1.1.0.json` with what was actually run.
4. **Citation.** In `CITATION.cff` set `version: "1.1.0"` and `date-released`. After publishing, put the
   new version DOI in `doi:` (or the concept DOI, if you want citations to cover all versions).
5. **Gate.** `python3 scripts/publish_gate.py . --allow-draft-in docs/VERIFY_CHECKLIST.md docs/PUBLISH_GUIDE.md docs/BUILD_SPEC.md scripts/ code/`
   must pass; it blocks on the VERIFY tag in the metadata until step 3 is done. `scripts/zenodo_deposit.py` also
   refuses metadata that still has one.
6. **Tag.** Merge to `main`, then GitHub > Releases > Draft a new release > tag `v1.1.0` on `main`.
   Keep the GitHub-Zenodo integration off (it would mint an unrelated record).
7. **Archive.** `git archive --format=zip --prefix=pqc-scada-testbed/ -o pqc-scada-testbed-v1.1.0.zip v1.1.0`
8. **Deposit as a draft** (token in the shell only, scopes `deposit:write` and `deposit:actions`):
   ```bash
   export ZENODO_TOKEN=...        # never write it to a file
   python3 scripts/zenodo_deposit.py --new-version-of 25175790 \
       --files pqc-scada-testbed-v1.1.0.zip --metadata paper/zenodo_metadata_v1.1.0.json
   ```
   This opens a new-version draft, removes the files carried over from v1.0.0 in that draft only,
   uploads the v1.1.0 zip and sets the metadata (creators from `AUTHORS.json`). It does not publish.
   Or in the web UI: open record 25175790 > New version, replace the file, copy the fields from
   `paper/zenodo_metadata_v1.1.0.json`.
9. **Check and publish.** Open the draft on zenodo.org, check files, version 1.1.0, authors and
   description. Publishing cannot be undone. Publish with the button (or rerun with `--publish`).
10. **After publishing.** Record the new DOI in `CITATION.cff`, `README.md` and the evidence log
    (`docs/PUBLISH_GUIDE.md` section 6). If IJCIP accepts the paper, add the article DOI to the
    record's related identifiers (`isSupplementTo`) in a later version or an edit of the metadata.
