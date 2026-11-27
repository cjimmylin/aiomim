"""Evidence graph, effort only: high-effort extraction, synopsis terms by rule (Study M).

`strategies.kg.build(effort="high", synopsis="rule")`: the per-paper extraction of
`kg_matched` (stage "extract_matched", the same prompts as "extract") and the writer
of `kg` (`synthesize.synthesize_from_graph`, synopsis from the graph by rule). One of
the two cells between `kg` and `kg_matched` in docs/experiments-round3.md, Study M.
"""

from __future__ import annotations

from pathlib import Path

from ..models import GeneratedEntry, Paper, Seed
from .kg import build


def run(seed: Seed, papers: list[Paper], llm, out_dir: Path) -> GeneratedEntry:
    return build(seed, papers, llm, out_dir, effort="high", synopsis="rule", strategy="kg_effort")
