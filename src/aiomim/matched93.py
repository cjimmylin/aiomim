"""Study M of docs/experiments-round3.md: matched settings on all 93 entries of the main comparison.

Ten cells per entry, all scored without the audit's repair round:

    direct           direct reading            rebuilt from the cache (the main run's writer reply)
    agent            agentic curator           rebuilt from the cache (Study L's small-entry baseline)
    kg               evidence graph, main      rebuilt from the cache: medium extraction, synopsis by rule
    kg_effort        … effort only             new: high extraction, synopsis by rule
    kg_synopsis      … synopsis only           new: medium extraction (cached), synopsis by the writer
    kg_matched       … matched                 high extraction, synopsis by the writer (cached on ablation40)
    cohort, cohort_effort, cohort_synopsis, cohort_matched
                     the same four cells for the case table (synopsis source "writer" also
                     chooses the inheritance, as one prompt chooses both)

The two settings are those of `strategies.kg.build` and `strategies.cohort.build`; no
prompt changes. A rebuilt cell runs its strategy with a model that only reads the cache
(`secondhand.CacheOnly`): a miss is an error, never a fresh call. The cached audit and
repair round is then replayed on a copy, also from the cache, and must give back the
main run's stored final draft, or the rebuild is not the main run's draft and the cell
stops there (as `directplus.rebuild_baseline`). The draft kept is the one before the
audit. A new cell runs its strategy once; nothing is audited or repaired.

Scoring is the main comparison's, with no adaptive judge: the frozen fact lists
(`facts.eval_gold_text_frozen`, a list missing from the store is an error), the
"stated in the supplied text" judgements already in `gold_facts.json`, the clinical
synopsis HPO F1 measures and the allelic variants (`evaluate`), read through
`compare.prepare_eval` (its empty-prediction rule).

Stops (fixed in the design): a stopped extraction call drops its paper (the draft is
`incomplete`); a stopped writer call leaves no draft (`no_draft`). Nothing is retried
or reworded. A stopped reply is cached by `llm.LLM`, so a rerun meets the same stop.

Every new model call is counted in one ledger, `runs/matched93/ledger.json`, against
`CALL_CAP` (6,000) for the whole study, pilot included. At the cap the call is refused,
the cell it belonged to is not saved, and the run stops. Rerunning continues where it
stopped: a cell whose draft or score file exists is skipped, and the calls already made
are read from the cache at no cost. A step that had a call refused by the cap or by the
subscription's usage limit is never saved half done (some scoring code falls back
quietly when a call fails). The usage limit (`LLMLimitReached`) stops the run and is
raised again at the end.

    python -m aiomim.matched93 setup
    python -m aiomim.matched93 run [--entries 600204,600251] [--cells ...] [--jobs 2] [--limit N]
    python -m aiomim.matched93 summarise          # completion, stops, calls: runs/matched93/summary.{json,md}
    python -m aiomim.matched93 report [--out results/matched93]
    python -m aiomim.matched93 project            # calls and list price for the entries not yet run

Layout (runs/ is not tracked; OMIM-derived files stay there):

    runs/matched93/entries.json                       the 93 entries, the ablation40 sets, how they were found
    runs/matched93/settings.json                      model, efforts and CLI version the run was set up with
    runs/matched93/ledger.json                        every new call, by cell and step, and the cap
    runs/matched93/progress.log                       one line per finished or failed step
    runs/matched93/<mim>/{seed,gold,papers,gold_facts,source}.json   copied from runs/omim100
    runs/matched93/<mim>/entry.<cell>.json|.md        the unrepaired draft (or the record of a stopped writer)
    runs/matched93/<mim>/eval.<cell>.json             its scores
    runs/matched93/<mim>/failed.<cell>.json           why a step could not run (a rebuild that is not exact)
    runs/matched93/<mim>/usage.json                   calls, cache hits, list price and wall time per cell and step
    runs/matched93/<mim>/extractions*.json, kg*.json, cohort*.json   the strategies' working files
"""

from __future__ import annotations

import argparse
import copy
import json
import logging
import random
import shutil
import statistics
import subprocess
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .config import DEFAULT_EFFORT, DEFAULT_MODEL, get_settings
from .llm import LLMLimitReached, LLMRefusal

log = logging.getLogger(__name__)

RUN = "matched93"
SOURCE_RUN = "omim100"
ABLATION_RUN = "ablation40"
CALL_CAP = 6000
BOOTSTRAP_SEED = 7          # as `compare`; 10,000 resamples (`compare._bootstrap_ci`)
LEDGER = "ledger.json"

REBUILT = ("direct", "agent", "kg", "cohort")
NEW = ("kg_matched", "kg_effort", "kg_synopsis", "cohort_matched", "cohort_effort", "cohort_synopsis")
CELLS = ("direct", "agent", "kg", "kg_effort", "kg_synopsis", "kg_matched",
         "cohort", "cohort_effort", "cohort_synopsis", "cohort_matched")
# Within an entry, cells run one after the other in this order: the matched cell makes the
# high-effort extraction, and the effort-only cell then reads it from the cache.
ORDER = ("direct", "agent", "kg", "cohort", "kg_matched", "kg_effort", "kg_synopsis",
         "cohort_matched", "cohort_effort", "cohort_synopsis")
#: strategy -> (extraction effort, synopsis source) -> cell
FACTORIAL = {
    "kg": {("medium", "rule"): "kg", ("high", "rule"): "kg_effort",
           ("medium", "writer"): "kg_synopsis", ("high", "writer"): "kg_matched"},
    "cohort": {("medium", "rule"): "cohort", ("high", "rule"): "cohort_effort",
               ("medium", "writer"): "cohort_synopsis", ("high", "writer"): "cohort_matched"},
}
BASELINE = "direct"
PRIMARY = (("kg_matched", "direct"), ("cohort_matched", "direct"))
BRIDGE = (("kg_matched", "kg"), ("cohort_matched", "cohort"))
# The arms of Study M's comparisons (the agent is scored for Study L only); the all-arms
# sensitivity rule asks for entries every one of them completed.
COMPARED = ("direct", "kg", "kg_effort", "kg_synopsis", "kg_matched",
            "cohort", "cohort_effort", "cohort_synopsis", "cohort_matched")
LABELS = {
    "direct": "Direct reading", "agent": "Agentic curator",
    "kg": "Evidence graph, main", "kg_effort": "Evidence graph, effort only",
    "kg_synopsis": "Evidence graph, synopsis only", "kg_matched": "Evidence graph, matched",
    "cohort": "Case table, main", "cohort_effort": "Case table, effort only",
    "cohort_synopsis": "Case table, synopsis only", "cohort_matched": "Case table, matched",
}
STRATEGY_LABELS = {"kg": "Evidence graph", "cohort": "Case table first"}
# (key, label); every one is higher-is-better.
MEASURES = (
    ("facts", "OMIM facts conveyed"),
    ("stated", "OMIM facts conveyed, facts the supplied text states"),
    ("hpo_exact_f1", "Clinical synopsis HPO F1, exact"),
    ("hpo_hierarchical_f1", "Clinical synopsis HPO F1, hierarchical"),
    ("hpo_semantic_f1", "Clinical synopsis HPO F1, semantic"),
    ("variant_recall", "OMIM allelic variants recovered"),
    ("variant_precision", "Generated variants that are OMIM variants"),
)
FACTORIAL_MEASURES = ("facts", "hpo_exact_f1", "hpo_hierarchical_f1")
STEPS = ("generate", "score")
# The settings the main run and the ablation were made with: anything else changes the cache keys.
STAGE_EFFORTS = {s: DEFAULT_EFFORT[s] for s in ("extract", "extract_matched", "cases", "cases_matched",
                                                 "normalize", "synthesize", "verify", "judge", "agent")}

_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path: Path, data: Any) -> None:
    from .pipeline import _write as write
    write(path, data)


def run_dir_of(name: str = RUN) -> Path:
    return get_settings().runs / name


def _progress(run_dir: Path, **row: Any) -> None:
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}
    with _lock:
        run_dir.mkdir(parents=True, exist_ok=True)
        with (run_dir / "progress.log").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def _by_number(mims) -> list[str]:
    return sorted(mims, key=lambda m: (int(m) if str(m).isdigit() else 10**9, str(m)))


def check_settings(settings=None) -> dict[str, Any]:
    """The model and efforts of every stage the study calls, which must be the main run's."""
    settings = settings or get_settings()
    got = {s: {"model": settings.model_for(s), "effort": settings.effort_for(s)} for s in STAGE_EFFORTS}
    wrong = {s: v for s, v in got.items() if v != {"model": DEFAULT_MODEL, "effort": STAGE_EFFORTS[s]}}
    if wrong or settings.replicate:
        raise RuntimeError(f"settings differ from the main run's, so the cache would not serve it: {wrong}"
                           + (f"; replicate salt {settings.replicate!r}" if settings.replicate else ""))
    return got


# --------------------------------------------------------------------------- #
# Which entries
# --------------------------------------------------------------------------- #


def compared_entries(run: str) -> tuple[list[str], list[str]]:
    """(entries complete for every strategy of the run, every entry folder): `compare.compare_strategies`'s rule."""
    from .compare import completion_status
    status = completion_status(run_dir_of(run))
    complete = [{e for e, r in rows.items() if r["status"] == "complete"} for rows in status.values()]
    folders = sorted({e for rows in status.values() for e in rows})
    return _by_number(set.intersection(*complete)) if complete else [], _by_number(folders)


def setup(name: str = RUN) -> dict[str, Any]:
    """Find the 93 entries and the ablation40 sets, and copy each entry's inputs from the main run."""
    from .strategies import CORE

    run_dir = run_dir_of(name)
    main, main_all = compared_entries(SOURCE_RUN)
    from .compare import completion_status
    strategies = sorted(completion_status(run_dir_of(SOURCE_RUN)))
    if set(strategies) != set(CORE):
        raise RuntimeError(f"run {SOURCE_RUN} holds {strategies}, not the main comparison's {CORE}")
    stored = Path("results") / SOURCE_RUN / "strategies.json"
    check = None
    if stored.exists():
        s = _read(stored)
        check = {"file": str(stored), "n_entries": s["n_entries"], "left_out": s["left_out"],
                 "agrees": s["n_entries"] == len(main) and sorted(s["left_out"]) == sorted(set(main_all) - set(main))}
        if not check["agrees"]:
            raise RuntimeError(f"the compared entries do not match {stored}: {check}")
    if len(main) != 93:
        raise RuntimeError(f"expected 93 compared entries in run {SOURCE_RUN}, found {len(main)}")
    abl_compared, abl_all = compared_entries(ABLATION_RUN)
    if not set(abl_all) <= set(main):
        raise RuntimeError(f"ablation40 entries outside the 93: {sorted(set(abl_all) - set(main))}")
    same_inputs = {}
    for mim in abl_all:
        same_inputs[mim] = all(_read(run_dir_of(SOURCE_RUN) / mim / f) == _read(run_dir_of(ABLATION_RUN) / mim / f)
                               for f in ("seed.json", "papers.json"))
    record = {
        "entries": main, "n": len(main),
        "rule": f"complete for every strategy of run {SOURCE_RUN} ({', '.join(strategies)}): "
                "compare.completion_status, as compare.compare_strategies selects its entries",
        "left_out": sorted(set(main_all) - set(main)), "check": check,
        "ablation40_entries": abl_all, "ablation40_compared": abl_compared,
        "other_entries": [m for m in main if m not in set(abl_compared)],
        "not_in_ablation40": [m for m in main if m not in set(abl_all)],
        "ablation40_same_seed_and_papers": same_inputs,
    }
    if len(abl_compared) != 38 or len(abl_all) != 40:
        raise RuntimeError(f"expected 40 ablation40 entries, 38 compared; found {len(abl_all)}, {len(abl_compared)}")
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "entries.json"
    if path.exists() and _read(path)["entries"] != main:
        raise RuntimeError(f"{path} exists with other entries; not overwritten")
    _write(path, record)
    settings_path = run_dir / "settings.json"
    if not settings_path.exists():
        _write(settings_path, {"stages": check_settings(), "cli_version": _cli_version(),
                               "call_cap": CALL_CAP, "created": time.strftime("%Y-%m-%dT%H:%M:%S")})
    src_root = run_dir_of(SOURCE_RUN)
    for mim in main:
        out = run_dir / mim
        out.mkdir(parents=True, exist_ok=True)
        for f in ("seed.json", "gold.json", "papers.json", "gold_facts.json"):
            if not (out / f).exists():
                shutil.copy2(src_root / mim / f, out / f)
        if not (out / "source.json").exists():
            (out / "source.json").write_text(json.dumps({"source_run": SOURCE_RUN, "mim": mim}), encoding="utf-8")
    return record


def _cli_version() -> str:
    try:
        return subprocess.run([get_settings().claude_bin, "--version"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except Exception as exc:  # noqa: BLE001 - recorded, not needed to run
        return f"unknown ({type(exc).__name__})"


def entries_of(run_dir: Path) -> list[str]:
    return _read(run_dir / "entries.json")["entries"]


# --------------------------------------------------------------------------- #
# The ledger and the cap
# --------------------------------------------------------------------------- #


class CapReached(LLMLimitReached):
    """The study's cap of new calls is reached. A subclass of the usage limit, so that every
    layer that lets the usage limit through (`LLM.call`, `LLM.map`) lets this through too."""


_FIELDS = ("calls", "cost_usd", "input_tokens", "output_tokens", "safety_stops", "refusals", "errors",
           "limit_hits")


def _blank() -> dict[str, Any]:
    return {**{k: 0 for k in _FIELDS}, "cost_usd": 0.0}


class Ledger:
    """Every new model call of the study, in one file shared by threads and processes (`fcntl` lock).

    A call takes its slot before it is made (so the cap counts calls made, failed or not)
    and is refused once `cap` slots are taken. Totals, and the same by cell and step.
    """

    def __init__(self, path: Path, cap: int | None = None):
        self.path, self.cap = Path(path), CALL_CAP if cap is None else cap
        self.lock = threading.Lock()

    def read(self) -> dict[str, Any]:
        if self.path.exists():
            return json.loads(self.path.read_text(encoding="utf-8"))
        return {**_blank(), "cap": self.cap, "by_effort": {}, "by_cell": {}}

    def _update(self, change):
        import fcntl
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock, open(self.path.with_suffix(".lock"), "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            data = self.read()
            result = change(data)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
            tmp.replace(self.path)
            return result

    @staticmethod
    def _bump(data: dict[str, Any], cell: str, step: str, **delta: Any) -> None:
        cell_row = data.setdefault("by_cell", {}).setdefault(cell, {**_blank(), "by_step": {}})
        step_row = cell_row.setdefault("by_step", {}).setdefault(step, _blank())
        for target in (data, cell_row, step_row):
            for k, v in delta.items():
                if k == "effort":
                    if target is data:
                        data.setdefault("by_effort", {})[v] = data.get("by_effort", {}).get(v, 0) + 1
                elif k == "cost_usd":
                    target[k] = round(target.get(k, 0.0) + v, 4)
                else:
                    target[k] = target.get(k, 0) + v

    def take(self, cell: str, step: str) -> bool:
        def change(data):
            data["cap"] = self.cap
            if data.get("calls", 0) >= self.cap:
                return False
            self._bump(data, cell, step, calls=1)
            return True
        return self._update(change)

    def note(self, cell: str, step: str, **delta: Any) -> None:
        self._update(lambda data: self._bump(data, cell, step, **delta))

    def used(self) -> int:
        return self.read().get("calls", 0)


class CellBackend:
    """One cell's and step's view of the ledger around the real backend.

    Remembers whether any of its calls was refused by the cap or met the usage limit
    (`cut`): the step is then not saved, even where the scoring code swallowed the error.
    """

    def __init__(self, inner, ledger: Ledger, cell: str, step: str):
        self.inner, self.ledger, self.cell, self.step = inner, ledger, cell, step
        self.cut: LLMLimitReached | None = None

    def complete(self, **kw):
        if not self.ledger.take(self.cell, self.step):
            exc = CapReached(f"the study's cap of {self.ledger.cap} new calls is reached")
            self.cut = exc
            raise exc
        try:
            out, meta = self.inner.complete(**kw)
        except LLMLimitReached as exc:
            self.cut = exc
            self.ledger.note(self.cell, self.step, limit_hits=1)
            raise
        except LLMRefusal:
            self.ledger.note(self.cell, self.step, refusals=1)
            raise
        except Exception:
            self.ledger.note(self.cell, self.step, errors=1)
            raise
        self.ledger.note(self.cell, self.step, cost_usd=float(meta.get("cost_usd") or 0),
                         input_tokens=int(meta.get("input_tokens") or 0),
                         output_tokens=int(meta.get("output_tokens") or 0),
                         safety_stops=1 if meta.get("safety_stops") else 0, effort=kw.get("effort", "?"))
        return out, meta

    def check(self) -> None:
        if self.cut is not None:
            raise self.cut


_inner_backend = None


def _inner():
    global _inner_backend
    with _lock:
        if _inner_backend is None:
            from .llm import ClaudeCode
            _inner_backend = ClaudeCode(get_settings())
        return _inner_backend


def study_llm(run_dir: Path, cell: str, step: str, inner=None):
    """A model wrapper whose new calls go through the study's ledger and cap."""
    from .llm import LLM
    llm = LLM(get_settings())
    llm.backend = CellBackend(inner or _inner(), Ledger(run_dir / LEDGER), cell, step)
    llm.usage.phase = step
    return llm


def cache_only_llm(step: str):
    """A model wrapper that only reads the cache; every miss is counted and fails."""
    from .llm import LLM
    from .secondhand import CacheOnly
    llm = LLM(get_settings())
    llm.backend = CacheOnly()
    llm.usage.phase = step
    return llm


def _usage(llm, started: float, **extra: Any) -> dict[str, Any]:
    summary = llm.usage.summary()
    by_stage = {k: {kk: v[kk] for kk in ("calls", "cached", "list_price_usd", "full_list_price_usd",
                                         "seconds", "full_seconds")}
                for k, v in summary.items() if k != "total"}
    return {**summary["total"], "wall_seconds": round(time.time() - started, 1), "by_stage": by_stage,
            "safety_stops": getattr(llm, "safety_stops", 0), **extra}


# --------------------------------------------------------------------------- #
# One entry
# --------------------------------------------------------------------------- #


class RebuildError(RuntimeError):
    """A main-run draft could not be rebuilt exactly from the cache."""


def _entry(run_dir: Path, mim: str):
    from .directplus import Entry
    return Entry(run_dir, mim)


def _save_draft(e, cell: str, entry) -> None:
    from .render import entry_markdown
    _write(e.dir / f"entry.{cell}.json", entry.model_dump())
    _write(e.dir / f"entry.{cell}.md", entry_markdown(entry) if not entry.meta.get("stopped")
           else f"# {e.seed.title}\n\nNo entry was written: {entry.meta['stopped']}.\n")


def _content_levels(papers) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in papers:
        out[p.content_level] = out.get(p.content_level, 0) + 1
    return out


def rebuild(e, cell: str) -> None:
    """A main-run cell: the strategy run from the cache only, the draft kept before the audit.

    The cached audit and repair round is replayed on a copy (cache only) and must give
    back the stored final draft's text; otherwise, or on any cache miss, nothing is saved
    and `RebuildError` is raised.
    """
    from .compare import same_draft
    from .models import GeneratedEntry
    from .strategies import after_audit, audit_papers, run_strategy
    from .verify import repair_entry, verify_entry

    started = time.time()
    llm = cache_only_llm("generate")
    with tempfile.TemporaryDirectory() as tmp:
        # The agent's workspace is a copy of the papers: built in a scratch folder, not kept.
        work = Path(tmp) if cell == "agent" else e.dir
        try:
            entry = run_strategy(cell, e.seed, e.papers, llm, work)
        except LLMRefusal as exc:
            raise RebuildError(f"[{e.mim}] {cell}: the cached writer reply is a stop ({exc}), "
                               "but the main run has a draft") from exc
        except Exception as exc:
            raise RebuildError(f"[{e.mim}] {cell}: rebuild failed ({type(exc).__name__}: {exc}); "
                               f"cache misses {llm.backend.misses}") from exc
        misses = llm.backend.misses
        gen = _usage(llm, started, cache_misses=misses)
        if misses:
            raise RebuildError(f"[{e.mim}] {cell}: {misses} cache miss(es) in the rebuild")
        entry.meta["papers_by_content_level"] = _content_levels(e.papers)
        replayed = entry.model_copy(deep=True)
        replay = cache_only_llm("replay")
        read = audit_papers(cell, e.papers, work)
        by_pmid = {p.pmid: p for p in read}
        verify_entry(replayed, by_pmid, replay)
        repair_entry(replayed, by_pmid, replay)
        replayed.assign_paragraph_ids()
        after_audit(cell, replayed, read, work)
    stored = GeneratedEntry.model_validate(_read(e.source_dir / f"entry.{cell}.json"))
    texts = lambda x: [p.text for p in x.all_paragraphs()]  # noqa: E731
    exact = {"cache_misses": misses, "replay_cache_misses": replay.backend.misses,
             "after_repair_text_matches_stored": texts(replayed) == texts(stored),
             "after_repair_same_draft_as_stored": same_draft(replayed.model_dump(), stored.model_dump()),
             "before_repair_text_equals_stored": texts(entry) == texts(stored),
             "calls": gen["calls"], "cached": gen["cached"]}
    if exact["replay_cache_misses"] or not exact["after_repair_text_matches_stored"]:
        raise RebuildError(f"[{e.mim}] {cell}: the rebuild is not the main run's draft: {exact}")
    entry.meta["rebuild"] = {"source_run": SOURCE_RUN, **exact}
    entry.meta["audit"] = "not run (unrepaired draft, before the audit)"
    _save_draft(e, cell, entry)
    e.save_usage(cell, "generate", gen)


def generate(e, cell: str, run_dir: Path, inner=None) -> None:
    """A new cell: the strategy run once with the study's model, no audit, no repair."""
    from .models import GeneratedEntry
    from .strategies import run_strategy

    started = time.time()
    llm = study_llm(run_dir, cell, "generate", inner)
    try:
        entry = run_strategy(cell, e.seed, e.papers, llm, e.dir)
    except LLMRefusal as exc:
        llm.backend.check()
        log.warning("[%s] %s: no entry written: %s", e.mim, cell, exc)
        entry = GeneratedEntry(mim=e.seed.mim, entry_type=e.seed.entry_type, title=e.seed.title,
                               meta={"strategy": cell, "stopped": str(exc)})
    llm.backend.check()
    entry.meta["papers_by_content_level"] = _content_levels(e.papers)
    entry.meta["audit"] = "not run (unrepaired draft, no audit)"
    _save_draft(e, cell, entry)
    e.save_usage(cell, "generate", _usage(llm, started))


def score(e, cell: str, run_dir: Path, inner=None) -> None:
    """The main comparison's scores, frozen facts only (no adaptive judge), of one stored draft."""
    from collections import defaultdict

    from .evaluate import eval_genes, eval_inheritance, eval_references, eval_synopsis, eval_variants
    from .facts import FactStore, eval_gold_text_frozen, frozen_facts
    from .models import GeneratedEntry

    started = time.time()
    entry = GeneratedEntry.model_validate(_read(e.dir / f"entry.{cell}.json"))
    stopped = entry.meta.get("stopped")
    # An empty draft needs no judge: every fact is absent without a call. Cache only, so that
    # nothing could be spent on it by mistake.
    llm = cache_only_llm("score") if stopped else study_llm(run_dir, cell, "score", inner)
    gold = e.gold
    levels = {r["pmid"]: r.get("content_level", "not_retrieved") for r in e.records}
    access: dict[str, int] = defaultdict(int)
    for pmid in gold.cited_pmids:
        access[levels.get(pmid, "not_retrieved")] += 1
    records = frozen_facts(gold.scoped_paragraphs, llm, FactStore(), split_missing=False) \
        if gold.scoped_paragraphs else []
    if any(r is None for r in records):
        raise RuntimeError(f"[{e.mim}] a frozen fact list is missing from the store")
    evaluation = {
        "mim": gold.mim, "title": gold.title, "strategy": cell, "gold_reference_access": dict(access),
        "references": eval_references(entry, gold, [r["pmid"] for r in e.records]),
        "genes": eval_genes(entry, gold), "inheritance": eval_inheritance(entry, gold),
        "synopsis": eval_synopsis(entry, gold), "variants": eval_variants(entry, gold, llm),
        "gold_text_frozen": eval_gold_text_frozen(entry, gold, levels, llm, records=records),
        "retrieval": "oracle", "audited": False,
        "scoring": "frozen facts (as rescore); no adaptive gold_text; unrepaired draft, no audit",
    }
    if stopped:
        if llm.backend.misses:
            raise RuntimeError(f"[{e.mim}] {cell}: scoring an empty draft asked for {llm.backend.misses} call(s)")
        evaluation["stopped"] = stopped
    else:
        llm.backend.check()
    _write(e.dir / f"eval.{cell}.json", evaluation)
    e.save_usage(cell, "score", _usage(llm, started))


def run_entry(run_dir: Path, mim: str, cells: tuple[str, ...] = CELLS, inner=None) -> dict[str, str]:
    """Every step of every cell not yet done, in `ORDER`. A failed step is recorded and the next cell runs;
    the cap and the usage limit stop the entry at once."""
    e = _entry(run_dir, mim)
    done: dict[str, str] = {}
    todo = [c for c in ORDER if c in cells]
    if any(not (e.dir / f"eval.{c}.json").exists() for c in todo):
        t0 = time.time()
        _ = e.papers   # read (from the HTTP cache) before any cell, so no cell's wall time includes it
        log.info("[%s] papers read in %.0f s", mim, time.time() - t0)
    for cell in todo:
        failed = e.dir / f"failed.{cell}.json"
        for step in STEPS:
            target = e.dir / (f"entry.{cell}.json" if step == "generate" else f"eval.{cell}.json")
            if target.exists():
                continue
            if step == "score" and not (e.dir / f"entry.{cell}.json").exists():
                break
            t0 = time.time()
            ledger_before = Ledger(run_dir / LEDGER).used()
            try:
                if step == "generate":
                    rebuild(e, cell) if cell in REBUILT else generate(e, cell, run_dir, inner)
                else:
                    score(e, cell, run_dir, inner)
            except LLMLimitReached:
                raise
            except Exception as exc:  # noqa: BLE001 - recorded per cell; the entry's other cells still run
                log.exception("[%s] %s %s failed", mim, cell, step)
                _write(failed, {"cell": cell, "step": step, "error": f"{type(exc).__name__}: {exc}",
                                "traceback": traceback.format_exc()[-4000:],
                                "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
                _progress(run_dir, mim=mim, cell=cell, step=step, error=f"{type(exc).__name__}: {exc}"[:400])
                done[cell] = "failed"
                break
            if failed.exists():
                failed.unlink()
            _progress(run_dir, mim=mim, cell=cell, step=step, seconds=round(time.time() - t0, 1),
                      ledger_calls_all_threads=Ledger(run_dir / LEDGER).used() - ledger_before)
            log.info("[%s] %s %s done in %.0f s", mim, cell, step, time.time() - t0)
        done.setdefault(cell, "done" if (e.dir / f"eval.{cell}.json").exists() else "not done")
    return done


def run(name: str = RUN, mims: list[str] | None = None, cells: tuple[str, ...] = CELLS, jobs: int = 1,
        limit: int | None = None, inner=None) -> dict[str, Any]:
    """Run (or continue) the study on `mims` (default: all 93, in entry-number order)."""
    from .sources.hpo import get_hpo

    check_settings()
    run_dir = run_dir_of(name)
    every = entries_of(run_dir)
    todo = _by_number(mims) if mims else list(every)
    unknown = [m for m in todo if m not in set(every)]
    if unknown:
        raise ValueError(f"not among the study's entries: {unknown}")
    if limit:
        todo = todo[:limit]
    ledger = Ledger(run_dir / LEDGER)
    out: dict[str, Any] = {"entries": todo, "results": {}, "failures": {}, "stopped": None}
    if ledger.used() >= ledger.cap:
        out["stopped"] = f"the cap of {ledger.cap} new calls was already reached"
        out["ledger"] = ledger.read()
        return out
    get_hpo()
    limit_hit: LLMLimitReached | None = None
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {pool.submit(run_entry, run_dir, mim, cells, inner): mim for mim in todo}
        for future in as_completed(futures):
            mim = futures[future]
            try:
                out["results"][mim] = future.result()
            except CapReached as exc:
                out["stopped"] = str(exc)
                _progress(run_dir, mim=mim, stopped=str(exc))
                for f in futures:
                    f.cancel()
            except LLMLimitReached as exc:
                limit_hit = exc
                out["stopped"] = f"usage limit: {exc}"
                _progress(run_dir, mim=mim, stopped=out["stopped"][:300])
                for f in futures:
                    f.cancel()
            except Exception as exc:  # noqa: BLE001 - one entry must not lose the others
                log.exception("[%s] failed", mim)
                out["failures"][mim] = f"{type(exc).__name__}: {exc}"
                _progress(run_dir, mim=mim, error=out["failures"][mim][:300])
    out["ledger"] = ledger.read()
    if limit_hit is not None:
        raise limit_hit
    return out


# --------------------------------------------------------------------------- #
# Reading a run into plain data
# --------------------------------------------------------------------------- #


def draft_record(eval_: dict[str, Any], entry: dict[str, Any], gold_facts: dict[str, Any]) -> dict[str, Any]:
    """One scored draft as the analysis reads it: status, measures, judged facts (id, status, paragraph PMIDs)
    and the papers it dropped. No fact wording."""
    from .compare import _get, _papers_failed, prepare_eval
    from .gaps import availability_by_fact, join_marks, restricted_tally

    meta = entry.get("meta") or {}
    if eval_.get("stopped") or meta.get("stopped"):
        return {"status": "no_draft", "reason": eval_.get("stopped") or meta.get("stopped"), "measures": {},
                "facts": [], "dropped": []}
    dropped = list(_papers_failed(meta) or [])
    ev = prepare_eval(copy.deepcopy(eval_))
    frozen = eval_.get("gold_text_frozen") or {}
    rows, join = join_marks(frozen, availability_by_fact(gold_facts))
    stated = restricted_tally(rows, ("yes",), "all")
    measures = {
        "facts": _get(ev, "gold_text.coverage") if frozen.get("n_judged") else None,
        "stated": stated["coverage"],
        "hpo_exact_f1": _get(ev, "synopsis.exact.f1"),
        "hpo_hierarchical_f1": _get(ev, "synopsis.hierarchical.f1"),
        "hpo_semantic_f1": _get(ev, "synopsis.semantic.f1"),
        "variant_recall": _get(ev, "variants.recall"),
        "variant_precision": _get(ev, "derived.variant_precision"),
    }
    facts = [[f["id"], f["status"], list(p.get("pmids") or [])]
             for p in frozen.get("paragraphs") or [] for f in p.get("facts") or [] if f.get("status") != "unjudged"]
    return {"status": "incomplete" if dropped else "complete", "measures": measures, "facts": facts,
            "dropped": dropped, "n_facts_judged": frozen.get("n_judged"), "n_stated": stated["n_facts"],
            "join": join}


def collect(run_dir: Path, mims: list[str] | None = None) -> dict[str, Any]:
    """Everything the analysis needs, from the run's files: per cell and entry a draft record, or a status."""
    from .compare import access_group

    mims = mims or entries_of(run_dir)
    data: dict[str, Any] = {"entries": list(mims), "cells": {c: {} for c in CELLS}, "access": {}}
    for mim in mims:
        d = run_dir / mim
        gold_facts = _read(d / "gold_facts.json") if (d / "gold_facts.json").exists() else {}
        for cell in CELLS:
            ev, en, failed = d / f"eval.{cell}.json", d / f"entry.{cell}.json", d / f"failed.{cell}.json"
            if ev.exists() and en.exists():
                rec = draft_record(_read(ev), _read(en), gold_facts)
                data["cells"][cell][mim] = rec
                if mim not in data["access"]:
                    data["access"][mim] = access_group(_read(ev))
            elif failed.exists():
                data["cells"][cell][mim] = {"status": "failed", "reason": _read(failed).get("error")}
            else:
                data["cells"][cell][mim] = {"status": "not_run"}
    return data


def post_repair_scores(mims: list[str], cells: tuple[str, ...] = ("direct", "kg", "kg_matched", "cohort",
                                                                  "cohort_matched")) -> dict[str, dict[str, Any]]:
    """The stored (post-repair) facts-conveyed scores of run ablation40, for the bridge reported both ways."""
    from .compare import _get, _read_eval, completion_status
    root = run_dir_of(ABLATION_RUN)
    status = completion_status(root, mims)
    out: dict[str, dict[str, Any]] = {c: {} for c in cells}
    for cell in cells:
        for mim in mims:
            path = root / mim / f"eval.{cell}.json"
            row = (status.get(cell) or {}).get(mim, {})
            if path.exists() and row.get("status") == "complete":
                out[cell][mim] = _get(_read_eval(path), "gold_text.coverage")
    return out


# --------------------------------------------------------------------------- #
# The analysis (pure functions of the collected data)
# --------------------------------------------------------------------------- #


def _drafted(rec: dict[str, Any] | None) -> bool:
    return bool(rec) and rec.get("status") in ("complete", "incomplete")


def _stats(pairs: list[tuple[float, float]]) -> dict[str, Any] | None:
    from .compare import _pair_stats
    if not pairs:
        return None
    st = _pair_stats(pairs, True, random.Random(BOOTSTRAP_SEED))
    st["mean_a"] = round(statistics.mean(a for a, _ in pairs), 4)
    st["mean_b"] = round(statistics.mean(b for _, b in pairs), 4)
    return st


def _coverage(facts: list[list[Any]], exclude: set[str]) -> tuple[float | None, int, int]:
    """(present + ½ partial) / facts over the facts whose paragraph cites no excluded paper; kept, all."""
    kept = [f for f in facts if not (set(f[2]) & exclude)]
    n = len(kept)
    cov = (sum(f[1] == "present" for f in kept) + 0.5 * sum(f[1] == "partial" for f in kept)) / n if n else None
    return cov, n, len(facts)


def all_arms_entries(data: dict[str, Any], arms: tuple[str, ...] = COMPARED) -> list[str]:
    """The earlier rule: entries every compared arm completed (a draft, no paper dropped)."""
    return [m for m in data["entries"] if all((data["cells"][a].get(m) or {}).get("status") == "complete" for a in arms)]


def compare_pair(data: dict[str, Any], a: str, b: str, measure: str = "facts", entries: list[str] | None = None,
                 rule: str = "pairwise") -> dict[str, Any]:
    """`a` minus `b` on one measure, paired over entries.

    rule  pairwise     entries on which both arms wrote a draft (incomplete drafts kept as scored);
          all_arms     entries every arm of `COMPARED` completed;
          as_zero      every entry; a missing draft counts as zero wherever the measure is
                       defined for the entry (the other arm has a value);
          paper_level  pairwise, with the facts about any paper either arm dropped excluded
                       from both arms (facts conveyed only; recomputed from the marks).
    """
    entries = list(entries if entries is not None else data["entries"])
    ca, cb = data["cells"][a], data["cells"][b]
    if rule == "all_arms":
        keep = set(all_arms_entries(data))
        entries = [m for m in entries if m in keep]
    pairs, used, excluded = [], [], {"facts_excluded": 0, "facts_total": 0, "entries_with_exclusions": []}
    zero_filled = {a: 0, b: 0}
    for m in entries:
        ra, rb = ca.get(m), cb.get(m)
        if rule == "as_zero":
            va = ra["measures"].get(measure) if _drafted(ra) else None
            vb = rb["measures"].get(measure) if _drafted(rb) else None
            if _drafted(ra) and _drafted(rb):
                pass
            elif _drafted(ra) and va is not None and (rb or {}).get("status") == "no_draft":
                vb, zero_filled[b] = 0.0, zero_filled[b] + 1
            elif _drafted(rb) and vb is not None and (ra or {}).get("status") == "no_draft":
                va, zero_filled[a] = 0.0, zero_filled[a] + 1
            else:
                continue
        else:
            if not (_drafted(ra) and _drafted(rb)):
                continue
            if rule == "paper_level":
                if measure != "facts":
                    raise ValueError("the paper-level rule applies to facts conveyed")
                drop = set(ra["dropped"]) | set(rb["dropped"])
                va, kept_a, all_a = _coverage(ra["facts"], drop)
                vb, kept_b, _ = _coverage(rb["facts"], drop)
                excluded["facts_total"] += all_a
                excluded["facts_excluded"] += all_a - kept_a
                if all_a - kept_a:
                    excluded["entries_with_exclusions"].append(m)
            else:
                va, vb = ra["measures"].get(measure), rb["measures"].get(measure)
        if va is None or vb is None:
            continue
        pairs.append((va, vb))
        used.append(m)
    out: dict[str, Any] = {"a": a, "b": b, "measure": measure, "rule": rule, "n": len(pairs), "entries": used,
                           "stats": _stats(pairs)}
    if rule == "pairwise":
        out["incomplete_included"] = {x: sorted(m for m in used if data["cells"][x][m]["status"] == "incomplete")
                                      for x in (a, b)}
    if rule == "as_zero":
        out["missing_counted_as_zero"] = zero_filled
    if rule == "paper_level":
        tot = excluded["facts_total"]
        excluded["share_excluded"] = round(excluded["facts_excluded"] / tot, 4) if tot else None
        out["exclusions"] = excluded
    return out


def primary(data: dict[str, Any]) -> dict[str, Any]:
    """Matched minus direct reading, for each strategy; pairwise completion; Holm across the two (sign tests)."""
    from .compare import _holm
    rows = {a: compare_pair(data, a, b) for a, b in PRIMARY}
    pvals = {a: r["stats"]["sign_test_p"] for a, r in rows.items() if r["stats"] and r["stats"]["sign_test_p"] is not None}
    for a, p in _holm(pvals).items():
        rows[a]["stats"]["sign_test_p_holm"] = round(p, 4)
    return rows


def factorial(data: dict[str, Any], strategy: str, measure: str = "facts", rule: str = "drafted") -> dict[str, Any]:
    """The 2 × 2 of one strategy on one measure, paired over entries with a value in all four cells.

    rule  drafted      all four cells wrote a draft (the pairwise rule extended to four arms);
          complete     all four cells complete (no paper dropped);
          paper_level  drafted, facts about any paper one of the four dropped excluded from all four.

    Per entry: effort = ((HR + HW) − (MR + MW)) / 2; synopsis = ((MW + HW) − (MR + HR)) / 2;
    interaction = (HW − HR) − (MW − MR), with M/H the extraction effort and R/W the synopsis
    source. Each is reported as a paired difference (`compare._pair_stats`).
    """
    cells = FACTORIAL[strategy]
    MR, HR, MW, HW = (cells[("medium", "rule")], cells[("high", "rule")], cells[("medium", "writer")],
                      cells[("high", "writer")])
    vals: dict[str, list[float]] = {c: [] for c in (MR, HR, MW, HW)}
    used, excl, total = [], 0, 0
    for m in data["entries"]:
        recs = {c: data["cells"][c].get(m) for c in vals}
        if not all(_drafted(r) for r in recs.values()):
            continue
        if rule == "complete" and any(r["status"] != "complete" for r in recs.values()):
            continue
        if rule == "paper_level":
            if measure != "facts":
                raise ValueError("the paper-level rule applies to facts conveyed")
            drop = set().union(*(set(r["dropped"]) for r in recs.values()))
            got = {c: _coverage(r["facts"], drop) for c, r in recs.items()}
            v = {c: g[0] for c, g in got.items()}
            total += got[MR][2]
            excl += got[MR][2] - got[MR][1]
        else:
            v = {c: r["measures"].get(measure) for c, r in recs.items()}
        if any(x is None for x in v.values()):
            continue
        used.append(m)
        for c in vals:
            vals[c].append(v[c])
    contrasts = {
        "effort": [((hr + hw) / 2, (mr + mw) / 2) for mr, hr, mw, hw in zip(vals[MR], vals[HR], vals[MW], vals[HW])],
        "synopsis": [((mw + hw) / 2, (mr + hr) / 2) for mr, hr, mw, hw in zip(vals[MR], vals[HR], vals[MW], vals[HW])],
        "interaction": [(hw + mr, hr + mw) for mr, hr, mw, hw in zip(vals[MR], vals[HR], vals[MW], vals[HW])],
    }
    mean = lambda xs: round(statistics.mean(xs), 4) if xs else None  # noqa: E731
    out = {"strategy": strategy, "measure": measure, "rule": rule, "n": len(used), "entries": used,
           "cells": {"medium_rule": MR, "high_rule": HR, "medium_writer": MW, "high_writer": HW},
           "means": {"medium_rule": mean(vals[MR]), "high_rule": mean(vals[HR]),
                     "medium_writer": mean(vals[MW]), "high_writer": mean(vals[HW])},
           "effects": {k: _stats(v) for k, v in contrasts.items()}}
    if rule == "paper_level":
        out["exclusions"] = {"facts_excluded": excl, "facts_total": total,
                             "share_excluded": round(excl / total, 4) if total else None}
    return out


def by_access(data: dict[str, Any], a: str, b: str, measure: str = "facts") -> dict[str, Any]:
    """`a` minus `b` within the access groups of log 2.9 (observational), pairwise."""
    from .compare import ACCESS_ORDER
    groups: dict[str, list[str]] = {}
    for m in data["entries"]:
        if m in data["access"]:          # an entry with no scored draft has no group (and no pair)
            groups.setdefault(data["access"][m], []).append(m)
    order = [g for g in ACCESS_ORDER if g in groups] + sorted(g for g in groups if g not in ACCESS_ORDER)
    return {g: compare_pair(data, a, b, measure, groups[g]) for g in order}


def completion_table(data: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for cell in CELLS:
        rows = data["cells"][cell]
        counts = {k: sum(1 for r in rows.values() if r.get("status") == k)
                  for k in ("complete", "incomplete", "no_draft", "failed", "not_run")}
        out[cell] = {"counts": counts,
                     "incomplete": {m: r["dropped"] for m, r in rows.items() if r.get("status") == "incomplete"},
                     "no_draft": {m: r.get("reason") for m, r in rows.items() if r.get("status") == "no_draft"},
                     "failed": {m: r.get("reason") for m, r in rows.items() if r.get("status") == "failed"}}
    return out


def cell_means(data: dict[str, Any]) -> dict[str, Any]:
    """Each cell's mean of every measure over the entries it drafted (descriptive)."""
    out = {}
    for cell in CELLS:
        recs = [r for r in data["cells"][cell].values() if _drafted(r)]
        out[cell] = {"n_drafts": len(recs)}
        for key, _ in MEASURES:
            xs = [r["measures"][key] for r in recs if r["measures"].get(key) is not None]
            out[cell][key] = {"mean": round(statistics.mean(xs), 4) if xs else None, "n": len(xs)}
    return out


def bridge(data: dict[str, Any], ablation_compared: list[str], post_repair: dict[str, dict[str, Any]] | None
           ) -> dict[str, Any]:
    """Matched minus main on the 38 ablation40 entries (unrepaired, and post-repair as stored by ablation40) and on
    the other entries (unrepaired); with matched minus direct and main minus direct beside them for reference."""
    ab = [m for m in data["entries"] if m in set(ablation_compared)]
    other = [m for m in data["entries"] if m not in set(ablation_compared)]

    def stored(a: str, b: str) -> dict[str, Any] | None:
        if not post_repair:
            return None
        pairs = [(post_repair[a][m], post_repair[b][m]) for m in ab
                 if post_repair.get(a, {}).get(m) is not None and post_repair.get(b, {}).get(m) is not None]
        return {"n": len(pairs), "stats": _stats(pairs)}

    out: dict[str, Any] = {"ablation_entries": ab, "other_entries": other, "rows": {}, "reference": {}}
    for a, b in BRIDGE:
        out["rows"][a] = {"versus": b,
                          "ablation_unrepaired": compare_pair(data, a, b, entries=ab),
                          "ablation_post_repair": stored(a, b),
                          "other_unrepaired": compare_pair(data, a, b, entries=other)}
    for a in ("kg_matched", "kg", "cohort_matched", "cohort"):
        out["reference"][a] = {"versus": BASELINE,
                               "ablation_unrepaired": compare_pair(data, a, BASELINE, entries=ab),
                               "ablation_post_repair": stored(a, BASELINE),
                               "other_unrepaired": compare_pair(data, a, BASELINE, entries=other)}
    return out


def analyse(data: dict[str, Any], ablation_compared: list[str],
            post_repair: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Section M's analysis, from collected data."""
    res: dict[str, Any] = {
        "n_entries": len(data["entries"]),
        "bootstrap": {"seed": BOOTSTRAP_SEED, "resamples": 10_000,
                      "interval": "percentile 95%, over entries; a fresh random.Random(7) per comparison"},
        "completion": completion_table(data),
        "means": cell_means(data),
        "primary": primary(data),
        "factorial": {s: {m: factorial(data, s, m) for m in FACTORIAL_MEASURES} for s in FACTORIAL},
        "secondary": {
            "stated": {a: compare_pair(data, a, b, "stated") for a, b in PRIMARY},
            "by_access": {a: by_access(data, a, b) for a, b in PRIMARY},
        },
        "bridge": bridge(data, ablation_compared, post_repair),
        "sensitivity": {
            "primary": {a: {rule: compare_pair(data, a, b, rule=rule) for rule in ("all_arms", "as_zero", "paper_level")}
                        for a, b in PRIMARY},
            "factorial_facts": {s: {rule: factorial(data, s, "facts", rule) for rule in ("complete", "paper_level")}
                                for s in FACTORIAL},
            "all_arms_entries": all_arms_entries(data),
        },
    }
    return res


# --------------------------------------------------------------------------- #
# Cost per cell
# --------------------------------------------------------------------------- #


def cost_table(run_dir: Path, mims: list[str]) -> dict[str, Any]:
    """New calls, list price and wall time per cell (from the entries' usage files), and the ledger's own count."""
    ledger = Ledger(run_dir / LEDGER).read()
    out: dict[str, Any] = {"ledger": {k: v for k, v in ledger.items() if k != "by_cell"}, "cells": {}}
    for cell in CELLS:
        rows = []
        for mim in mims:
            path = run_dir / mim / "usage.json"
            u = (_read(path).get("arms", {}) if path.exists() else {}).get(cell, {})
            if not u:
                continue
            row = {"mim": mim}
            for step in STEPS:
                b = u.get(step) or {}
                row[f"{step}_calls"] = b.get("calls", 0)
                row[f"{step}_new"] = b.get("calls", 0) - b.get("cached", 0)
                row[f"{step}_usd"] = b.get("list_price_usd", 0.0)
                row[f"{step}_usd_method"] = b.get("full_list_price_usd", 0.0)
                row[f"{step}_wall"] = b.get("wall_seconds", 0.0)
                row[f"{step}_stops"] = b.get("safety_stops", 0)
                if "cache_misses" in b:
                    row["rebuild_cache_misses"] = b["cache_misses"]
                row[f"{step}_new_by_stage"] = {k.split("/", 1)[-1]: v["calls"] - v["cached"]
                                               for k, v in (b.get("by_stage") or {}).items() if v["calls"] - v["cached"]}
            rows.append(row)
        total = lambda k: round(sum(r.get(k, 0) for r in rows), 4)  # noqa: E731
        by_cell = (ledger.get("by_cell") or {}).get(cell, {})
        out["cells"][cell] = {
            "entries": len(rows),
            "new_calls": int(total("generate_new") + total("score_new")),
            "new_calls_generate": int(total("generate_new")), "new_calls_score": int(total("score_new")),
            "usd_new": round(total("generate_usd") + total("score_usd"), 2),
            "usd_method_per_entry": round((total("generate_usd_method") + total("score_usd_method")) / len(rows), 3)
            if rows else None,
            "wall_seconds": round(total("generate_wall") + total("score_wall"), 1),
            "safety_stops": int(total("generate_stops") + total("score_stops")),
            "ledger_calls": by_cell.get("calls", 0), "ledger_usd": by_cell.get("cost_usd", 0.0),
            "per_entry": rows,
        }
    return out


# --------------------------------------------------------------------------- #
# Outputs
# --------------------------------------------------------------------------- #


def _pp(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:+.1f}"


def _pc(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.1f}"


def _ci(st: dict[str, Any] | None) -> str:
    if not st or not st.get("ci95"):
        return "–"
    return f"{100 * st['ci95'][0]:+.1f} to {100 * st['ci95'][1]:+.1f}"


def _p(x: float | None) -> str:
    return "–" if x is None else ("<0.001" if x < 0.001 else f"{x:.3f}")


def _diff_cells(row: dict[str, Any] | None) -> str:
    """'difference | CI | better/worse/tied | sign p | n'"""
    st = (row or {}).get("stats")
    if not st:
        return f"– | – | – | – | {(row or {}).get('n', 0)}"
    dag = " †" if st.get("ci_unreliable") else ""
    return (f"{_pp(st['difference'])}{dag} | {_ci(st)} | {st['better']}/{st['worse']}/{st['ties']} | "
            f"{_p(st['sign_test_p'])} | {st['n']}")


def report_markdown(r: dict[str, Any]) -> str:
    a = r["analysis"]
    L = ["# Study M: matched settings on the main comparison's entries", "",
         f"Design: docs/experiments-round3.md, section M. Run `{r['run']}`, {a['n_entries']} entries "
         f"(the entries of run `{SOURCE_RUN}` complete for every strategy). Every draft is scored before the audit's "
         "repair round: direct reading, the agentic curator and the main evidence-graph and case-table drafts are the "
         "main run's, rebuilt from the cache; the other cells are new. OMIM facts conveyed is (present + ½ partial) / "
         "judged facts on the frozen fact lists, mean over entries. Differences are in percentage points, paired over "
         f"entries, with a 95% percentile bootstrap interval (10,000 resamples, seed {BOOTSTRAP_SEED}), entries "
         "better / worse / tied and the exact two-sided sign test. † fewer than 20 entries: the interval is unreliable "
         "(none below 5).", ""]
    if r.get("incomplete_run"):
        L += [f"**Not every cell has been run on every entry** ({r['incomplete_run']}); what follows covers what "
              "finished, and no claim is made from the rest.", ""]

    L += ["## Primary: matched minus direct reading", "",
          "Pairwise completion: the entries on which both arms wrote a draft (an incomplete draft, with a paper "
          "dropped by a stopped extraction call, is kept as scored). Holm adjustment across the two comparisons.", "",
          "| Comparison | Matched | Direct reading | Difference | 95% CI | Better/worse/tied | Sign p | Entries | "
          "Holm p | Incomplete drafts included |", "|---|---|---|---|---|---|---|---|---|---|"]
    for cell, row in a["primary"].items():
        st = row["stats"] or {}
        inc = row.get("incomplete_included") or {}
        L.append(f"| {LABELS[cell]} − direct reading | {_pc(st.get('mean_a'))} | {_pc(st.get('mean_b'))} | "
                 f"{_diff_cells(row)} | {_p(st.get('sign_test_p_holm'))} | "
                 f"{len(inc.get(cell, []))} / {len(inc.get(BASELINE, []))} |")

    L += ["", "## The 2 × 2 per strategy", "",
          "Extraction effort (medium = the main run's, high = the writer's) by synopsis source (rule, or the writer; "
          "for the case table the writer also chooses the inheritance). Entries on which all four cells wrote a "
          "draft. Effort = high minus medium averaged over the two synopsis settings; synopsis = writer minus rule "
          "averaged over the two efforts; interaction = (high − medium with the writer) − (high − medium by rule).", ""]
    labels = dict(MEASURES)
    for s in FACTORIAL:
        for m in FACTORIAL_MEASURES:
            f = a["factorial"][s][m]
            mn = f["means"]
            L += [f"### {STRATEGY_LABELS[s]}: {labels[m]} ({f['n']} entries)", "",
                  "| | Synopsis by rule | Synopsis by the writer | Mean |", "|---|---|---|---|"]
            row_mean = lambda x, y: None if x is None or y is None else (x + y) / 2  # noqa: E731
            L.append(f"| Medium-effort extraction | {_pc(mn['medium_rule'])} | {_pc(mn['medium_writer'])} | "
                     f"{_pc(row_mean(mn['medium_rule'], mn['medium_writer']))} |")
            L.append(f"| High-effort extraction | {_pc(mn['high_rule'])} | {_pc(mn['high_writer'])} | "
                     f"{_pc(row_mean(mn['high_rule'], mn['high_writer']))} |")
            L.append(f"| Mean | {_pc(row_mean(mn['medium_rule'], mn['high_rule']))} | "
                     f"{_pc(row_mean(mn['medium_writer'], mn['high_writer']))} | |")
            L += ["", "| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |", "|---|---|---|---|---|---|"]
            for k in ("effort", "synopsis", "interaction"):
                L.append(f"| {k.capitalize()} | {_diff_cells({'stats': f['effects'][k], 'n': f['n']})} |")
            L.append("")

    sec = a["secondary"]
    L += ["## Secondary", "", "### The primary comparisons on the facts the supplied text states", "",
          "| Comparison | Matched | Direct reading | Difference | 95% CI | Better/worse/tied | Sign p | Entries |",
          "|---|---|---|---|---|---|---|---|"]
    for cell, row in sec["stated"].items():
        st = row["stats"] or {}
        L.append(f"| {LABELS[cell]} − direct reading | {_pc(st.get('mean_a'))} | {_pc(st.get('mean_b'))} | "
                 f"{_diff_cells(row)} |")
    L += ["", "### Within the access groups of log 2.9 (observational)", "",
          "Entries grouped by the share of their OMIM references readable as full text. OMIM facts conveyed.", "",
          "| Comparison | Access group | Difference | 95% CI | Better/worse/tied | Sign p | Entries |",
          "|---|---|---|---|---|---|---|"]
    for cell, groups in sec["by_access"].items():
        for g, row in groups.items():
            L.append(f"| {LABELS[cell]} − direct reading | {g} | {_diff_cells(row)} |")

    br = a["bridge"]
    L += ["", "## Bridge to the paper: matched minus main", "",
          f"On the {len(br['ablation_entries'])} entries the ablation (run `{ABLATION_RUN}`) compared, and on the "
          f"other {len(br['other_entries'])}. Unrepaired drafts from this study; post-repair from the drafts and scores "
          "stored by the ablation. OMIM facts conveyed.", "",
          "| Comparison | Entries | Drafts | Difference | 95% CI | Better/worse/tied | Sign p | n |",
          "|---|---|---|---|---|---|---|---|"]

    def bridge_rows(block: dict[str, Any], name: str) -> None:
        L.append(f"| {name} | ablation ({len(br['ablation_entries'])}) | unrepaired | "
                 f"{_diff_cells(block['ablation_unrepaired'])} |")
        if block.get("ablation_post_repair"):
            L.append(f"| {name} | ablation ({len(br['ablation_entries'])}) | post-repair (stored) | "
                     f"{_diff_cells(block['ablation_post_repair'])} |")
        L.append(f"| {name} | other ({len(br['other_entries'])}) | unrepaired | {_diff_cells(block['other_unrepaired'])} |")

    for cell, block in br["rows"].items():
        bridge_rows(block, f"{LABELS[cell]} − {LABELS[block['versus']].lower()}")
    L += ["", "For reference, each against direct reading on the same entry sets:", "",
          "| Comparison | Entries | Drafts | Difference | 95% CI | Better/worse/tied | Sign p | n |",
          "|---|---|---|---|---|---|---|---|"]
    for cell, block in br["reference"].items():
        bridge_rows(block, f"{LABELS[cell]} − direct reading")

    sens = a["sensitivity"]
    rule_text = {"all_arms": f"Earlier all-arms rule (entries complete in every compared cell: "
                             f"{len(sens['all_arms_entries'])})",
                 "as_zero": "Every entry, a missing draft counted as zero",
                 "paper_level": "Pairwise, facts about papers either arm dropped excluded from both"}
    L += ["", "## Sensitivity", "", "### Primary comparisons", "",
          "| Comparison | Rule | Difference | 95% CI | Better/worse/tied | Sign p | Entries | Note |",
          "|---|---|---|---|---|---|---|---|"]
    for cell, rules in sens["primary"].items():
        for rule, row in rules.items():
            note = ""
            if rule == "as_zero":
                z = row.get("missing_counted_as_zero") or {}
                note = f"zero-filled: {z.get(cell, 0)} matched, {z.get(BASELINE, 0)} direct"
            elif rule == "paper_level":
                ex = row.get("exclusions") or {}
                note = (f"{ex.get('facts_excluded', 0)} of {ex.get('facts_total', 0)} facts excluded "
                        f"({_pc(ex.get('share_excluded'))}%), {len(ex.get('entries_with_exclusions', []))} entries")
            L.append(f"| {LABELS[cell]} − direct reading | {rule_text[rule]} | {_diff_cells(row)} | {note} |")
    L += ["", "### The 2 × 2 on OMIM facts conveyed", "",
          "| Strategy | Rule | Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries | Note |",
          "|---|---|---|---|---|---|---|---|---|"]
    ftext = {"complete": "all four cells complete (no paper dropped)",
             "paper_level": "facts about papers any of the four dropped excluded from all four"}
    for s, rules in sens["factorial_facts"].items():
        for rule, f in rules.items():
            note = ""
            if rule == "paper_level":
                ex = f.get("exclusions") or {}
                note = f"{ex.get('facts_excluded', 0)} of {ex.get('facts_total', 0)} facts excluded"
            for k in ("effort", "synopsis", "interaction"):
                L.append(f"| {STRATEGY_LABELS[s]} | {ftext[rule]} | {k} | "
                         f"{_diff_cells({'stats': f['effects'][k], 'n': f['n']})} | {note} |")

    L += ["", "## Means per cell (descriptive, over each cell's own drafts)", "",
          "| Cell | Drafts | " + " | ".join(lab for _, lab in MEASURES) + " |",
          "|---|---|" + "---|" * len(MEASURES)]
    for cell, row in a["means"].items():
        L.append(f"| {LABELS[cell]} | {row['n_drafts']} | "
                 + " | ".join(f"{_pc(row[k]['mean'])} (n={row[k]['n']})" for k, _ in MEASURES) + " |")

    L += ["", "## Completion and stops per cell", "",
          "| Cell | Complete | Incomplete (paper dropped) | No draft (writer stopped) | Failed | Not run | "
          "Safety stops | Incomplete entries | No-draft entries |", "|---|---|---|---|---|---|---|---|---|"]
    cost = r["cost"]["cells"]
    for cell, row in a["completion"].items():
        c = row["counts"]
        inc = "; ".join(f"{m} ({', '.join(p)})" for m, p in row["incomplete"].items()) or "–"
        nod = ", ".join(row["no_draft"]) or "–"
        L.append(f"| {LABELS[cell]} | {c['complete']} | {c['incomplete']} | {c['no_draft']} | {c['failed']} | "
                 f"{c['not_run']} | {cost[cell]['safety_stops']} | {inc} | {nod} |")
    failed = {cell: row["failed"] for cell, row in a["completion"].items() if row["failed"]}
    if failed:
        L += ["", "Failed steps: " + "; ".join(f"{LABELS[c]}: " + ", ".join(f"{m} ({str(v)[:120]})" for m, v in f.items())
                                               for c, f in failed.items()) + "."]

    L += ["", "## New calls and list price per cell", "",
          "New calls are calls not served by the cache. A cell rebuilt from the cache makes none in generation; the "
          "high-effort extraction is charged to the matched cell, which runs first, and the effort-only cell reads it "
          "from the cache.", "",
          "| Cell | Entries | New calls: generation | New calls: scoring | List price (new) | List price per entry "
          "if run from scratch | Wall time (min) |", "|---|---|---|---|---|---|---|"]
    for cell, row in cost.items():
        L.append(f"| {LABELS[cell]} | {row['entries']} | {row['new_calls_generate']} | {row['new_calls_score']} | "
                 f"${row['usd_new']:.2f} | {'–' if row['usd_method_per_entry'] is None else '$%.2f' % row['usd_method_per_entry']} | "
                 f"{row['wall_seconds'] / 60:.1f} |")
    lg = r["cost"]["ledger"]
    L += ["", f"Ledger (the whole study, pilot included): {lg.get('calls', 0)} new calls of the {lg.get('cap', CALL_CAP)} "
              f"cap, ${lg.get('cost_usd', 0):.2f} list price, {lg.get('safety_stops', 0)} safety stops, "
              f"{lg.get('refusals', 0)} refusals, {lg.get('errors', 0)} errors."]
    return "\n".join(L) + "\n"


def report(name: str = RUN, out_dir: Path | None = None) -> dict[str, Any]:
    run_dir = run_dir_of(name)
    out_dir = Path(out_dir or Path("results") / RUN)
    record = _read(run_dir / "entries.json")
    mims = record["entries"]
    data = collect(run_dir, mims)
    try:
        post = post_repair_scores(record["ablation40_compared"])
    except Exception as exc:  # noqa: BLE001 - the bridge's post-repair column is optional
        log.warning("post-repair scores of %s not read: %s", ABLATION_RUN, exc)
        post = None
    analysis = analyse(data, record["ablation40_compared"], post)
    not_done = {c: sum(1 for r in data["cells"][c].values() if r.get("status") in ("not_run", "failed"))
                for c in CELLS}
    result = {
        "run": name, "design": "docs/experiments-round3.md, section M",
        "entries": mims, "ablation40_compared": record["ablation40_compared"],
        "incomplete_run": ", ".join(f"{LABELS[c]}: {n} not done" for c, n in not_done.items() if n) or None,
        "analysis": analysis,
        "cost": cost_table(run_dir, mims),
        # Per entry and cell: status, measures and dropped papers. No fact wording, no fact list.
        "per_entry": {c: {m: {k: v for k, v in r.items() if k in ("status", "reason", "measures", "dropped",
                                                                   "n_facts_judged", "n_stated")}
                          for m, r in data["cells"][c].items()} for c in CELLS},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    from .redact import write_redacted, write_result_json   # passages identical to curator text are removed

    write_result_json(out_dir / f"{RUN}.json", result)
    write_redacted(out_dir / f"{RUN}.md", report_markdown(result))
    return result


def summarise(name: str = RUN) -> dict[str, Any]:
    """Where the run stands: completion, stops and new calls per cell, the ledger (runs/<run>/summary.*)."""
    run_dir = run_dir_of(name)
    mims = entries_of(run_dir)
    data = collect(run_dir, mims)
    comp = completion_table(data)
    cost = cost_table(run_dir, mims)
    result = {"run": name, "n_entries": len(mims), "completion": comp,
              "cost": {c: {k: v for k, v in row.items() if k != "per_entry"} for c, row in cost["cells"].items()},
              "per_entry": {c: {m: {"status": r.get("status"), **({"facts": r["measures"].get("facts")}
                                                                   if r.get("measures") else {})}
                                for m, r in data["cells"][c].items() if r.get("status") != "not_run"}
                            for c in CELLS},
              "ledger": cost["ledger"]}
    L = [f"# Study M run `{name}`: where it stands", "",
         "| Cell | Complete | Incomplete | No draft | Failed | Not run | New calls (gen / score) | List price new | Wall min |",
         "|---|---|---|---|---|---|---|---|---|"]
    for cell in CELLS:
        c, k = comp[cell]["counts"], cost["cells"][cell]
        L.append(f"| {LABELS[cell]} | {c['complete']} | {c['incomplete']} | {c['no_draft']} | {c['failed']} | "
                 f"{c['not_run']} | {k['new_calls_generate']} / {k['new_calls_score']} | ${k['usd_new']:.2f} | "
                 f"{k['wall_seconds'] / 60:.1f} |")
    lg = cost["ledger"]
    L += ["", f"Ledger: {lg.get('calls', 0)} new calls of the {lg.get('cap', CALL_CAP)} cap, ${lg.get('cost_usd', 0):.2f}, "
              f"{lg.get('safety_stops', 0)} safety stops, {lg.get('errors', 0)} errors, {lg.get('limit_hits', 0)} usage-limit hits."]
    _write(run_dir / "summary.json", result)
    (run_dir / "summary.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    return result


# --------------------------------------------------------------------------- #
# Projection
# --------------------------------------------------------------------------- #


FAMILY = {"direct": "direct", "agent": "agent", **{c: f for f, cells in FACTORIAL.items() for c in cells.values()}}
EXTRACTION_STAGE = {"kg": "extract", "cohort": "cases"}
WRITER_STAGE = {"direct": "synthesize", "agent": "agent", "kg": "synthesize", "cohort": "synthesize"}


def _stage_new(run_dir: Path, mim: str, cell: str) -> dict[str, dict[str, float]]:
    """step/stage -> {new calls, new list price} of one finished cell (from the entry's usage file)."""
    u = (_read(run_dir / mim / "usage.json").get("arms") or {}).get(cell, {})
    out: dict[str, dict[str, float]] = {}
    for step in STEPS:
        for key, v in ((u.get(step) or {}).get("by_stage") or {}).items():
            stage = f"{step}/{key.split('/', 1)[-1]}"
            row = out.setdefault(stage, {"calls": 0, "usd": 0.0})
            row["calls"] += v["calls"] - v["cached"]
            row["usd"] += v["list_price_usd"]
    return out


def _main_run_facts(mim: str, abl: set[str]) -> dict[str, Any]:
    """What the main run (and ablation40) say about one entry: papers, OMIM paragraphs scored, from-scratch
    prices of the main strategies' extraction and writer, and which stored drafts the repair round changed."""
    src = run_dir_of(SOURCE_RUN) / mim
    by_strategy = _read(src / "usage.json").get("by_strategy") or {}
    price = lambda strategy, stage: (by_strategy.get(strategy) or {}).get(f"generate/{stage}", {}).get(  # noqa: E731
        "full_list_price_usd", 0.0)

    def changed(path: Path) -> bool:
        rep = (_read(path).get("meta") or {}).get("repair") or {}
        return bool(rep.get("revised") or rep.get("deleted"))

    out = {"papers": len(_read(src / "papers.json")),
           "paragraphs": len((_read(src / "gold_facts.json").get("paragraphs") or [])),
           "extraction_usd": {f: price(f, st) for f, st in EXTRACTION_STAGE.items()},
           "writer_usd": {b: price(b, st) for b, st in WRITER_STAGE.items()},
           "repaired": {b: changed(src / f"entry.{b}.json") for b in REBUILT}}
    if mim in abl:
        for cell in ("kg_matched", "cohort_matched"):
            out["repaired"][cell] = changed(run_dir_of(ABLATION_RUN) / mim / f"entry.{cell}.json")
    return out


def project(name: str = RUN) -> dict[str, Any]:
    """New calls and list price for the entries not yet run, from the finished ones, two ways.

    naive   each remaining entry costs what a finished entry outside ablation40 cost on
            average, except that on an ablation40 entry the matched cells' generation is
            read from the cache (counted as zero; the ablation's tallies say what it cost
            when it was made), and their scoring is new only where the ablation's repair
            round changed the draft.
    scaled  per cell and stage, the finished entries' new calls and prices scaled by what
            the main run says about each remaining entry: high-effort extraction by its
            number of papers (calls) and the main run's medium extraction price (price);
            new writers by the main run's writer price; scoring by the number of OMIM
            paragraphs scored (plus one for the variants); a rebuilt cell's scoring (and a
            matched cell's on an ablation40 entry) only where the repair round changed that
            stored draft, at the rate of the new cells of its strategy.
    """
    run_dir = run_dir_of(name)
    record = _read(run_dir / "entries.json")
    mims, abl = record["entries"], set(record["ablation40_entries"])
    cost = cost_table(run_dir, mims)
    data = collect(run_dir, mims)
    finished = [m for m in mims if all(data["cells"][c][m].get("status") not in ("not_run", "failed") for c in CELLS)]
    base = [m for m in finished if m not in abl]
    if not base:
        raise RuntimeError("no finished entry outside ablation40 to project from")
    left = [m for m in mims if m not in finished]
    facts = {m: _main_run_facts(m, abl) for m in mims}

    # Naive.
    per_cell: dict[str, dict[str, float]] = {}
    for cell in CELLS:
        rows = [r for r in cost["cells"][cell]["per_entry"] if r["mim"] in base]
        per_cell[cell] = {k: statistics.mean(r.get(k, 0) for r in rows)
                          for k in ("generate_new", "score_new", "generate_usd", "score_usd")}
    naive = {"calls": 0.0, "usd": 0.0}
    for m in left:
        for cell, v in per_cell.items():
            matched_cached = m in abl and cell in ("kg_matched", "cohort_matched")
            if not matched_cached:
                naive["calls"] += v["generate_new"] + v["score_new"]
                naive["usd"] += v["generate_usd"] + v["score_usd"]
            elif facts[m]["repaired"].get(cell):
                naive["calls"] += v["score_new"]
                naive["usd"] += v["score_usd"]

    # Scaled.
    stages = {c: {} for c in CELLS}
    for cell in CELLS:
        for m in base:
            for stage, v in _stage_new(run_dir, m, cell).items():
                row = stages[cell].setdefault(stage, {"calls": 0.0, "usd": 0.0})
                row["calls"] += v["calls"]
                row["usd"] += v["usd"]
    n_base = len(base)
    sum_papers = sum(facts[m]["papers"] for m in base)
    sum_units = sum(facts[m]["paragraphs"] + 1 for m in base)
    # Judge calls per scored unit and price per judge call, from the new cells of each strategy.
    rate: dict[str, tuple[float, float]] = {}
    for fam in FACTORIAL:
        calls = sum(stages[c].get("score/judge", {}).get("calls", 0) for c in NEW if FAMILY[c] == fam)
        usd = sum(stages[c].get("score/judge", {}).get("usd", 0.0) for c in NEW if FAMILY[c] == fam)
        n_cells = sum(1 for c in NEW if FAMILY[c] == fam)
        rate[fam] = (calls / (sum_units * n_cells) if sum_units else 0.0, usd / calls if calls else 0.0)
    rate["direct"] = rate["agent"] = (statistics.mean(r[0] for r in rate.values()),
                                      statistics.mean(r[1] for r in rate.values()))
    scaled = {"calls": 0.0, "usd": 0.0, "by_cell": {c: {"calls": 0.0, "usd": 0.0} for c in CELLS}}

    def add(cell: str, calls: float, usd: float) -> None:
        scaled["calls"] += calls
        scaled["usd"] += usd
        scaled["by_cell"][cell]["calls"] += calls
        scaled["by_cell"][cell]["usd"] += usd

    for m in left:
        f = facts[m]
        units = f["paragraphs"] + 1
        for cell in CELLS:
            fam = FAMILY[cell]
            if cell in REBUILT or (m in abl and cell in ("kg_matched", "cohort_matched")):
                if f["repaired"].get(cell):
                    calls = units * rate[fam][0]
                    add(cell, calls, calls * rate[fam][1])
                continue
            for stage, v in stages[cell].items():
                if stage.startswith("generate/") and stage.split("/")[1] in ("extract_matched", "cases_matched"):
                    ext_base = sum(facts[b]["extraction_usd"][fam] for b in base)
                    add(cell, f["papers"] * v["calls"] / sum_papers if sum_papers else 0.0,
                        f["extraction_usd"][fam] * v["usd"] / ext_base if ext_base else v["usd"] / n_base)
                elif stage == "generate/synthesize":
                    w_base = sum(facts[b]["writer_usd"][fam] for b in base)
                    add(cell, v["calls"] / n_base,
                        f["writer_usd"][fam] * v["usd"] / w_base if w_base else v["usd"] / n_base)
                elif stage == "score/judge":
                    add(cell, units * v["calls"] / sum_units, units * v["usd"] / sum_units)
                else:
                    add(cell, v["calls"] / n_base, v["usd"] / n_base)

    ablation_tallies = {}
    for cell in ("kg_matched", "cohort_matched"):
        calls, usd = [], []
        for m in record["ablation40_entries"]:
            path = run_dir_of(ABLATION_RUN) / m / "usage.json"
            u = ((_read(path).get("by_strategy") or {}).get(cell) or {}) if path.exists() else {}
            gen = {k: v for k, v in u.items() if k.startswith("generate/")}
            if gen:
                calls.append(sum(v["calls"] for v in gen.values()))
                usd.append(sum(v.get("full_list_price_usd", 0.0) for v in gen.values()))
        ablation_tallies[cell] = {"entries": len(calls),
                                  "generation_calls_per_entry": round(statistics.mean(calls), 2) if calls else None,
                                  "generation_usd_per_entry": round(statistics.mean(usd), 3) if usd else None}
    ledger = cost["ledger"]
    so_far = {"calls": ledger.get("calls", 0), "usd": ledger.get("cost_usd", 0.0)}
    rnd = lambda d: {"calls": round(d["calls"]), "usd": round(d["usd"], 2)}  # noqa: E731
    return {
        "projected_from": base, "finished": finished,
        "entries_left": {"total": len(left), "outside_ablation40": sum(1 for m in left if m not in abl),
                         "in_ablation40": sum(1 for m in left if m in abl)},
        "ledger_so_far": so_far, "cap": CALL_CAP,
        "naive": {**rnd(naive), "total_with_so_far": rnd({k: naive[k] + so_far[k] for k in naive}),
                  "per_cell_per_finished_entry": per_cell},
        "scaled": {**rnd(scaled), "total_with_so_far": rnd({k: scaled[k] + so_far[k] for k in ("calls", "usd")}),
                   "by_cell": {c: rnd(v) for c, v in scaled["by_cell"].items()},
                   "judge_calls_per_scored_unit_and_usd_per_call": rate},
        "finished_entries_vs_remaining": {
            "papers_per_entry": [statistics.mean(facts[m]["papers"] for m in base),
                                 statistics.mean(facts[m]["papers"] for m in left) if left else None],
            "omim_paragraphs_per_entry": [statistics.mean(facts[m]["paragraphs"] for m in base),
                                          statistics.mean(facts[m]["paragraphs"] for m in left) if left else None],
            "main_run_kg_extraction_usd_per_entry": [statistics.mean(facts[m]["extraction_usd"]["kg"] for m in base),
                                                     statistics.mean(facts[m]["extraction_usd"]["kg"] for m in left)
                                                     if left else None]},
        "drafts_changed_by_repair_in_remaining": {
            c: sum(1 for m in left if facts[m]["repaired"].get(c)) for c in (*REBUILT, "kg_matched", "cohort_matched")},
        "ablation40_matched_generation_when_made": ablation_tallies,
    }


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m aiomim.matched93")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--run", default=RUN)
    r = sub.add_parser("run")
    r.add_argument("--run", default=RUN)
    r.add_argument("--entries", help="comma-separated entry numbers (default: all 93, in entry-number order)")
    r.add_argument("--cells", default=",".join(CELLS))
    r.add_argument("--jobs", type=int, default=1)
    r.add_argument("--limit", type=int)
    m = sub.add_parser("summarise")
    m.add_argument("--run", default=RUN)
    fr = sub.add_parser("report")
    fr.add_argument("--run", default=RUN)
    fr.add_argument("--out", default=str(Path("results") / RUN))
    pj = sub.add_parser("project")
    pj.add_argument("--run", default=RUN)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")

    if args.cmd == "setup":
        rec = setup(args.run)
        print(json.dumps({k: (v if not isinstance(v, list) or len(v) < 12 else f"{len(v)} entries")
                          for k, v in rec.items() if k != "ablation40_same_seed_and_papers"}, indent=1))
        print("ablation40 entries with the main run's seed and papers:",
              sum(rec["ablation40_same_seed_and_papers"].values()), "of", len(rec["ablation40_same_seed_and_papers"]))
    elif args.cmd == "run":
        cells = tuple(c.strip() for c in args.cells.split(",") if c.strip())
        unknown = set(cells) - set(CELLS)
        if unknown:
            raise SystemExit(f"unknown cells: {sorted(unknown)}")
        mims = [x.strip() for x in args.entries.split(",") if x.strip()] if args.entries else None
        out = run(args.run, mims, cells, args.jobs, args.limit)
        print(json.dumps({k: v for k, v in out.items() if k != "ledger"}, indent=1))
        lg = out["ledger"]
        print(f"ledger: {lg.get('calls', 0)} new calls of {lg.get('cap', CALL_CAP)}, ${lg.get('cost_usd', 0):.2f}")
    elif args.cmd == "summarise":
        summarise(args.run)
        print((run_dir_of(args.run) / "summary.md").read_text())
    elif args.cmd == "report":
        report(args.run, Path(args.out))
        print((Path(args.out) / f"{RUN}.md").read_text())
    elif args.cmd == "project":
        print(json.dumps(project(args.run), indent=1))


if __name__ == "__main__":
    main()
