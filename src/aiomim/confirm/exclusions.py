"""Study C's exclusion list (PROTOCOL.md, section 2): every entry the project has already used.

An entry is used when its MIM number is

* in a data row of an evaluation set, `evalsets/*.tsv` (the first column; header and comment lines skipped);
* in the round-2 shortlist in the header of `evalsets/largeft8.tsv` (entries resolved for the large-entry
  tier, most of them never run);
* the name of a folder (at any depth) under `runs/`.

This study's own files (`evalsets/confirmatory*.tsv`, `runs/confirmatory*/`) are not scanned, so that writing
the list again after the draw gives the same list. The list is written sorted by number, one per line, to
`studies/confirmatory/excluded_mims.txt`; its SHA-256 is that file's.
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

from . import EXCLUDED_FILE, OWN_PREFIX, ROUND2_FILE

_MIM = re.compile(r"\d{6}")


def _by_number(mims) -> list[str]:
    return sorted(set(mims), key=int)


def run_folders(runs: Path, skip_prefix: str = OWN_PREFIX) -> set[str]:
    """Names of folders under `runs` that are MIM numbers, at any depth; top-level `skip_prefix*` not walked."""
    found: set[str] = set()
    if not runs.is_dir():
        return found
    for top in sorted(runs.iterdir()):
        if not top.is_dir() or top.name.startswith(skip_prefix):
            continue
        if _MIM.fullmatch(top.name):
            found.add(top.name)
        for _dirpath, dirnames, _files in os.walk(top):
            found.update(d for d in dirnames if _MIM.fullmatch(d))
    return found


def collect(root: Path, skip_prefix: str = OWN_PREFIX) -> dict[str, Any]:
    """The used entries, with where each kind came from."""
    from ..manyrefs_draw import data_row_mims, shortlist

    root = Path(root)
    rows: set[str] = set()
    files: list[str] = []
    for path in sorted((root / "evalsets").glob("*.tsv")):
        if path.name.startswith(skip_prefix):
            continue
        rows.update(data_row_mims(path.read_text(encoding="utf-8").splitlines()))
        files.append(path.name)
    round2 = root / ROUND2_FILE
    listed = {s["mim"] for s in shortlist(round2.read_text(encoding="utf-8").splitlines())} if round2.exists() else set()
    if round2.exists() and not listed:
        raise RuntimeError(f"no round-2 shortlist found in the header of {ROUND2_FILE}")
    folders = run_folders(root / "runs", skip_prefix)
    every = rows | listed | folders
    return {
        "mims": _by_number(every), "n": len(every),
        "evalset_rows": len(rows), "shortlist_only": len(listed - rows),
        "run_folders_only": len(folders - rows - listed),
        "files": files, "shortlist_file": ROUND2_FILE, "shortlist": len(listed), "run_folders": len(folders),
    }


def text_of(mims: list[str]) -> str:
    return "".join(f"{m}\n" for m in _by_number(mims))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(root: Path) -> dict[str, Any]:
    """Write the list and return its record (count, SHA-256, sources)."""
    root = Path(root)
    record = collect(root)
    path = root / EXCLUDED_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text_of(record["mims"]), encoding="utf-8")
    return {**{k: v for k, v in record.items() if k != "mims"}, "path": EXCLUDED_FILE, "sha256": sha256_file(path)}


def read(root: Path) -> list[str]:
    """The written list, checked to be sorted by number, one six-digit number per line, no repeats."""
    lines = (Path(root) / EXCLUDED_FILE).read_text(encoding="utf-8").splitlines()
    if not all(_MIM.fullmatch(x) for x in lines) or lines != _by_number(lines):
        raise ValueError(f"{EXCLUDED_FILE} is not a sorted list of six-digit MIM numbers, one per line")
    return lines
