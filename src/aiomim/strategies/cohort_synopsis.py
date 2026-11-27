"""Case table, synopsis only: medium-effort case extraction, synopsis and inheritance chosen by the writer
(Study M).

`strategies.cohort.build(effort="medium", synopsis="writer")`: the per-paper case
extraction of `cohort` (stage "cases") and the writer of `cohort_matched`
(`cohort_matched.render_entry`, which chooses the synopsis terms and the inheritance
in one reply). One of the two cells between `cohort` and `cohort_matched` in
docs/experiments-round3.md, Study M.
"""

from __future__ import annotations

from pathlib import Path

from ..models import GeneratedEntry, Paper, Seed
from .cohort import build


def run(seed: Seed, papers: list[Paper], llm, out_dir: Path) -> GeneratedEntry:
    return build(seed, papers, llm, out_dir, effort="medium", synopsis="writer", strategy="cohort_synopsis")
