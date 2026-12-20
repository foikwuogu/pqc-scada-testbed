#!/usr/bin/env python3
"""Write or verify SHA256SUMS for the experimental artifacts behind the paper.

  python3 scripts/checksums.py          write SHA256SUMS (raw data, processed data, tables, stats)
  python3 scripts/checksums.py --check  verify; exit 1 on any mismatch or missing file

The file pins the exact bytes of every raw record and derived table in a release, so a reader can
confirm that a downloaded copy (GitHub tag or Zenodo archive) is the one the paper reports.
"""
import hashlib, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLOBS = ["data/raw/*.jsonl", "data/raw/*.txt", "data/processed/*.csv", "data/processed/*.txt",
         "data/processed/*.json", "paper/tables/*.csv", "paper/stats.json", "code/link_profiles.csv",
         "phaseB/cells*.txt", "scada/cells*.txt",
         # hardware phase (v1.1.0, docs/HARDWARE_GUIDE.md): kept apart from the v1.0.0 records
         "data/raw/hardware/*.jsonl", "data/raw/hardware/*.txt", "data/processed/hardware/*.csv"]


def files():
    return sorted({p for g in GLOBS for p in ROOT.glob(g) if p.is_file()})


def digest(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


out = ROOT / "SHA256SUMS"
if "--check" in sys.argv:
    bad = 0
    for line in out.read_text().splitlines():
        h, name = line.split(None, 1)
        p = ROOT / name.lstrip("*")
        if not p.exists() or digest(p) != h:
            print(f"MISMATCH {name}"); bad += 1
    print("all checksums match" if not bad else f"{bad} file(s) differ")
    sys.exit(1 if bad else 0)
out.write_text("".join(f"{digest(p)}  {p.relative_to(ROOT).as_posix()}\n" for p in files()))
print(f"wrote {out.name}: {len(files())} files")
