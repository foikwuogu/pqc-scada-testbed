#!/usr/bin/env python3
"""Deposit files on Zenodo (or its sandbox) with metadata, and optionally publish for a DOI.

Reads ZENODO_TOKEN (or ZENODO_SANDBOX_TOKEN with --sandbox) from the environment.
Token scopes: deposit:write and deposit:actions.

Always run with --sandbox first. The sandbox mints fake DOIs and shows exactly
what the public record will look like. Only publish for real after the author
has looked at the sandbox record and the publish gate has passed.

metadata.json example:
{
  "upload_type": "dataset",
  "title": "The Example Atlas v0.1.0",
  "creators": [{"name": "Surname, Given", "orcid": "0000-0000-0000-0000"}],
  "description": "<p>What it is, sources, vintage, limitations link.</p>",
  "license": "cc-by-4.0",
  "keywords": ["open data", "access"],
  "version": "0.1.0",
  "related_identifiers": [{"identifier": "https://github.com/user/repo", "relation": "isSupplementTo", "scheme": "url"}],
  "access_right": "open"
}

Usage:
  python zenodo_deposit.py --files release.zip README.md --metadata metadata.json [--sandbox]
                           [--publish] [--new-version-of <record_id> | --draft-id <deposition_id>]

Use --draft-id to fill an existing draft, e.g. the one holding a DOI reserved in the web UI
(the deposition id is the number after zenodo.org/uploads/ and, for a reserved DOI, its suffix).
"""

import argparse
import json
import os
import sys

import requests


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--metadata", required=True, help="path to metadata.json")
    ap.add_argument("--sandbox", action="store_true")
    ap.add_argument("--publish", action="store_true", help="publish (mints the DOI); omit to leave as draft")
    ap.add_argument("--new-version-of", help="existing record id to version instead of creating a new record")
    ap.add_argument("--draft-id", help="existing draft deposition id to fill (keeps its reserved DOI)")
    ap.add_argument("--expect-doi", help="stop unless the draft's reserved DOI equals this")
    ap.add_argument("--authors", default="AUTHORS.json",
                    help="author block to build creators from when metadata has none (default: AUTHORS.json)")
    a = ap.parse_args()

    base = "https://sandbox.zenodo.org/api" if a.sandbox else "https://zenodo.org/api"
    env = "ZENODO_SANDBOX_TOKEN" if a.sandbox else "ZENODO_TOKEN"
    token = os.environ.get(env)
    if not token:
        sys.exit(f"{env} is not set. Export it in the shell (never write it to a file).")
    # Token in the Authorization header, never in the URL: URLs end up in logs, proxies and
    # in requests' HTTPError messages.
    auth = {"Authorization": f"Bearer {token}"}
    hdr = {**auth, "Content-Type": "application/json"}

    for f in a.files:
        if not os.path.isfile(f):
            sys.exit(f"missing file: {f}")
    with open(a.metadata) as fh:
        metadata = json.load(fh)
    if "[VERIFY" in json.dumps(metadata):
        sys.exit(f"{a.metadata} still has a [VERIFY ...] tag: fill it in before depositing")
    # creators from AUTHORS.json when the metadata does not name them, so the record
    # carries exactly the author block used everywhere else in the project
    if not metadata.get("creators") and a.authors and os.path.isfile(a.authors):
        with open(a.authors) as fh:
            block = json.load(fh)
        people = block.get("authors", []) + block.get("collaborators", [])
        creators = []
        for p in people:
            if not p.get("name"):
                continue
            c = {"name": f"{p.get('family', '')}, {p.get('given', '')}".strip(", ") or p["name"]}
            if p.get("orcid"):
                c["orcid"] = p["orcid"]
            if p.get("affiliation"):
                c["affiliation"] = p["affiliation"]
            creators.append(c)
        metadata["creators"] = creators
    for k in ("upload_type", "title", "creators", "description"):
        if not metadata.get(k):
            sys.exit(f"metadata missing required field: {k}")

    if a.new_version_of and a.draft_id:
        sys.exit("use --new-version-of or --draft-id, not both")
    if a.draft_id:
        r = requests.get(f"{base}/deposit/depositions/{a.draft_id}", headers=auth, timeout=60)
        r.raise_for_status()
        dep = r.json()
        if dep.get("submitted"):
            sys.exit(f"deposition {a.draft_id} is already published; use --new-version-of")
        reserved = (dep.get("metadata", {}).get("prereserve_doi") or {}).get("doi")
        print(f"draft {a.draft_id}: reserved DOI {reserved}")
        if a.expect_doi and reserved != a.expect_doi:
            sys.exit(f"reserved DOI {reserved} does not match --expect-doi {a.expect_doi}")
        if reserved:
            metadata["prereserve_doi"] = True
        existing = {f.get("filename") for f in dep.get("files", [])}
        clash = existing & {os.path.basename(f) for f in a.files}
        if clash:
            sys.exit(f"draft already holds {sorted(clash)}; delete them in the web UI first")
    elif a.new_version_of:
        r = requests.post(f"{base}/deposit/depositions/{a.new_version_of}/actions/newversion",
                          headers=auth, timeout=60)
        r.raise_for_status()
        dep_url = r.json()["links"]["latest_draft"]
        dep = requests.get(dep_url, headers=auth, timeout=60).json()
        # remove files carried over from the previous version
        for old in dep.get("files", []):
            requests.delete(old["links"]["self"], headers=auth, timeout=60)
    else:
        r = requests.post(f"{base}/deposit/depositions", json={}, headers=hdr, timeout=60)
        r.raise_for_status()
        dep = r.json()
    dep_id = dep["id"]
    bucket = dep["links"]["bucket"]
    print(f"deposition {dep_id} ({'sandbox' if a.sandbox else 'production'})")

    for f in a.files:
        name = os.path.basename(f)
        with open(f, "rb") as fh:
            up = requests.put(f"{bucket}/{name}", data=fh, headers=auth, timeout=600)
        up.raise_for_status()
        print(f"  uploaded {name} ({os.path.getsize(f)} bytes)")

    r = requests.put(f"{base}/deposit/depositions/{dep_id}", headers=hdr,
                     data=json.dumps({"metadata": metadata}), timeout=60)
    if r.status_code >= 400:
        sys.exit(f"metadata rejected: {r.status_code} {r.text[:500]}")
    print("  metadata set")

    if a.publish:
        r = requests.post(f"{base}/deposit/depositions/{dep_id}/actions/publish", headers=auth, timeout=60)
        if r.status_code >= 400:
            sys.exit(f"publish failed: {r.status_code} {r.text[:500]}")
        rec = r.json()
        print(f"PUBLISHED  DOI: {rec.get('doi')}  concept DOI: {rec.get('conceptdoi')}")
        print(f"           {rec['links'].get('html') or rec['links'].get('record_html')}")
        print("Log this DOI in the evidence log now.")
    else:
        print(f"left as draft; review at {dep['links'].get('html')} then re-run with --publish")


if __name__ == "__main__":
    main()
