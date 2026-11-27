"""Evidence graph, synopsis only: medium-effort extraction, synopsis terms chosen by the writer (Study M).

`strategies.kg.build(effort="medium", synopsis="writer")`: the per-paper extraction of
`kg` (stage "extract") and the writer of `kg_matched` (`kg_matched.write_from_graph`,
which chooses the synopsis terms). One of the two cells between `kg` and `kg_matched`
in docs/experiments-round3.md, Study M.
"""

from __future__ import annotations

from pathlib import Path

from ..models import GeneratedEntry, Paper, Seed
from .kg import build


def run(seed: Seed, papers: list[Paper], llm, out_dir: Path) -> GeneratedEntry:
    return build(seed, papers, llm, out_dir, effort="medium", synopsis="writer", strategy="kg_synopsis")
