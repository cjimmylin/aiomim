"""SHA-256 of every system prompt and JSON schema Study C's arms and its scoring and audit steps send.

One row per (arm or step, stage, prompt): the stage the call is made at, the module constant that holds the
system prompt, the reply schema, the tools (the agent only), the model and effort of the stage
(`config.DEFAULT_MODEL`, `config.DEFAULT_EFFORT`), and the SHA-256 of

* the system prompt as sent (`--system-prompt`, UTF-8);
* the JSON schema as sent (`--json-schema`: `json.dumps(llm.schema_for(model))`, UTF-8).

Rows marked "batched" are sent only for an entry whose papers exceed direct reading's one-prompt budget
(600,000 characters); "normalize" rows only when a clinical-synopsis phrase has no exact HPO match.
The file's header records the model ID, the effort of every stage and the Claude Code CLI version.
`check` compares the code as it is with the file, which `runner.run` requires to match.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

from . import PROMPT_HASHES_FILE

COLUMNS = ("unit", "kind", "stage", "prompt", "schema", "tools", "model", "effort", "system_sha256",
           "schema_sha256", "note")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def specs() -> list[dict[str, Any]]:
    """(unit, kind, stage, prompt name, system text, schema class, tools, note) for every call of the study."""
    from ..auditstress import COMPLETE_SYSTEM, XOmissions
    from ..evaluate import MATCH_SYSTEM, XPairs
    from ..extract import EXTRACT_SYSTEM, NORMALIZE_SYSTEM, XChoices, XExtraction
    from ..facts import MARK_SYSTEM, SPLIT_SYSTEM, XMarks, XSplit
    from ..gaps import GAPS_SYSTEM, XGapVerdicts
    from ..strategies.agent import AGENT_SYSTEM, AEntry
    from ..strategies.closedbook import CLOSEDBOOK_SYSTEM
    from ..strategies.cohort import CASES_STAGES, CASES_SYSTEM, XCases
    from ..strategies.cohort_matched import COHORT_MATCHED_SYSTEM, CMEntry
    from ..strategies.direct import MERGE_SYSTEM, MEntry
    from ..strategies.direct_checklist import CHECKLIST_SYSTEM
    from ..strategies.direct_checklist_complete import REVISE_CHECKLIST_SYSTEM
    from ..strategies.kg import EXTRACT_STAGES
    from ..strategies.kg_matched import KG_MATCHED_SYSTEM, KMEntry
    from ..synthesize import DIRECT_SYSTEM, DEntry
    from ..verify import DECOMPOSE_SYSTEM, VERIFY_SYSTEM, XAudit, XClaimSets

    def row(unit, kind, stage, name, system, schema, tools=(), note=""):
        return {"unit": unit, "kind": kind, "stage": stage, "prompt": name, "system": system, "schema_cls": schema,
                "tools": ",".join(tools), "note": note}

    normalize = ("normalize", "extract.NORMALIZE_SYSTEM", NORMALIZE_SYSTEM, XChoices)
    merge = ("synthesize", "strategies.direct.MERGE_SYSTEM", MERGE_SYSTEM, MEntry)
    out = [
        row("direct", "arm", "synthesize", "synthesize.DIRECT_SYSTEM", DIRECT_SYSTEM, DEntry),
        row("direct", "arm", *merge, note="batched"),
        row("direct", "arm", *normalize, note="normalize"),
        row("hidden", "arm", "synthesize", "synthesize.DIRECT_SYSTEM", DIRECT_SYSTEM, DEntry,
            note="full-text papers given as abstract only"),
        row("hidden", "arm", *merge, note="batched"),
        row("hidden", "arm", *normalize, note="normalize"),
        row("recommended", "arm", "synthesize", "strategies.direct_checklist.CHECKLIST_SYSTEM", CHECKLIST_SYSTEM,
            DEntry, note="the checklist draft"),
        row("recommended", "arm", *merge, note="batched"),
        row("recommended", "arm", "complete", "auditstress.COMPLETE_SYSTEM", COMPLETE_SYSTEM, XOmissions,
            note="the completeness check, per paper"),
        row("recommended", "arm", "revise", "strategies.direct_checklist_complete.REVISE_CHECKLIST_SYSTEM",
            REVISE_CHECKLIST_SYSTEM, DEntry, note="the revision"),
        row("recommended", "arm", *normalize, note="normalize"),
        row("agent", "arm", "agent", "strategies.agent.AGENT_SYSTEM", AGENT_SYSTEM, AEntry, ("Read", "Grep", "Glob")),
        row("agent", "arm", *normalize, note="normalize"),
        row("kg_matched", "arm", EXTRACT_STAGES["high"], "extract.EXTRACT_SYSTEM", EXTRACT_SYSTEM, XExtraction,
            note="per-paper extraction"),
        row("kg_matched", "arm", *normalize, note="normalize"),
        row("kg_matched", "arm", "synthesize", "strategies.kg_matched.KG_MATCHED_SYSTEM", KG_MATCHED_SYSTEM, KMEntry),
        row("cohort_matched", "arm", CASES_STAGES["high"], "strategies.cohort.CASES_SYSTEM", CASES_SYSTEM, XCases,
            note="per-paper case records"),
        row("cohort_matched", "arm", *normalize, note="normalize"),
        row("cohort_matched", "arm", "synthesize", "strategies.cohort_matched.COHORT_MATCHED_SYSTEM",
            COHORT_MATCHED_SYSTEM, CMEntry),
        row("closedbook", "arm", "recall", "strategies.closedbook.CLOSEDBOOK_SYSTEM", CLOSEDBOOK_SYSTEM, DEntry),
        row("closedbook", "arm", *normalize, note="normalize"),
        row("fact split", "step", "judge", "facts.SPLIT_SYSTEM", SPLIT_SYSTEM, XSplit, note="before any draft"),
        row("availability", "step", "judge", "gaps.GAPS_SYSTEM", GAPS_SYSTEM, XGapVerdicts,
            note="'stated' judgements, before any draft"),
        row("marking", "step", "judge", "facts.MARK_SYSTEM", MARK_SYSTEM, XMarks),
        row("variant matching", "step", "judge", "evaluate.MATCH_SYSTEM", MATCH_SYSTEM, XPairs,
            note="part of scoring (allelic variants)"),
        row("claim audit", "step", "verify", "verify.DECOMPOSE_SYSTEM", DECOMPOSE_SYSTEM, XClaimSets,
            note="claims of each paragraph"),
        row("claim audit", "step", "verify", "verify.VERIFY_SYSTEM", VERIFY_SYSTEM, XAudit,
            note="claims against each cited paper"),
    ]
    return out


def cli_version() -> str:
    from ..config import get_settings
    try:
        return subprocess.run([get_settings().claude_bin, "--version"], capture_output=True, text=True,
                              timeout=60).stdout.strip() or "unknown (no output)"
    except Exception as exc:  # noqa: BLE001 - recorded as unknown
        return f"unknown ({type(exc).__name__})"


def rows() -> list[dict[str, str]]:
    from ..config import DEFAULT_EFFORT, DEFAULT_MODEL
    from ..llm import schema_for

    out = []
    for s in specs():
        out.append({
            "unit": s["unit"], "kind": s["kind"], "stage": s["stage"], "prompt": s["prompt"],
            "schema": f"{s['schema_cls'].__module__.removeprefix('aiomim.')}.{s['schema_cls'].__name__}",
            "tools": s["tools"] or "-", "model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT[s["stage"]],
            "system_sha256": _sha(s["system"]), "schema_sha256": _sha(json.dumps(schema_for(s["schema_cls"]))),
            "note": s["note"] or "-",
        })
    keys = [(r["unit"], r["stage"], r["prompt"]) for r in out]
    if len(keys) != len(set(keys)):
        raise RuntimeError("two rows share (unit, stage, prompt)")
    return out


def header(version: str) -> list[str]:
    from ..config import DEFAULT_EFFORT, DEFAULT_MODEL
    return [
        "Study C (studies/confirmatory/PROTOCOL.md, section 11): SHA-256 of every system prompt and JSON schema "
        "the arms and the scoring and audit steps send. Written by `python -m aiomim.confirm hashes`.",
        "system_sha256: the system prompt as sent (UTF-8). schema_sha256: json.dumps(llm.schema_for(<schema>)), "
        "the JSON schema as sent. 'batched': sent only above 600,000 characters of paper text; 'normalize': only "
        "for a synopsis phrase with no exact HPO match.",
        f"model: {DEFAULT_MODEL}",
        "effort per stage (config.DEFAULT_EFFORT): " + "; ".join(f"{k}={v}" for k, v in DEFAULT_EFFORT.items()),
        f"claude_cli_version: {version}",
    ]


def write(root: Path, version: str | None = None) -> dict[str, Any]:
    version = version or cli_version()
    table = rows()
    lines = [f"# {h}" for h in header(version)] + ["\t".join(COLUMNS)]
    lines += ["\t".join(r[c] for c in COLUMNS) for r in table]
    path = Path(root) / PROMPT_HASHES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"path": PROMPT_HASHES_FILE, "rows": len(table), "cli_version": version,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def read(root: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    """(header fields, rows) of the written file."""
    fields: dict[str, str] = {}
    out: list[dict[str, str]] = []
    cols: list[str] | None = None
    for line in (Path(root) / PROMPT_HASHES_FILE).read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            key, sep, value = line[2:].partition(": ")
            if sep and key in ("model", "claude_cli_version"):
                fields[key] = value
            continue
        parts = line.split("\t")
        if cols is None:
            cols = parts
            continue
        out.append(dict(zip(cols, parts)))
    return fields, out


def check(root: Path) -> list[str]:
    """Differences between the code as it is and the written file (empty when they agree); the CLI version is
    not compared (it is recorded per run)."""
    _, written = read(root)
    now = rows()
    key = lambda r: (r["unit"], r["stage"], r["prompt"])  # noqa: E731
    w, n = {key(r): r for r in written}, {key(r): r for r in now}
    out = [f"missing from the file: {k}" for k in n if k not in w]
    out += [f"no longer sent: {k}" for k in w if k not in n]
    for k in n:
        if k in w:
            diff = [c for c in COLUMNS if c != "note" and w[k].get(c) != n[k][c]]
            if diff:
                out.append(f"{k}: {', '.join(diff)} differ")
    return out
