"""Write a shareable copy of a run: everything the pipeline produced, without gold text.

Every text file written is redacted (`aiomim.redact`): a passage of 60 or more characters identical to the curator
text of the run's entries, or to any other curator text available locally (other runs' gold.json, the gold cache),
is replaced by a marker, in JSON string values only. Per-file counts (never the removed
text) go to `redactions.json` in the output folder. The run itself is not changed, so scores are not affected.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from .redact import (CuratorIndex, Removed, all_curator_index, curator_texts, entry_gold, record, redact_content,
                     run_curator_index)

log = logging.getLogger(__name__)

# Per-entry files copied as they are. gold.json and gold_facts.json (OMIM-derived) are deliberately absent.
COPY = ("seed.json", "retrieval.json", "papers.json", "extractions.json", "kg.json", "kg_triples.tsv",
        "cohort.json", "recall.memory_audit.json", "usage.json", "updates.json", "updates.md")
ENTRY_GLOBS = ("entry.*.json", "entry.*.md")
RUN_FILES = ("summary.json", "strategies.json", "strategies.md", "strategies.by_availability.json",
             "strategies.by_availability.md", "comparison.json", "comparison.md",
             "backtest.json", "audit_check.json", "audit_control.json", "adjudication.json", "candidate_corrections.md")
RUN_GLOBS = ("knowledge_graph.*.tsv",)
FROZEN_KEYS = ("gold_text_frozen", "gold_text_frozen_whole")


def _redact(evaluation: dict) -> dict:
    """Drop OMIM-authored wording from an evaluation; keep every score and fact verdict count."""
    for para in (evaluation.get("gold_text") or {}).get("paragraphs", []):
        para.pop("reference", None)
        para.pop("draft", None)  # the draft's own text is in entry.<strategy>.json
        # The judged facts restate the reference sentence by sentence; keep only their verdicts.
        para["facts"] = [{"status": f.get("status")} for f in para.get("facts", [])]
    # Frozen-list scores: the fact wording is only in gold_facts.json (never exported);
    # the judge's notes restate the facts too, so only ids and statuses leave.
    for key in FROZEN_KEYS:
        for para in (evaluation.get(key) or {}).get("paragraphs", []):
            for field in ("reference", "draft", "text"):
                para.pop(field, None)
            para["facts"] = [{"id": f.get("id"), "status": f.get("status")} for f in para.get("facts", [])]
    return evaluation


def _compact(data) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def _curator_index(run_dir: Path) -> CuratorIndex:
    """Curator text of the run's entries; an entry folder without gold.json takes its record from elsewhere."""
    index = run_curator_index(run_dir)
    extra: list[str] = []
    for entry_dir in sorted(p for p in run_dir.iterdir() if p.is_dir() and p.name.isdigit()):
        if (entry_dir / "gold.json").exists():
            continue
        gp = entry_gold(None, run_dir.name, entry_dir.name)
        if gp is None:
            log.warning("export: no local gold record for %s; its files are checked against the run's entries only",
                        entry_dir.name)
            continue
        extra += curator_texts(json.loads(gp.read_text(encoding="utf-8")))
    if not extra:
        return index
    return CuratorIndex([*index.texts, *extra], names=[n for group in index.names.values() for n in group])


def export_run(run_dir: Path, out: str | Path) -> int:
    run_dir, out = Path(run_dir), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    index = CuratorIndex.union(_curator_index(run_dir), all_curator_index())
    counts: dict[str, Removed] = {}

    def emit(target: Path, text: str) -> None:
        text, removed = redact_content(text, target.suffix, index)
        target.write_text(text, encoding="utf-8")
        counts[target.relative_to(out).as_posix()] = removed

    for name in RUN_FILES:
        if (run_dir / name).exists():
            emit(out / name, (run_dir / name).read_text(encoding="utf-8"))
    for pattern in RUN_GLOBS:
        for path in run_dir.glob(pattern):
            emit(out / path.name, path.read_text(encoding="utf-8"))

    rows = []
    for entry_dir in sorted(p for p in run_dir.iterdir() if p.is_dir()):
        if not list(entry_dir.glob("entry.*.json")) and not (entry_dir / "updates.json").exists():
            continue
        target = out / entry_dir.name
        target.mkdir(exist_ok=True)
        files = [entry_dir / name for name in COPY] + [f for g in ENTRY_GLOBS for f in sorted(entry_dir.glob(g))]
        for path in files:
            if not path.exists():
                continue
            if path.suffix == ".json":
                # Compact JSON: these are data files, and a hundred entries add up.
                emit(target / path.name, _compact(json.loads(path.read_text(encoding="utf-8"))))
            else:
                emit(target / path.name, path.read_text(encoding="utf-8"))
        for eval_path in entry_dir.glob("eval.*.json"):
            emit(target / eval_path.name, _compact(_redact(json.loads(eval_path.read_text(encoding="utf-8")))))
        seed = json.loads((entry_dir / "seed.json").read_text()) if (entry_dir / "seed.json").exists() else {}
        rows.append((entry_dir.name, seed.get("title", "")))

    from .strategies import STRATEGIES

    present = [s for s in STRATEGIES if any((out / name / f"entry.{s}.md").exists() for name, _ in rows)]
    lines = ["# Generated entries", "",
             "Machine-drafted and unreviewed. Each folder holds one draft per generation strategy (`entry.<strategy>.md` "
             "and `.json`, the latter with the audit's verdict on every claim), the evidence behind them "
             "(`extractions.json`, `kg.json`, `cohort.json` where the strategy produces them) and the scores against "
             "OMIM (`eval.<strategy>.json`).", "",
             "Strategies: " + "; ".join(f"`{s}` = {STRATEGIES[s].label}" for s in present) + ".", "",
             "| Entry | Title | Drafts |", "|---|---|---|"]
    for name, title in rows:
        links = " · ".join(f"[{s}]({name}/entry.{s}.md)" for s in present if (out / name / f"entry.{s}.md").exists())
        lines.append(f"| {name} | {title.title()} | {links} |")
    emit(out / "README.md", "\n".join(lines) + "\n")
    record(out, counts, accumulate=False)
    return len(rows)
