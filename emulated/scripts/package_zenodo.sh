#!/usr/bin/env bash
# Build the Zenodo deposit from a results folder. Uploads nothing.
#   scripts/package_zenodo.sh [results]    ->  $DIST/pqc-scada-testbed-data-<version>/ and .zip (DIST default: dist)
# Contents: raw and summarised data, figures (+ the CSV behind each), link profiles, the public
# certificates used (no private keys), run metadata, data dictionary, CC-BY-4.0 licence for the data,
# a source snapshot of this repository (git archive, if this is a git checkout) and SHA256SUMS.
set -euo pipefail
cd "$(dirname "$0")/.."
RES=${1:-results}
VERSION=${VERSION:-$(sed -n 's/^version: *"\{0,1\}\([^"]*\)"\{0,1\}$/\1/p' ../CITATION.cff 2>/dev/null | head -1)}
NAME=pqc-scada-testbed-emulated-data-${VERSION:-dev}
DIST=${DIST:-dist}
D=$DIST/$NAME
rm -rf "$D" "$DIST/$NAME.zip"; mkdir -p "$D"
for sub in handshake scada figures; do   # (not $RES/dist itself)
  [ -d "$RES/$sub" ] && cp -r "$RES/$sub" "$D/$sub"
done
cp profiles.json "$D/"
cp zenodo/README_DATA.md "$D/README.md"
cp zenodo/LICENSE-DATA "$D/LICENSE-DATA"
[ -f ../CITATION.cff ] && cp ../CITATION.cff "$D/"   # the repository's citation file
if [ -d certs ]; then
  mkdir -p "$D/certs"
  for a in certs/*/; do a=$(basename "$a"); mkdir -p "$D/certs/$a"; cp certs/$a/*.crt "$D/certs/$a/"; done
fi
if git rev-parse --git-dir >/dev/null 2>&1; then
  git archive --format=tar.gz --prefix=pqc-scada-testbed/ -o "$D/source-snapshot.tar.gz" HEAD
  git rev-parse HEAD > "$D/SOURCE_COMMIT"
fi
find "$D" -name '*.key' -delete   # never ship private keys
(cd "$D" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS)
(cd "$DIST" && zip -qr "$NAME.zip" "$NAME")
echo "Zenodo package: $DIST/$NAME.zip ($(du -h "$DIST/$NAME.zip" | cut -f1)). Nothing was uploaded."
