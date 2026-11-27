"""Evidence graph: extract quote-backed findings, build the knowledge graph, write from it.

Two settings, independent of each other (`build`):

    effort    "medium": per-paper extraction at stage "extract" (the main strategy);
              "high": the same prompts at stage "extract_matched", the writer's effort.
    synopsis  "rule": the writer is `synthesize.synthesize_from_graph` and the clinical
              synopsis comes from the graph by rule (`_synopsis_from_graph`);
              "writer": the writer of `kg_matched` (`kg_matched.write_from_graph`),
              which chooses the synopsis terms itself.

The four cells are four strategies: `kg` (medium, rule), `kg_effort` (high, rule),
`kg_synopsis` (medium, writer) and `kg_matched` (high, writer). No prompt differs
from the one its setting names, so `kg` and `kg_matched` send exactly the requests
they sent before the settings were separated, and the two new cells reuse the
cached extraction of the cell that shares their effort.

`kg_hybrid` is `build(effort="high", synopsis="writer", hybrid=True)`: the writer
also reads the papers' text (see kg_matched.py).
"""

from __future__ import annotations

import logging
from pathlib import Path

from ..extract import extract_papers, ground_phenotypes
from ..kg import build_graph
from ..models import GeneratedEntry, Paper, Seed
from ..synthesize import synthesize_from_graph

log = logging.getLogger(__name__)

#: Extraction effort -> the stage whose model and effort the per-paper calls use.
EXTRACT_STAGES = {"medium": "extract", "high": "extract_matched"}
SYNOPSIS_SOURCES = ("rule", "writer")


def _count(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return out


def build(seed: Seed, papers: list[Paper], llm, out_dir: Path, *, effort: str = "medium",
          synopsis: str = "rule", strategy: str = "kg", hybrid: bool = False) -> GeneratedEntry:
    """The evidence graph with extraction `effort` ("medium" | "high") and `synopsis` source ("rule" | "writer").

    The main cell (medium, rule) keeps the main strategy's file names (`extractions.json`,
    `kg.json`, `kg_triples.tsv`) and its meta; every other cell writes
    `extractions.<strategy>.json` and `kg.<strategy>.json` (the per-entry folder is
    shared) and records the extraction stage and effort, as `kg_matched` always did.
    """
    from ..pipeline import _write

    if effort not in EXTRACT_STAGES or synopsis not in SYNOPSIS_SOURCES:
        raise ValueError(f"unknown setting: effort={effort!r}, synopsis={synopsis!r}")
    if hybrid and synopsis != "writer":
        raise ValueError("the hybrid writer always chooses the synopsis terms")
    stage = EXTRACT_STAGES[effort]
    main = effort == "medium" and synopsis == "rule" and not hybrid

    extractions = extract_papers(seed, papers, llm, stage=stage)
    hpo_stats = ground_phenotypes(extractions, llm)
    suffix = "" if main else f".{strategy}"
    _write(out_dir / f"extractions{suffix}.json", [e.model_dump() for e in extractions])
    kg = build_graph(seed, papers, extractions)
    _write(out_dir / f"kg{suffix}.json", kg.to_json())
    if main:
        _write(out_dir / "kg_triples.tsv",
               "subject\tpredicate\tobject\tpmids\n" + "\n".join("\t".join(row) for row in kg.triples()) + "\n")
        log.info("[%s] graph: %s", seed.mim or seed.title, kg.stats()["nodes"])
    else:
        log.info("[%s] %s graph: %s", seed.mim or seed.title, strategy, kg.stats()["nodes"])

    if synopsis == "rule":
        entry = synthesize_from_graph(seed, kg, llm)
    else:
        from .kg_matched import write_from_graph
        entry = write_from_graph(seed, kg, papers, llm, hybrid=hybrid, strategy=strategy)

    n_found = sum(len(e.findings) for e in extractions)
    n_dropped = sum(len(e.dropped_findings) for e in extractions)
    entry.meta["extraction"] = {
        **({} if main else {"stage": stage, "effort": llm.settings.effort_for(stage)}),
        "findings_kept": n_found, "findings_dropped_ungrounded": n_dropped,
        "quote_grounding_rate": round(n_found / (n_found + n_dropped), 3) if n_found + n_dropped else None,
        "papers_by_relevance": _count(e.relevance for e in extractions),
        "papers_failed": [e.pmid for e in extractions if e.error and not e.findings],
        "hpo_resolution": hpo_stats,
    }
    if (effort == "high") != (synopsis == "writer"):
        # The two cells that change one setting (kg_effort, kg_synopsis) record their
        # settings; kg and kg_matched keep their meta exactly as it was.
        entry.meta["settings"] = {"extraction_effort": effort, "synopsis": synopsis}
    return entry


def run(seed: Seed, papers: list[Paper], llm, out_dir: Path) -> GeneratedEntry:
    return build(seed, papers, llm, out_dir, effort="medium", synopsis="rule", strategy="kg")
