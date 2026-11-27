"""Case table, effort only: high-effort case extraction, synopsis and inheritance by rule (Study M).

`strategies.cohort.build(effort="high", synopsis="rule")`: the per-paper case
extraction of `cohort_matched` (stage "cases_matched", the same prompts as "cases")
and the writer of `cohort` (COHORT_SYSTEM; synopsis from the table and inheritance
by rule). One of the two cells between `cohort` and `cohort_matched` in
docs/experiments-round3.md, Study M.
"""

from __future__ import annotations

from pathlib import Path

from ..models import GeneratedEntry, Paper, Seed
from .cohort import build


def run(seed: Seed, papers: list[Paper], llm, out_dir: Path) -> GeneratedEntry:
    return build(seed, papers, llm, out_dir, effort="high", synopsis="rule", strategy="cohort_effort")
