"""`python -m aiomim.confirm fill-protocol`: the values of PROTOCOL.md section 11, written before registration.

Regenerates `studies/confirmatory/excluded_mims.txt` (`exclusions.write`) and `studies/confirmatory/prompt_hashes.tsv`
(`hashes.write`, with the Claude Code CLI version), then writes into the section 11 table:

    SHA-256 of `excluded_mims.txt`                               the file's SHA-256
    SHA-256 of every system prompt and JSON schema the arms use  the file and its number of rows
    Claude Code CLI version                                      `claude --version`

Refused once the tag `confirmatory-protocol-v1` exists: after registration nothing in the protocol changes.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import PROMPT_HASHES_FILE, PROTOCOL_FILE, TAG

ROWS = {
    "excluded": "SHA-256 of `excluded_mims.txt`",
    "prompts": "SHA-256 of every system prompt and JSON schema the arms use",
    "cli": "Claude Code CLI version",
}


def fill_table(text: str, values: dict[str, str]) -> str:
    """The protocol text with the value cell of each section 11 row in `ROWS` replaced; every row must be there."""
    lines = text.splitlines()
    try:
        start = next(i for i, x in enumerate(lines) if x.startswith("## 11."))
    except StopIteration:
        raise ValueError(f"{PROTOCOL_FILE} has no section 11") from None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    found = set()
    for i in range(start, end):
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        for key, label in ROWS.items():
            if lines[i].lstrip().startswith("|") and cells and cells[0] == label:
                lines[i] = f"| {label} | {values[key]} |"
                found.add(key)
    missing = [ROWS[k] for k in ROWS if k not in found]
    if missing:
        raise ValueError(f"section 11 of {PROTOCOL_FILE} has no row for: {missing}")
    return "\n".join(lines) + ("\n" if text.endswith("\n") else "")


def fill(root: Path, version: str | None = None) -> dict[str, Any]:
    from .exclusions import write as write_exclusions
    from .guard import Refused, tag_commit
    from .hashes import cli_version, write as write_hashes

    root = Path(root)
    if tag_commit(root, TAG) is not None:
        raise Refused(f"the tag {TAG} exists: the protocol is registered and is not changed")
    excluded = write_exclusions(root)
    hashes = write_hashes(root, version or cli_version())
    values = {"excluded": f"`{excluded['sha256']}` ({excluded['n']} MIM numbers)",
              "prompts": f"`{PROMPT_HASHES_FILE}` ({hashes['rows']} rows)",
              "cli": f"`{hashes['cli_version']}`"}
    path = root / PROTOCOL_FILE
    path.write_text(fill_table(path.read_text(encoding="utf-8"), values), encoding="utf-8")
    return {"excluded": excluded, "prompt_hashes": hashes, "values": values}
