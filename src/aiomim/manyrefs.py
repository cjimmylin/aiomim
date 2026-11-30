"""Study L of docs/experiments-round3.md: many references, with stop handling fixed in advance.

Entries (drawn by `aiomim.manyrefs_draw`, the evaluation sets carry the selection log):

    A    evalsets/manyrefs_a40.tsv   40 entries with 30-75 references, not selected for full text
    B    evalsets/manyrefs_b12.tsv   12 entries with much text
    A1   the four round-2 A1 entries (runs/largeft): 155600 168600 152700 114500, rerun under R2
         and the scoring rule as a separate row (cache first; new calls only for a merge and scoring)

Arms (main settings; generation and scoring only, unrepaired, no audit):

    direct        direct reading, with rule R2 for stopped batches (strategies.direct)
    agent         agentic curator
    kg            evidence graph
    cohort        case table first
    direct_b150   tier B only: direct reading with 150,000-character batches (strategies.direct_b150)

Per entry, in this order (each step is skipped when its file exists, so a run resumes):

    setup     the reference (build_gold, seed_from_gold with the gene withheld, retrieve_oracle with
              full text: what `pipeline.run_entry` does), then the frozen fact lists
              (`facts.frozen_facts`) and the "stated in the supplied text" judgements
              (`facts.availability`, the paper text cut as `gaps.per_paper_chars` cuts it), written to
              gold_facts.json; `frozen.json` records their keys and hashes. No arm is generated for an
              entry without `frozen.json`, and `frozen.json` is never rewritten. (A1: the round-2
              files are copied; the lists already exist; no availability is judged.)
    generate  each arm once with the study's model (`strategies.run_strategy`), no audit, no repair;
              a stopped writer leaves no draft (`entry.<arm>.json` records the stop); a stopped
              per-paper call drops its paper (R1); a stopped direct-reading batch drops its papers
              (R2). A1: agent, kg and cohort keep their round-2 drafts (copied); direct reading is
              rerun with a model that reads the cache and may call only for the merge.
    score     the main comparison's scoring with no adaptive judge, as Study M scores: the frozen
              lists (a missing list is an error), references, genes, inheritance, synopsis HPO F1,
              allelic variants, and facts conveyed (`facts.eval_gold_text_frozen`).

Stops are recorded and never retried, reworded or obtained another way. The scorer's own retry
of a judge reply that missed fact numbers (`facts.map_covering`) is left as it is, except after a
stopped judge reply: that retry is not made (`StudyLLM`), and its facts stay unjudged.

Every new model call is counted in `runs/manyrefs/ledger.json` against `CALL_CAP` (13,000) for the
whole study (setup, pilot, A1 rerun included). A call over the cap is refused (`CapReached`) and the
step it belonged to is not saved; the usage limit (`LLMLimitReached`) stops the run the same way.

    python -m aiomim.manyrefs setup   [--tiers A,B,A1] [--entries 603075,...]
    python -m aiomim.manyrefs run     [--tiers A,B,A1] [--entries ...] [--arms ...] [--jobs 2] [--limit N]
    python -m aiomim.manyrefs summarise          # runs/manyrefs/summary.md and results/manyrefs/manyrefs.json
    python -m aiomim.manyrefs report             # results/manyrefs/manyrefs.{md,json}

Layout (runs/ is not tracked; OMIM-derived files stay there; results/ holds numbers only):

    runs/manyrefs/entries.json, settings.json, ledger.json, progress.log, summary.{json,md}
    runs/manyrefs/<mim>/{seed,gold,papers,retrieval,gold_facts,frozen,source}.json
    runs/manyrefs/<mim>/entry.<arm>.json|.md, eval.<arm>.json, failed.<arm>.json, usage.json
    runs/manyrefs/<mim>/extractions.json, kg.json, cohort*.json, agent_workspace/   working files
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import shutil
import statistics
import subprocess
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Iterable

from .config import DEFAULT_EFFORT, DEFAULT_MODEL, STAGES, get_settings
from .llm import LLM, LLMError, LLMLimitReached, LLMRefusal

log = logging.getLogger("aiomim.manyrefs")

RUN = "manyrefs"
CALL_CAP = 13_000
LEDGER = "ledger.json"
TIER_FILES = {"A": "evalsets/manyrefs_a40.tsv", "B": "evalsets/manyrefs_b12.tsv"}
A1_RUN = "largeft"
A1_ENTRIES = ("155600", "168600", "152700", "114500")
TIERS = ("A", "B", "A1")
ARMS = ("direct", "agent", "kg", "cohort", "direct_b150")
TIER_ARMS = {"A": ("direct", "agent", "kg", "cohort"), "B": ("direct", "agent", "kg", "cohort", "direct_b150"),
             "A1": ("direct", "agent", "kg", "cohort")}
DESIGNS = ("agent", "kg", "cohort")
BASELINE = "direct"
VARIANT = "direct_b150"
STEPS = ("generate", "score")
LABELS = {"direct": "Direct reading", "agent": "Agentic curator", "kg": "Evidence graph",
          "cohort": "Case table first", "direct_b150": "Direct reading, 150,000-character batches"}
# Study M's small-entry baseline: its cells at the main settings, unrepaired.
SMALL_RESULTS = "results/matched93/matched93.json"
SMALL_RUN = "matched93"
SMALL_CELLS = ("direct", "agent", "kg", "cohort")

_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path: Path, data: Any) -> None:
    from .pipeline import _write as write
    write(path, data)


def _sha(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def run_dir_of(name: str = RUN) -> Path:
    return get_settings().runs / name


def _progress(run_dir: Path, **row: Any) -> None:
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}
    with _lock:
        run_dir.mkdir(parents=True, exist_ok=True)
        with (run_dir / "progress.log").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def tsv_mims(path: Path) -> list[str]:
    """Entries of an evaluation set: the first column of its data rows, in file order."""
    out: list[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        token = line.split("\t")[0].strip()
        if token.isdigit() and token not in out:
            out.append(token)
    return out


def check_settings(settings=None) -> dict[str, Any]:
    """Every stage at the main run's model and effort, no replicate salt, the batch sizes as designed."""
    from .strategies import direct, direct_b150
    from .synthesize import DIRECT_TOTAL_CHARS

    settings = settings or get_settings()
    got = {s: {"model": settings.model_for(s), "effort": settings.effort_for(s)} for s in STAGES}
    wrong = {s: v for s, v in got.items() if v != {"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT[s]}}
    batching = {"direct_batch_chars": direct.BATCH_CHARS, "direct_threshold_chars": DIRECT_TOTAL_CHARS,
                "b150_batch_chars": direct_b150.BATCH_CHARS, "b150_threshold_chars": direct_b150.THRESHOLD_CHARS}
    designed = {"direct_batch_chars": 600_000, "direct_threshold_chars": 600_000, "b150_batch_chars": 150_000,
                "b150_threshold_chars": 150_000}
    if wrong or settings.replicate or batching != designed:
        raise RuntimeError(f"settings differ from the design: stages {wrong}, replicate {settings.replicate!r}, "
                           f"batching {batching} (designed {designed})")
    return {"stages": got, "batching": batching}


def _cli_version() -> str:
    try:
        return subprocess.run([get_settings().claude_bin, "--version"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except Exception as exc:  # noqa: BLE001 - recorded, not needed to run
        return f"unknown ({type(exc).__name__})"


# --------------------------------------------------------------------------- #
# The ledger and the cap
# --------------------------------------------------------------------------- #


class CapReached(LLMLimitReached):
    """The study's cap of new calls is reached. A subclass of the usage limit, so every layer that lets
    the usage limit through (`LLM.call`, `LLM.map`, `direct.draft_batched`) lets this through too."""


_FIELDS = ("calls", "cost_usd", "input_tokens", "output_tokens", "safety_stops", "refusals", "errors",
           "limit_hits")


def _blank() -> dict[str, Any]:
    return {**{k: 0 for k in _FIELDS}, "cost_usd": 0.0}


class Ledger:
    """Every new model call of the study in one file, shared by threads and processes (`fcntl` lock).

    A call takes its slot before it is made, so the cap counts calls made, failed or not, and a call is
    refused once `cap` slots are taken. Totals, and the same by cell ("<tier>/<arm>" or "<tier>/setup")
    and step.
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


class LedgerBackend:
    """One cell's and step's view of the ledger around the real backend.

    `cut` remembers a call refused by the cap or met by the usage limit: the step is then not saved,
    even where the code it ran swallowed the error. `allow(kw)`, if given, says whether a request may
    be sent at all (the A1 rerun allows only the merge); a request it refuses fails as a cache miss.
    """

    def __init__(self, inner, ledger: Ledger, cell: str, step: str, allow=None):
        self.inner, self.ledger, self.cell, self.step, self.allow = inner, ledger, cell, step, allow
        self.cut: LLMLimitReached | None = None
        self.refused = 0
        self.lock = threading.Lock()

    def complete(self, **kw):
        if self.allow is not None and not self.allow(kw):
            with self.lock:
                self.refused += 1
            raise LLMError("cache miss for a request this step may not send (A1 rerun: only the merge is new)")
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


_RETRY_NOTE = re.compile(r"\n\nYour verdicts must cover every fact number from 1 to \d+, each number exactly "
                         r"once, and no other numbers\.$")


class StudyLLM(LLM):
    """`llm.LLM` that never sends the scorer's reworded retry of a reply the safety filter stopped.

    `facts.map_covering` asks a judge again, with a note appended, when the first reply failed or missed
    fact numbers. After a stop that would be a reworded retry of a stopped reply, which this study does
    not make: the call raises `LLMRefusal` without being sent, and its facts stay unjudged. Every other
    request is `LLM.call`'s.
    """

    def __init__(self, settings=None):
        super().__init__(settings)
        self.blocked_retries = 0

    def call(self, stage, system, prompt, output, **kw):
        from .llm import cache_key, schema_for

        m = _RETRY_NOTE.search(prompt)
        if m:
            base = prompt[:m.start()]
            key = cache_key(self.settings.model_for(stage), self.settings.effort_for(stage), system, base,
                            schema_for(output), replicate=self.settings.replicate)
            hit = self.cache.get_json(key)
            if hit is not None and (hit.get("meta") or {}).get("safety_stops"):
                with self._stops_lock:
                    self.blocked_retries += 1
                raise LLMRefusal("not asked again: the first reply was stopped by the safety filter")
        return super().call(stage, system, prompt, output, **kw)


_inner_backend = None


def _inner():
    global _inner_backend
    with _lock:
        if _inner_backend is None:
            from .llm import ClaudeCode
            _inner_backend = ClaudeCode(get_settings())
        return _inner_backend


def study_llm(run_dir: Path, cell: str, step: str, inner=None, allow=None, cap: int | None = None) -> StudyLLM:
    """A model wrapper whose new calls go through the study's ledger and cap."""
    llm = StudyLLM(get_settings())
    llm.backend = LedgerBackend(inner or _inner(), Ledger(run_dir / LEDGER, cap), cell, step, allow)
    llm.usage.phase = step
    return llm


def cache_only_llm(step: str) -> LLM:
    """A model wrapper that only reads the cache; every miss is counted and fails."""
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
    backend = getattr(llm, "backend", None)
    return {**summary["total"], "new_calls": summary["total"]["calls"] - summary["total"]["cached"],
            "wall_seconds": round(time.time() - started, 1), "by_stage": by_stage,
            "safety_stops": getattr(llm, "safety_stops", 0),
            "blocked_retries": getattr(llm, "blocked_retries", 0),
            "refused_requests": getattr(backend, "refused", 0), **extra}


# --------------------------------------------------------------------------- #
# Entries
# --------------------------------------------------------------------------- #


class Entry:
    """One entry's folder: inputs, papers (read back from the HTTP cache as the reference recorded them)."""

    def __init__(self, run_dir: Path, mim: str):
        from .models import GoldEntry, Seed
        self.run_dir, self.mim, self.dir = run_dir, mim, run_dir / mim
        self.seed = Seed.model_validate(_read(self.dir / "seed.json"))
        self.gold = GoldEntry.model_validate(_read(self.dir / "gold.json"))
        self.records = _read(self.dir / "papers.json")
        self._papers = None

    @property
    def papers(self):
        if self._papers is None:
            from .sources.fulltext import load_papers
            papers = load_papers([r["pmid"] for r in self.records], with_fulltext=True)
            recorded = {r["pmid"]: r.get("content_level") for r in self.records}
            wrong = {p.pmid: (p.content_level, recorded.get(p.pmid)) for p in papers
                     if p.content_level != recorded.get(p.pmid)}
            if wrong or len(papers) != len(self.records):
                raise RuntimeError(f"[{self.mim}] papers do not read as the reference recorded them: {wrong}")
            self._papers = papers
        return self._papers

    def usage(self) -> dict[str, Any]:
        path = self.dir / "usage.json"
        return _read(path) if path.exists() else {"arms": {}}

    def save_usage(self, arm: str, step: str, block: dict[str, Any]) -> None:
        with _lock:
            data = self.usage()
            data.setdefault("arms", {}).setdefault(arm, {})[step] = block
            _write(self.dir / "usage.json", data)


def entries_of(run_dir: Path) -> dict[str, list[str]]:
    return _read(run_dir / "entries.json")["tiers"]


def tier_of(run_dir: Path) -> dict[str, str]:
    return {m: t for t, mims in entries_of(run_dir).items() for m in mims}


def write_entries(root: Path, run_dir: Path) -> dict[str, Any]:
    """runs/manyrefs/entries.json from the evaluation sets (and the A1 entries), with the files' hashes.

    Before evalsets/manyrefs_b12.tsv is written, tier B holds its first four entries only, which the design
    fixes whatever the rest of the draw finds (`manyrefs_draw.B_FIRST`), marked provisional; the file, once
    written, must begin with them.
    """
    from .manyrefs_draw import B_FIRST

    tiers: dict[str, list[str]] = {}
    files: dict[str, Any] = {}
    provisional: list[str] = []
    for tier, rel in TIER_FILES.items():
        path = root / rel
        if path.exists():
            tiers[tier] = tsv_mims(path)
            files[tier] = {"file": rel, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        elif tier == "B":
            tiers[tier] = list(B_FIRST)
            provisional.append(tier)
    if "B" not in provisional and tiers.get("B", [])[:len(B_FIRST)] != list(B_FIRST):
        raise RuntimeError(f"{TIER_FILES['B']} does not begin with {list(B_FIRST)}")
    tiers["A1"] = list(A1_ENTRIES)
    every = [m for t in TIERS for m in tiers.get(t, [])]
    if len(every) != len(set(every)):
        raise RuntimeError("an entry is in more than one tier")
    record = {"tiers": tiers, "files": files, "a1_source_run": A1_RUN, "provisional": provisional}
    path = run_dir / "entries.json"
    if path.exists():
        old = _read(path)
        for t, mims in old["tiers"].items():
            if t not in tiers:
                continue
            extends = t in (old.get("provisional") or []) and tiers[t][:len(mims)] == mims
            if tiers[t] != mims and not extends:
                raise RuntimeError(f"{path}: tier {t} has other entries than {TIER_FILES.get(t, t)}; not overwritten")
    _write(path, record)
    return record


def build_reference(run_dir: Path, mim: str) -> dict[str, Any]:
    """The reference as `pipeline.run_entry` builds it: gold, seed (gene withheld), oracle papers with full text."""
    from .gold import build_gold, seed_from_gold
    from .pipeline import _paper_record
    from .retrieve import retrieve_oracle

    out = run_dir / mim
    if all((out / f).exists() for f in ("gold.json", "seed.json", "papers.json")):
        return {"mim": mim, "built": False}
    gold = build_gold(mim)
    seed = seed_from_gold(gold)
    if seed.entry_type == "phenotype":
        seed.gene_symbols = []
    papers, retrieval = retrieve_oracle(gold.cited_pmids, with_fulltext=True)
    _write(out / "gold.json", gold.model_dump())
    _write(out / "seed.json", seed.model_dump())
    _write(out / "retrieval.json", retrieval)
    _write(out / "papers.json", [_paper_record(p) for p in papers])
    _write(out / "source.json", {"source": "built here", "mim": mim})
    levels = {}
    for p in papers:
        levels[p.content_level] = levels.get(p.content_level, 0) + 1
    return {"mim": mim, "built": True, "papers": len(papers), "levels": levels,
            "chars": sum(len(p.source_text()) for p in papers)}


def _split_stopped(llm, text: str) -> bool:
    """Whether the frozen-list split of a paragraph is a cached stop (so it is never asked again)."""
    from .facts import SPLIT_SYSTEM, XSplit, _split_prompt
    from .llm import cache_key, schema_for

    key = cache_key(llm.settings.model_for("judge"), llm.settings.effort_for("judge"), SPLIT_SYSTEM,
                    _split_prompt(text), schema_for(XSplit), replicate=llm.settings.replicate)
    hit = llm.cache.get_json(key)
    return bool(hit and (hit.get("meta") or {}).get("safety_stops"))


def freeze(run_dir: Path, mim: str, tier: str, inner=None) -> dict[str, Any]:
    """The frozen fact lists and the "stated in the supplied text" judgements, before any draft.

    Writes gold_facts.json (with availability) and then frozen.json, which lists every paragraph's key,
    fact count and list hash, and every availability record's source key and hash. Returns the record.
    A split or judgement that failed with an error (not a stop) leaves frozen.json unwritten, so setup
    can be run again; a stopped one is final and recorded.
    """
    from .facts import FactStore, availability, frozen_facts, write_gold_facts
    from .gaps import paper_source, per_paper_chars

    e = Entry(run_dir, mim)
    marker = e.dir / "frozen.json"
    if marker.exists():
        return _read(marker)
    if any(e.dir.glob("entry.*.json")):
        raise RuntimeError(f"[{mim}] a draft exists before the fact lists were frozen")
    started = time.time()
    llm = study_llm(run_dir, f"{tier}/setup", "freeze", inner)
    store = FactStore()
    paragraphs = e.gold.scoped_paragraphs
    records = frozen_facts(paragraphs, llm, store) if paragraphs else []
    llm.backend.check()
    missing = [i for i, r in enumerate(records) if r is None]
    stopped = [i for i in missing if _split_stopped(llm, paragraphs[i].text)]
    if set(missing) - set(stopped):
        e.save_usage("_setup", "freeze", _usage(llm, started, incomplete="split failed"))
        raise RuntimeError(f"[{mim}] {len(set(missing) - set(stopped))} fact list(s) could not be split (not a stop)")
    by_pmid = {p.pmid: p for p in e.papers}
    cap = per_paper_chars(len(e.records))
    ok = [i for i, r in enumerate(records) if r is not None]
    avails, n_avail_calls = availability([records[i] for i in ok],
                                         [paper_source(paragraphs[i].pmids, by_pmid, cap) for i in ok],
                                         llm, store, per_paper_chars=cap)
    llm.backend.check()
    errors = [a for a in avails if a.get("error")]
    avail_stopped = [a for a in errors if "safety filter" in str(a.get("error"))]
    if len(errors) > len(avail_stopped):
        e.save_usage("_setup", "freeze", _usage(llm, started, incomplete="availability failed"))
        raise RuntimeError(f"[{mim}] {len(errors) - len(avail_stopped)} availability judgement(s) failed (not a stop)")
    write_gold_facts(e.dir, mim, records, paragraphs,
                     availability={a["key"]: {k: a.get(k) for k in ("source_key", "per_paper_chars", "rows")}
                                   for a in avails})
    record = {
        "mim": mim, "tier": tier, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "paragraphs": [{"key": r["key"] if r else None, "n_facts": len(r["facts"]) if r else None,
                        "list_sha256": _sha(r["facts"]) if r else None} for r in records],
        "split_stopped": len(stopped), "per_paper_chars": cap,
        "availability": [{"key": a["key"], "source_key": a["source_key"], "rows_sha256": _sha(a.get("rows")),
                          "error": a.get("error")} for a in avails],
        "availability_stopped": len(avail_stopped), "availability_calls": n_avail_calls,
        "n_facts": sum(len(r["facts"]) for r in records if r),
    }
    e.save_usage("_setup", "freeze", _usage(llm, started))
    _write(marker, record)
    return record


def setup_a1(run_dir: Path, mim: str) -> dict[str, Any]:
    """An A1 entry: the round-2 inputs and the agent, kg and cohort drafts copied from runs/largeft.

    The fact lists were split in round 2 (by a splitter that sees no draft); they must be in the store.
    No availability is judged for these entries.
    """
    from .facts import FactStore, frozen_facts
    from .models import GoldEntry

    src, out = run_dir_of(A1_RUN) / mim, run_dir / mim
    out.mkdir(parents=True, exist_ok=True)
    for f in ("seed.json", "gold.json", "papers.json", "retrieval.json", "gold_facts.json"):
        if (src / f).exists() and not (out / f).exists():
            shutil.copy2(src / f, out / f)
    _write(out / "source.json", {"source_run": A1_RUN, "mim": mim})
    copied = []
    for arm in ("agent", "kg", "cohort"):
        for suffix in ("json", "md"):
            target = out / f"entry.{arm}.{suffix}"
            if not target.exists():
                shutil.copy2(src / f"entry.{arm}.{suffix}", target)
                copied.append(target.name)
    marker = out / "frozen.json"
    if not marker.exists():
        gold = GoldEntry.model_validate(_read(out / "gold.json"))
        records = frozen_facts(gold.scoped_paragraphs, cache_only_llm("freeze"), FactStore(), split_missing=False)
        if any(r is None for r in records):
            raise RuntimeError(f"[{mim}] a round-2 fact list is missing from the store")
        _write(marker, {"mim": mim, "tier": "A1", "frozen_at": "round 2 (copied)", "source_run": A1_RUN,
                        "paragraphs": [{"key": r["key"], "n_facts": len(r["facts"]), "list_sha256": _sha(r["facts"])}
                                       for r in records],
                        "availability": None, "n_facts": sum(len(r["facts"]) for r in records)})
    return {"mim": mim, "copied": copied}


def setup(name: str = RUN, tiers: Iterable[str] = TIERS, mims: list[str] | None = None, inner=None,
          jobs: int = 1) -> dict[str, Any]:
    root = Path.cwd()
    run_dir = run_dir_of(name)
    run_dir.mkdir(parents=True, exist_ok=True)
    record = write_entries(root, run_dir)
    settings_path = run_dir / "settings.json"
    checked = check_settings()
    if settings_path.exists():
        if _read(settings_path)["checked"] != checked:
            raise RuntimeError(f"settings differ from {settings_path}")
    else:
        _write(settings_path, {"checked": checked, "cli_version": _cli_version(), "call_cap": CALL_CAP,
                               "created": time.strftime("%Y-%m-%dT%H:%M:%S")})
    todo = [(t, m) for t in tiers for m in record["tiers"].get(t, []) if not mims or m in mims]
    out: dict[str, Any] = {"done": {}, "failed": {}}

    def one(tm):
        tier, mim = tm
        if tier == "A1":
            return setup_a1(run_dir, mim)
        ref = build_reference(run_dir, mim)
        return {"reference": ref, "frozen": {k: v for k, v in freeze(run_dir, mim, tier, inner).items()
                                             if k in ("n_facts", "split_stopped", "availability_stopped",
                                                      "availability_calls")}}

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {pool.submit(one, tm): tm for tm in todo}
        for f in as_completed(futures):
            tier, mim = futures[f]
            try:
                out["done"][mim] = f.result()
                _progress(run_dir, mim=mim, tier=tier, step="setup", result=out["done"][mim])
            except LLMLimitReached:
                raise
            except Exception as exc:  # noqa: BLE001 - one entry must not stop the others
                log.exception("[%s] setup failed", mim)
                out["failed"][mim] = f"{type(exc).__name__}: {exc}"
                _progress(run_dir, mim=mim, tier=tier, step="setup", error=out["failed"][mim][:400])
    return out


# --------------------------------------------------------------------------- #
# Generation and scoring
# --------------------------------------------------------------------------- #


def _content_levels(papers) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in papers:
        out[p.content_level] = out.get(p.content_level, 0) + 1
    return out


def _save_draft(e: Entry, arm: str, entry) -> None:
    from .render import entry_markdown
    _write(e.dir / f"entry.{arm}.json", entry.model_dump())
    _write(e.dir / f"entry.{arm}.md", entry_markdown(entry) if not entry.meta.get("stopped")
           else f"# {e.seed.title}\n\nNo entry was written: {entry.meta['stopped']}.\n")


def _merge_only(kw: dict[str, Any]) -> bool:
    from .strategies.direct import MERGE_SYSTEM
    return kw.get("system") == MERGE_SYSTEM


def generate(e: Entry, arm: str, tier: str, inner=None) -> None:
    """One arm, once, with the study's model; no audit, no repair. A stopped writer leaves no draft."""
    from .models import GeneratedEntry
    from .strategies import run_strategy

    if not (e.dir / "frozen.json").exists():
        raise RuntimeError(f"[{e.mim}] the fact lists are not frozen: run setup first")
    started = time.time()
    allow = _merge_only if tier == "A1" else None
    llm = study_llm(e.run_dir, f"{tier}/{arm}", "generate", inner, allow)
    try:
        entry = run_strategy(arm, e.seed, e.papers, llm, e.dir)
    except LLMRefusal as exc:
        llm.backend.check()
        if llm.backend.refused:
            raise RuntimeError(f"[{e.mim}] {arm}: a request other than the merge missed the cache") from exc
        log.warning("[%s] %s: no entry written: %s", e.mim, arm, exc)
        entry = GeneratedEntry(mim=e.seed.mim, entry_type=e.seed.entry_type, title=e.seed.title,
                               meta={"strategy": arm, "stopped": str(exc)})
    llm.backend.check()
    if llm.backend.refused:
        raise RuntimeError(f"[{e.mim}] {arm}: {llm.backend.refused} request(s) other than the merge missed the cache")
    entry.meta["papers_by_content_level"] = _content_levels(e.papers)
    entry.meta["audit"] = "not run (unrepaired draft, no audit)"
    if tier == "A1":
        entry.meta["a1_rerun"] = {"source_run": A1_RUN, "rule": "R2", "new_calls_allowed": "merge only"}
    _save_draft(e, arm, entry)
    e.save_usage(arm, "generate", _usage(llm, started))


def score(e: Entry, arm: str, tier: str, inner=None) -> None:
    """Study M's scoring of one stored draft: frozen facts only (no adaptive judge), synopsis, variants."""
    from collections import defaultdict

    from .evaluate import eval_genes, eval_inheritance, eval_references, eval_synopsis, eval_variants
    from .facts import FactStore, eval_gold_text_frozen, frozen_facts
    from .models import GeneratedEntry

    started = time.time()
    entry = GeneratedEntry.model_validate(_read(e.dir / f"entry.{arm}.json"))
    stopped = entry.meta.get("stopped")
    llm = cache_only_llm("score") if stopped else study_llm(e.run_dir, f"{tier}/{arm}", "score", inner)
    gold = e.gold
    levels = {r["pmid"]: r.get("content_level", "not_retrieved") for r in e.records}
    access: dict[str, int] = defaultdict(int)
    for pmid in gold.cited_pmids:
        access[levels.get(pmid, "not_retrieved")] += 1
    records = frozen_facts(gold.scoped_paragraphs, llm, FactStore(), split_missing=False) \
        if gold.scoped_paragraphs else []
    marker = _read(e.dir / "frozen.json")
    keys = [p["key"] for p in marker["paragraphs"]]
    if [r["key"] if r else None for r in records] != keys:
        raise RuntimeError(f"[{e.mim}] the fact lists in the store differ from frozen.json")
    if any(r is not None and _sha(r["facts"]) != p["list_sha256"] for r, p in zip(records, marker["paragraphs"])):
        raise RuntimeError(f"[{e.mim}] a fact list changed after it was frozen")
    evaluation = {
        "mim": gold.mim, "title": gold.title, "strategy": arm, "tier": tier,
        "gold_reference_access": dict(access),
        "references": eval_references(entry, gold, [r["pmid"] for r in e.records]),
        "genes": eval_genes(entry, gold), "inheritance": eval_inheritance(entry, gold),
        "synopsis": eval_synopsis(entry, gold), "variants": eval_variants(entry, gold, llm),
        "gold_text_frozen": eval_gold_text_frozen(entry, gold, levels, llm, records=records),
        "retrieval": "oracle", "audited": False,
        "scoring": "frozen facts (as Study M); no adaptive gold_text; unrepaired draft, no audit",
    }
    if stopped:
        if llm.backend.misses:
            raise RuntimeError(f"[{e.mim}] {arm}: scoring an empty draft asked for {llm.backend.misses} call(s)")
        evaluation["stopped"] = stopped
    else:
        llm.backend.check()
    _write(e.dir / f"eval.{arm}.json", evaluation)
    e.save_usage(arm, "score", _usage(llm, started))


def run_entry(run_dir: Path, mim: str, tier: str, arms: Iterable[str] | None = None, inner=None) -> dict[str, str]:
    """Every step of every arm not yet done, in `ARMS` order. A failed step is recorded and the next arm
    runs; the cap and the usage limit stop the entry at once."""
    e = Entry(run_dir, mim)
    wanted = [a for a in ARMS if a in TIER_ARMS[tier] and (arms is None or a in arms)]
    done: dict[str, str] = {}
    if any(not (e.dir / f"eval.{a}.json").exists() for a in wanted):
        t0 = time.time()
        _ = e.papers   # read before any arm, so no arm's wall time includes it
        log.info("[%s] papers read in %.0f s", mim, time.time() - t0)
    for arm in wanted:
        failed = e.dir / f"failed.{arm}.json"
        for step in STEPS:
            target = e.dir / (f"entry.{arm}.json" if step == "generate" else f"eval.{arm}.json")
            if target.exists():
                continue
            if step == "score" and not (e.dir / f"entry.{arm}.json").exists():
                break
            t0 = time.time()
            before = Ledger(run_dir / LEDGER).used()
            try:
                (generate if step == "generate" else score)(e, arm, tier, inner)
            except LLMLimitReached:
                raise
            except Exception as exc:  # noqa: BLE001 - recorded per arm; the entry's other arms still run
                log.exception("[%s] %s %s failed", mim, arm, step)
                _write(failed, {"arm": arm, "step": step, "error": f"{type(exc).__name__}: {exc}",
                                "traceback": traceback.format_exc()[-4000:],
                                "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
                _progress(run_dir, mim=mim, tier=tier, arm=arm, step=step, error=f"{type(exc).__name__}: {exc}"[:400])
                done[arm] = "failed"
                break
            if failed.exists():
                failed.unlink()
            _progress(run_dir, mim=mim, tier=tier, arm=arm, step=step, seconds=round(time.time() - t0, 1),
                      ledger_calls_all_threads=Ledger(run_dir / LEDGER).used() - before)
            log.info("[%s] %s %s done in %.0f s", mim, arm, step, time.time() - t0)
        done.setdefault(arm, "done" if (e.dir / f"eval.{arm}.json").exists() else "not done")
    return done


def run(name: str = RUN, tiers: Iterable[str] = TIERS, mims: list[str] | None = None,
        arms: Iterable[str] | None = None, jobs: int = 1, limit: int | None = None, inner=None) -> dict[str, Any]:
    """Run (or continue) the study: the entries of `tiers` (or `mims`), in tier order then file order."""
    run_dir = run_dir_of(name)
    stored = _read(run_dir / "settings.json")["checked"]
    if check_settings() != stored:
        raise RuntimeError("settings differ from runs/manyrefs/settings.json")
    every = entries_of(run_dir)
    todo = [(t, m) for t in tiers for m in every.get(t, []) if not mims or m in mims]
    unknown = sorted(set(mims or []) - {m for _, m in todo})
    if unknown:
        raise ValueError(f"not among the study's entries of tiers {list(tiers)}: {unknown}")
    not_frozen = [m for _, m in todo if not (run_dir / m / "frozen.json").exists()]
    if not_frozen:
        raise RuntimeError(f"run setup first; not frozen: {not_frozen}")
    if limit:
        todo = todo[:limit]
    ledger = Ledger(run_dir / LEDGER)
    out: dict[str, Any] = {"entries": [m for _, m in todo], "results": {}, "failures": {}, "stopped": None}
    if ledger.used() >= ledger.cap:
        out["stopped"] = f"the cap of {ledger.cap} new calls was already reached"
        return out
    from .sources.hpo import get_hpo
    get_hpo()
    limit_hit: LLMLimitReached | None = None
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {pool.submit(run_entry, run_dir, m, t, arms, inner): (t, m) for t, m in todo}
        for future in as_completed(futures):
            t, m = futures[future]
            try:
                out["results"][m] = future.result()
            except LLMLimitReached as exc:
                limit_hit = limit_hit or exc
                out["stopped"] = f"{type(exc).__name__}: {exc}"
                _progress(run_dir, mim=m, stopped=out["stopped"][:300])
                for f in futures:
                    f.cancel()
            except Exception as exc:  # noqa: BLE001 - one entry must not lose the others
                log.exception("[%s] failed", m)
                out["failures"][m] = f"{type(exc).__name__}: {exc}"
                _progress(run_dir, mim=m, error=out["failures"][m][:300])
    out["ledger"] = {k: v for k, v in ledger.read().items() if k != "by_cell"}
    if limit_hit is not None and not isinstance(limit_hit, CapReached):
        raise limit_hit
    return out


# --------------------------------------------------------------------------- #
# Reading the run into plain data (numbers and ids only)
# --------------------------------------------------------------------------- #


def arm_record(d: Path, arm: str) -> dict[str, Any]:
    """One arm's draft record (`pairwise.draft_record`) with its stops, or its status if it has none."""
    from .pairwise import draft_record

    ev, en, failed = d / f"eval.{arm}.json", d / f"entry.{arm}.json", d / f"failed.{arm}.json"
    if ev.exists() and en.exists():
        entry = _read(en)
        rec = draft_record(_read(ev), entry)
        meta = entry.get("meta") or {}
        b = meta.get("direct_batching") or {}
        if b.get("used"):
            rec["batches"] = len(b.get("batches") or [])
            rec["stopped_batches"] = [x["batch"] for x in b.get("stopped_batches") or []]
            rec["merge_call"] = len(b.get("batches") or []) - len(b.get("stopped_batches") or []) > 1
        return rec
    if failed.exists():
        return {"status": "failed", "reason": _read(failed).get("error"), "facts": [], "dropped": []}
    return {"status": "not_run", "facts": [], "dropped": []}


def collect(run_dir: Path) -> dict[str, Any]:
    """Everything the analysis needs from the run's files: no fact wording, no OMIM text."""
    from .pairwise import stated_ids

    tiers = entries_of(run_dir)
    data: dict[str, Any] = {"tiers": tiers, "records": {a: {} for a in ARMS}, "stated": {}, "info": {},
                            "usage": {}}
    for tier, mims in tiers.items():
        for mim in mims:
            d = run_dir / mim
            if not (d / "papers.json").exists():
                data["info"][mim] = {"tier": tier, "built": False}
                continue
            papers = _read(d / "papers.json")
            gold = _read(d / "gold.json")
            levels = [p.get("content_level") for p in papers]
            data["info"][mim] = {"tier": tier, "built": True, "n_refs": len(gold.get("cited_pmids") or []),
                                 "n_papers": len(papers), "n_fulltext": levels.count("fulltext"),
                                 "supplied_chars": sum(int(p.get("n_chars") or 0) for p in papers),
                                 "frozen": (d / "frozen.json").exists()}
            if (d / "frozen.json").exists():
                fr = _read(d / "frozen.json")
                data["info"][mim]["n_facts_frozen"] = fr.get("n_facts")
            gf = d / "gold_facts.json"
            if gf.exists() and tier != "A1":
                data["stated"][mim] = sorted(stated_ids(_read(gf)))
            for arm in TIER_ARMS[tier]:
                data["records"][arm][mim] = arm_record(d, arm)
            if (d / "usage.json").exists():
                data["usage"][mim] = _read(d / "usage.json").get("arms", {})
    return data


def small_entry_data(root: Path, results_path: str = SMALL_RESULTS, run_name: str = SMALL_RUN
                     ) -> dict[str, Any] | None:
    """Study M's small-entry baseline: draft records of its main-setting cells on the 93 entries.

    Read through M's own files: its result file (`results/matched93/matched93.json`, per-entry status,
    measures and dropped papers) when it exists, else its run folder (`runs/matched93/<mim>/eval.<cell>.json`
    and `entry.<cell>.json`, read with `pairwise.draft_record`). A result-file record carries the facts-
    conveyed value but not the marks; that is the paper-level value wherever neither arm dropped a paper
    (at the main settings the 93 entries are complete for every strategy). Where one did, the marks are read
    from the run folder. Nothing is written.
    """
    from .pairwise import draft_record

    results = root / results_path
    run_dir = root / "runs" / run_name
    out: dict[str, Any] = {"records": {c: {} for c in SMALL_CELLS}}
    if results.exists():
        res = _read(results)
        out["entries"] = list(res["entries"])
        out["source"] = results_path
        out["incomplete_run"] = res.get("incomplete_run")
        for cell in SMALL_CELLS:
            for mim, r in (res.get("per_entry") or {}).get(cell, {}).items():
                rec = {"status": r.get("status"), "dropped": list(r.get("dropped") or []), "facts": None,
                       "value": (r.get("measures") or {}).get("facts")}
                if rec["status"] == "incomplete" and (run_dir / mim / f"eval.{cell}.json").exists():
                    full = draft_record(_read(run_dir / mim / f"eval.{cell}.json"),
                                        _read(run_dir / mim / f"entry.{cell}.json"))
                    rec["facts"] = full["facts"]
                out["records"][cell][mim] = rec
        return out
    if (run_dir / "entries.json").exists():
        out["entries"] = list(_read(run_dir / "entries.json")["entries"])
        out["source"] = f"runs/{run_name} (per-entry files; Study M's result file does not exist yet)"
        for mim in out["entries"]:
            for cell in SMALL_CELLS:
                ev, en = run_dir / mim / f"eval.{cell}.json", run_dir / mim / f"entry.{cell}.json"
                if ev.exists() and en.exists():
                    rec = draft_record(_read(ev), _read(en))
                    from .pairwise import coverage
                    rec["value"] = coverage(rec["facts"])[0]
                    out["records"][cell][mim] = rec
        return out
    return None


def small_diffs(small: dict[str, Any], design: str) -> dict[str, Any]:
    """Per-entry design minus direct reading on Study M's entries, under the paper-level rule."""
    from .pairwise import drafted, pair_value

    diffs: dict[str, float] = {}
    left_out: dict[str, str] = {}
    for mim in small["entries"]:
        ra, rb = small["records"][design].get(mim), small["records"][BASELINE].get(mim)
        if not (drafted(ra) and drafted(rb)):
            left_out[mim] = "no draft" if (ra and rb) else "not scored yet"
            continue
        if not ra.get("dropped") and not rb.get("dropped"):
            if ra.get("value") is None or rb.get("value") is None:
                left_out[mim] = "no value"
                continue
            diffs[mim] = ra["value"] - rb["value"]
            continue
        if ra.get("facts") is None or rb.get("facts") is None:
            left_out[mim] = "a paper was dropped and the marks are not readable"
            continue
        v = pair_value(ra, rb)
        if v is None or v["a"] is None or v["b"] is None:
            left_out[mim] = "no fact left after the exclusion"
            continue
        diffs[mim] = v["a"] - v["b"]
    return {"diffs": diffs, "left_out": left_out}


# --------------------------------------------------------------------------- #
# The analysis (pure functions of the collected data)
# --------------------------------------------------------------------------- #


def _drafted_status(rec: dict[str, Any] | None) -> bool:
    return bool(rec) and rec.get("status") in ("complete", "incomplete")


def completion(data: dict[str, Any], tier: str) -> dict[str, Any]:
    out = {}
    mims = data["tiers"].get(tier, [])
    for arm in TIER_ARMS[tier]:
        rows = {m: data["records"][arm].get(m) or {"status": "not_run"} for m in mims}
        counts = {k: sum(1 for r in rows.values() if r.get("status") == k)
                  for k in ("complete", "incomplete", "no_draft", "failed", "not_run")}
        out[arm] = {
            "counts": counts,
            "writer_stopped": sorted(m for m, r in rows.items() if r.get("status") == "no_draft"),
            "papers_dropped": {m: len(r.get("dropped") or []) for m, r in rows.items() if r.get("dropped")},
            "stopped_batches": {m: r["stopped_batches"] for m, r in rows.items() if r.get("stopped_batches")},
            "failed": {m: str(r.get("reason"))[:200] for m, r in rows.items() if r.get("status") == "failed"},
        }
    return out


def _keep(data: dict[str, Any], mims: list[str]) -> dict[str, set[str]]:
    return {m: set(data["stated"].get(m, [])) for m in mims}


def comparison(data: dict[str, Any], a: str, b: str, mims: list[str], *, keep=None, as_zero: bool = False,
               test: bool = True) -> dict[str, Any]:
    """`a` minus `b` on `mims` under the paper-level rule: per-entry values, exclusions, statistics."""
    from .pairwise import compare_pair, paired_stats

    res = compare_pair(data["records"][a], data["records"][b], mims, keep=keep, as_zero=as_zero)
    st = paired_stats(res["pairs"])
    if st is not None and not test:
        st = {k: v for k, v in st.items() if k != "sign_test_p"}
    res["stats"] = st
    res["a"], res["b"] = a, b
    res["per_entry"] = {m: {k: (round(v, 4) if isinstance(v, float) else v) for k, v in row.items()
                            if k != "papers_excluded"} | {"papers_excluded": len(row["papers_excluded"])}
                        for m, row in res["per_entry"].items()}
    res.pop("pairs")
    return res


def median_split(sizes: dict[str, float]) -> tuple[float | None, list[str], list[str]]:
    """Entries at or below the median size, and those above it (as `largetier.median_split`)."""
    if not sizes:
        return None, [], []
    med = statistics.median(sizes.values())
    return (med, [m for m, v in sizes.items() if v <= med], [m for m, v in sizes.items() if v > med])


def interaction(data: dict[str, Any], small: dict[str, Any] | None, design: str) -> dict[str, Any]:
    """Tier A's (design minus direct) minus the same on Study M's small entries; both sets resampled."""
    from .pairwise import compare_pair, difference_of_means

    tier_a = data["tiers"].get("A", [])
    big = compare_pair(data["records"][design], data["records"][BASELINE], tier_a)
    big_diffs = [a - b for a, b in big["pairs"]]
    out: dict[str, Any] = {"design": design, "tier_a_n": len(big_diffs)}
    if small is None:
        out["small"] = None
        out["note"] = "Study M's results are not available yet"
        return out
    sd = small_diffs(small, design)
    out["small_n"] = len(sd["diffs"])
    out["small_source"] = small.get("source")
    out["small_left_out"] = sd["left_out"]
    out["small_incomplete_run"] = small.get("incomplete_run")
    out["tier_a_mean"] = round(statistics.mean(big_diffs), 4) if big_diffs else None
    out["small_mean"] = round(statistics.mean(sd["diffs"].values()), 4) if sd["diffs"] else None
    out["difference"] = difference_of_means(big_diffs, list(sd["diffs"].values()))
    return out


def analyse(data: dict[str, Any], small: dict[str, Any] | None = None) -> dict[str, Any]:
    """Section L's analysis, from collected data."""
    from .pairwise import all_complete

    A, B, A1 = (data["tiers"].get(t, []) for t in TIERS)
    stated_A = _keep(data, A)
    sizes = {m: data["info"][m]["supplied_chars"] for m in A if (data["info"].get(m) or {}).get("built")}
    med, lower, upper = median_split(sizes)
    complete_A = all_complete(data["records"], TIER_ARMS["A"], A)
    res: dict[str, Any] = {
        "bootstrap": {"seed": 7, "resamples": 10_000, "interval": "percentile 95%, over entries; a fresh "
                      "random.Random(7) per comparison; none below 5 entries"},
        "completion": {t: completion(data, t) for t in TIERS if data["tiers"].get(t)},
        "primary": {d: comparison(data, d, BASELINE, A) for d in DESIGNS},
        "interaction": {d: interaction(data, small, d) for d in DESIGNS},
        "tier_b": {
            **{f"{d}-{BASELINE}": comparison(data, d, BASELINE, B, test=False) for d in (*DESIGNS, VARIANT)},
            **{f"{d}-{VARIANT}": comparison(data, d, VARIANT, B, test=False) for d in DESIGNS},
        },
        "a1": {d: comparison(data, d, BASELINE, A1, test=False) for d in DESIGNS},
        "secondary": {
            "stated": {d: comparison(data, d, BASELINE, A, keep=stated_A) for d in DESIGNS},
            "median_supplied_chars": med,
            "lower_half": {d: comparison(data, d, BASELINE, lower) for d in DESIGNS},
            "upper_half": {d: comparison(data, d, BASELINE, upper) for d in DESIGNS},
        },
        "sensitivity": {
            "all_arms_entries": complete_A,
            "all_arms": {d: comparison(data, d, BASELINE, complete_A) for d in DESIGNS},
            "as_zero": {d: comparison(data, d, BASELINE, A, as_zero=True) for d in DESIGNS},
        },
    }
    return res


# --------------------------------------------------------------------------- #
# Cost
# --------------------------------------------------------------------------- #


def cost(data: dict[str, Any], ledger: dict[str, Any]) -> dict[str, Any]:
    """New calls, list price of the new calls, and wall time per tier, arm and entry (from usage.json)."""
    rows: list[dict[str, Any]] = []
    for tier, mims in data["tiers"].items():
        for mim in mims:
            usage = data["usage"].get(mim) or {}
            for arm in ("_setup", *TIER_ARMS[tier]):
                u = usage.get(arm) or {}
                if not u:
                    continue
                row = {"tier": tier, "mim": mim, "arm": arm}
                for step, block in u.items():
                    row[f"{step}_new_calls"] = block.get("new_calls", block.get("calls", 0) - block.get("cached", 0))
                    row[f"{step}_calls"] = block.get("calls", 0)
                    row[f"{step}_usd_new"] = round(block.get("list_price_usd", 0.0), 4)
                    row[f"{step}_usd_full"] = round(block.get("full_list_price_usd", 0.0), 4)
                    row[f"{step}_wall_s"] = block.get("wall_seconds", 0)
                row["new_calls"] = sum(v for k, v in row.items() if k.endswith("_new_calls"))
                row["usd_new"] = round(sum(v for k, v in row.items() if k.endswith("_usd_new")), 4)
                row["usd_full"] = round(sum(v for k, v in row.items() if k.endswith("_usd_full")), 4)
                row["wall_s"] = round(sum(v for k, v in row.items() if k.endswith("_wall_s")), 1)
                rows.append(row)
    by: dict[str, dict[str, Any]] = {}
    for r in rows:
        key = f"{r['tier']}/{r['arm']}"
        c = by.setdefault(key, {"entries": 0, "new_calls": 0, "usd_new": 0.0, "usd_full": 0.0, "wall_s": 0.0})
        c["entries"] += 1
        c["new_calls"] += r["new_calls"]
        c["usd_new"] = round(c["usd_new"] + r["usd_new"], 4)
        c["usd_full"] = round(c["usd_full"] + r["usd_full"], 4)
        c["wall_s"] = round(c["wall_s"] + r["wall_s"], 1)
    for c in by.values():
        c["new_calls_per_entry"] = round(c["new_calls"] / c["entries"], 1) if c["entries"] else None
        c["usd_new_per_entry"] = round(c["usd_new"] / c["entries"], 2) if c["entries"] else None
    return {"ledger": {k: v for k, v in ledger.items() if k != "by_cell"},
            "ledger_by_cell": {k: {kk: vv for kk, vv in v.items() if kk != "by_step"}
                               for k, v in (ledger.get("by_cell") or {}).items()},
            "by_tier_arm": by, "per_entry": rows}


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #


def _pp(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:+.1f}"


def _pc(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.1f}"


def _ci(st: dict[str, Any] | None) -> str:
    if not st or not st.get("ci95"):
        return "–"
    return f"[{_pp(st['ci95'][0])}, {_pp(st['ci95'][1])}]"


def _ci_pair(ci) -> str:
    return "–" if not ci else f"[{_pp(ci[0])}, {_pp(ci[1])}]"


def _p(x) -> str:
    return "–" if x is None else f"{x:.3f}"


def _row(name: str, c: dict[str, Any], test: bool = True) -> str:
    st = c.get("stats")
    if not st:
        return f"| {name} | 0 | – | – | – | – | – |" + (" – |" if test else "") + f" {_pc(c.get('share_excluded'))} |"
    cells = (f"| {name} | {st['n']} | {_pc(st['mean_a'])} | {_pc(st['mean_b'])} | {_pp(st['difference'])} | "
             f"{_ci(st)} | {st['better']} / {st['worse']} / {st['ties']} |")
    if test:
        cells += f" {_p(st.get('sign_test_p'))} |"
    return cells + f" {_pc(c.get('share_excluded'))} |"


def _table(rows: dict[str, dict[str, Any]], test: bool = True, names: dict[str, str] | None = None) -> list[str]:
    head = "| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied |"
    head += " sign p |" if test else ""
    head += " facts excluded % |"
    sep = "|---" * (8 + (1 if test else 0)) + "|"
    L = [head, sep]
    for key, c in rows.items():
        name = (names or {}).get(key) or f"{LABELS.get(c['a'], c['a'])} − {LABELS.get(c['b'], c['b'])}"
        L.append(_row(name, c, test))
    return L


def report_markdown(r: dict[str, Any]) -> str:
    an = r["analysis"]
    L = [f"# Study L: many references, with stop handling fixed in advance", "",
         f"Generated {r['generated']} by `python -m aiomim.manyrefs report` (design: docs/experiments-round3.md, "
         "section L). Numbers only: no curator wording, no fact list.", ""]
    if r.get("status_note"):
        L += [f"**{r['status_note']}**", ""]
    L += ["Measure: OMIM facts conveyed, (present + ½ partial) / judged facts, on unrepaired drafts, against fact "
          "lists frozen before any draft of the entry. Scoring rule (fixed before any run): an entry counts for a "
          "pair if both arms wrote a draft; facts about papers either arm dropped (a stopped per-paper call, R1; a "
          "stopped direct-reading batch, R2) are excluded from both arms; the share excluded is reported. Paired "
          "differences in points, percentile bootstrap 95% interval over entries (10,000 resamples, seed 7; none "
          "below 5 entries), better / worse / tied, exact two-sided sign test.", ""]
    L += ["## Completion and stops", "",
          "complete = draft, nothing dropped; incomplete = draft, papers dropped by stops (R1 or R2); no draft = the "
          "writer (or the merge, or every batch) was stopped; failed = an error, recorded; not run = not reached.", "",
          "| Tier | Arm | complete | incomplete | no draft | failed | not run | papers dropped | stopped batches |",
          "|---|---|---|---|---|---|---|---|---|"]
    for tier, block in an["completion"].items():
        for arm, c in block.items():
            k = c["counts"]
            L.append(f"| {tier} | {LABELS[arm]} | {k['complete']} | {k['incomplete']} | {k['no_draft']} | "
                     f"{k['failed']} | {k['not_run']} | {sum(c['papers_dropped'].values())} | "
                     f"{sum(len(v) for v in c['stopped_batches'].values())} |")
    L += ["", "## Primary: tier A, each design minus direct reading (pairwise, paper-level)", ""]
    L += _table(an["primary"])
    L += ["", "## Interaction with entry size: tier A's difference minus the same on Study M's 93 small entries", "",
          "Small entries: Study M's main-setting cells (unrepaired), read from its files; interval from resampling "
          "both sets independently (10,000 resamples, seed 7).", "",
          "| Design | tier A n | tier A mean (pp) | small n | small mean (pp) | interaction (pp) | 95% CI | small-entry source |",
          "|---|---|---|---|---|---|---|---|"]
    for d, x in an["interaction"].items():
        diff = x.get("difference") or {}
        L.append(f"| {LABELS[d]} | {x.get('tier_a_n', 0)} | {_pp(x.get('tier_a_mean'))} | {x.get('small_n', '–')} | "
                 f"{_pp(x.get('small_mean'))} | {_pp(diff.get('estimate'))} | {_ci_pair(diff.get('ci95'))} | "
                 f"{x.get('small_source') or x.get('note', '–')} |")
    L += ["", "## Tier B (descriptive; no test; intervals indicative only)", ""]
    L += _table(an["tier_b"], test=False)
    b_entries = r["tiers"].get("B", [])
    if b_entries:
        L += ["", "Per pair and entry (tier B): facts excluded / facts, papers excluded.", "",
              "| Pair | " + " | ".join(b_entries) + " |", "|---" * (1 + len(b_entries)) + "|"]
    for key, c in (an["tier_b"] if b_entries else {}).items():
        cells = []
        for m in b_entries:
            v = c["per_entry"].get(m)
            cells.append("–" if v is None else f"{v['facts_excluded']}/{v['facts_total']}, {v['papers_excluded']}p")
        L.append(f"| {key} | " + " | ".join(cells) + " |")
    L += ["", "## The round-2 A1 entries under R2 and the scoring rule (separate row, descriptive)", ""]
    L += _table(an["a1"], test=False)
    sec = an["secondary"]
    L += ["", "## Secondary", "", "Facts the supplied text states (tier A):", ""]
    L += _table(sec["stated"])
    L += ["", f"Tier A split at its median supplied characters ({sec['median_supplied_chars'] or 0:,.0f}):", ""]
    L += _table({f"low-{d}": c for d, c in sec["lower_half"].items()}, names={
        f"low-{d}": f"{LABELS[d]} − direct, at or below the median" for d in DESIGNS})
    L += _table({f"up-{d}": c for d, c in sec["upper_half"].items()}, names={
        f"up-{d}": f"{LABELS[d]} − direct, above the median" for d in DESIGNS})[2:]
    sen = an["sensitivity"]
    L += ["", "## Sensitivity (tier A)", "",
          f"Entry-level rule: entries every arm completed with nothing dropped ({len(sen['all_arms_entries'])}).", ""]
    L += _table(sen["all_arms"])
    L += ["", "A missing draft counted as zero (every entry where at least one arm of the pair wrote a draft):", ""]
    L += _table(sen["as_zero"])
    c = r["cost"]
    L += ["", "## Cost (new calls and list price of the new calls; wall time)", "",
          "| Tier / arm | entries | new calls | per entry | list price new | per entry | as if all fresh | wall h |",
          "|---|---|---|---|---|---|---|---|"]
    for key, v in sorted(c["by_tier_arm"].items()):
        L.append(f"| {key} | {v['entries']} | {v['new_calls']} | {v['new_calls_per_entry']} | ${v['usd_new']:.2f} | "
                 f"${v['usd_new_per_entry']:.2f} | ${v['usd_full']:.2f} | {v['wall_s'] / 3600:.2f} |")
    lg = c["ledger"]
    L += ["", f"Ledger: {lg.get('calls', 0)} new calls of the {lg.get('cap', CALL_CAP)} cap, "
              f"${lg.get('cost_usd', 0):.2f} list price, {lg.get('safety_stops', 0)} safety stops, "
              f"{lg.get('refusals', 0)} refusals, {lg.get('errors', 0)} errors, {lg.get('limit_hits', 0)} usage-limit hits."]
    if r.get("deviations"):
        L += ["", "## Decisions made in the code where the design is silent (fixed before any run)", ""] + [f"- {d}" for d in r["deviations"]]
    return "\n".join(L) + "\n"


# Choices made in the code where docs/experiments-round3.md is silent (fixed before any run; reported).
DEVIATIONS: list[str] = [
    "Variant arm: direct reading with 150,000-character batches batches any entry whose papers exceed 150,000 "
    "characters (threshold = batch size, as direct reading's 600,000 is both); an entry within one unit is read "
    "exactly as direct reading reads it. Setting AIOMIM_DIRECT_B150_THRESHOLD=600000 would batch only above "
    "600,000 (the variant would then equal direct reading on most tier-B entries).",
    "R2 covers stops only: a direct-reading batch that failed for another reason (an error, an empty partial "
    "entry twice) still leaves no draft, and a merge that failed for another reason still concatenates the "
    "partial entries, as before R2.",
    "Scoring: the scorer's reworded retry of a judge reply (facts.map_covering) is not sent after a stopped "
    "reply; those facts stay unjudged. Every other scoring request is as in Study M.",
    "Entries already used: data rows of evalsets/*.tsv, the round-2 shortlist in largeft8.tsv's header, and MIM "
    "folders under runs/ (266 MIM numbers at the tier-A draw; the design's text says 297).",
    "Tier B, step 1: 273300 (290,519 supplied characters in round 2) is taken as one of the four round-2 entries "
    "selected but not run, although later tier-B entries need 300,000.",
    "A1 row: agent, kg and cohort keep their round-2 drafts (copied, unrepaired); direct reading is regenerated "
    "under R2 from the cache, new calls allowed only for a merge; all four are rescored with the frozen lists "
    "(new calls only where a draft is new). No availability judgements, so A1 is not in the stated-facts analysis.",
]


def summarise(name: str = RUN, out_dir: Path | None = None, markdown: bool = False) -> dict[str, Any]:
    run_dir = run_dir_of(name)
    root = Path.cwd()
    data = collect(run_dir)
    small = small_entry_data(root)
    ledger = Ledger(run_dir / LEDGER).read()
    analysis = analyse(data, small)
    expected = sum(len(TIER_ARMS[t]) * len(m) for t, m in data["tiers"].items())
    scored = sum(1 for t, mims in data["tiers"].items() for a in TIER_ARMS[t] for m in mims
                 if (data["records"][a].get(m) or {}).get("status") in ("complete", "incomplete", "no_draft"))
    result = {
        "run": name, "design": "docs/experiments-round3.md, section L",
        "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tiers": data["tiers"],
        "status_note": None if scored == expected else
        f"Run incomplete: {scored} of {expected} arm-entry cells scored; the figures below cover what finished.",
        "entries": {m: {k: v for k, v in info.items()} for m, info in data["info"].items()},
        "analysis": analysis,
        "cost": cost(data, ledger),
        "per_entry": {a: {m: {k: v for k, v in rec.items() if k in ("status", "dropped", "stopped_batches", "batches",
                                                                   "merge_call", "reason")}
                          | {"n_dropped": len(rec.get("dropped") or [])}
                          for m, rec in data["records"][a].items()} for a in ARMS},
        "deviations": DEVIATIONS,
    }
    for a in result["per_entry"].values():
        for rec in a.values():
            rec.pop("dropped", None)
            if rec.get("reason"):
                rec["reason"] = str(rec["reason"])[:200]
    out_dir = Path(out_dir or root / "results" / RUN)
    out_dir.mkdir(parents=True, exist_ok=True)
    from .redact import write_redacted, write_result_json   # passages identical to curator text are removed

    write_result_json(out_dir / f"{RUN}.json", result)
    if markdown:
        write_redacted(out_dir / f"{RUN}.md", report_markdown(result))
    status = ["# Study L run: where it stands", "", "| Tier | Arm | complete | incomplete | no draft | failed | not run |",
              "|---|---|---|---|---|---|---|"]
    for tier, block in analysis["completion"].items():
        for arm, cc in block.items():
            k = cc["counts"]
            status.append(f"| {tier} | {arm} | {k['complete']} | {k['incomplete']} | {k['no_draft']} | {k['failed']} | "
                          f"{k['not_run']} |")
    status += ["", f"Ledger: {ledger.get('calls', 0)} new calls of the {ledger.get('cap', CALL_CAP)} cap, "
                   f"${ledger.get('cost_usd', 0):.2f}."]
    (run_dir / "summary.md").write_text("\n".join(status) + "\n", encoding="utf-8")
    return result


def report(name: str = RUN, out_dir: Path | None = None) -> dict[str, Any]:
    return summarise(name, out_dir, markdown=True)


# --------------------------------------------------------------------------- #
# Projection
# --------------------------------------------------------------------------- #

# Round-2 per-entry figures (results/largeft/large_tier.json, log 9 and 14.1), fitted on the 16 entries:
# generation list price of one direct-reading or agent prompt = a + b x supplied characters (11 single-prompt
# large12 entries); per-paper extraction calls of kg and cohort = papers + 2, at a list price per call of
# a + b x supplied characters (all 16 entries).
ROUND2_RATES = {
    "direct_prompt_usd": (0.331, 0.420e-5), "agent_usd": (0.631, 0.393e-5),
    "extract_call_usd": (0.047, 0.050e-6), "extract_overhead_calls": 2,
    "merge_usd": 1.0,
}


def _entry_sizes(root: Path) -> dict[str, dict[str, Any]]:
    """Papers, supplied characters and in-scope curator paragraphs of every study entry, from the draws.

    Before evalsets/manyrefs_b12.tsv exists, tier B holds the four entries the design fixes (their round-2
    figures, runs/largeft/selection.json), and `tier_b_missing` says how many more the draw will add.
    """
    from .largetier import _load
    from .manyrefs_draw import B_FIRST, B_N
    out: dict[str, dict[str, Any]] = {}
    for tier, rel in TIER_FILES.items():
        path = root / rel
        if not path.exists():
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        head = next(line for line in lines if line.startswith("mim\t")).split("\t")
        for line in lines:
            if line.startswith("#") or line.startswith("mim\t") or not line.strip():
                continue
            row = dict(zip(head, line.split("\t")))
            out[row["mim"]] = {"tier": tier, "n_papers": int(row["n_papers"]), "chars": int(row["source_chars"]),
                               "paragraphs": int(row["n_omim_paragraphs"])}
    if not (root / TIER_FILES["B"]).exists():
        sel = root / "runs" / "largeft" / "selection.json"
        if sel.exists():
            for r in _load(sel)["selected"]:
                if r["mim"] in B_FIRST:
                    out[r["mim"]] = {"tier": "B", "n_papers": r["n_papers"], "chars": r["source_chars"],
                                     "paragraphs": r["n_omim_paragraphs"]}
    # Once the draw has written its file, tier B is what it found (it may be short of 12).
    out_missing = 0 if (root / TIER_FILES["B"]).exists() else max(0, B_N - sum(1 for v in out.values() if v["tier"] == "B"))
    lt = root / "results" / "largeft" / "large_tier.json"
    if lt.exists():
        for e in _load(lt)["entries"]:
            if e["mim"] in A1_ENTRIES:
                out[e["mim"]] = {"tier": "A1", "n_papers": e["n_papers"], "chars": e["supplied_chars"],
                                 "paragraphs": e.get("curator_paragraphs") or 0}
    out["_tier_b_missing"] = {"tier": "-", "n": out_missing}
    return out


def _batches(chars: int, unit: int) -> int:
    return 1 if chars <= unit else -(-chars // unit)


def project(name: str = RUN, root: Path | None = None, extra_b: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """New calls and list price of the whole study, per tier and arm, against the cap.

    Per entry and arm:
      setup       the pilot's new calls per in-scope curator paragraph (one split and one availability call
                  each, fewer where a list is already stored), at the pilot's price per call;
      generation  the calls the arm's method makes for the entry's size (`_method_calls`: direct reading one
                  prompt up to 600,000 characters, else 600,000-character batches and a merge; the variant
                  150,000-character batches and a merge; the agent one session; kg and cohort one extraction
                  per paper and the writer) plus the pilot's further calls (HPO normalisation); list price from
                  the round-2 fits (`ROUND2_RATES`, `_method_usd`) scaled by the pilot's observed/fitted ratio
                  for that tier and arm;
      scoring     the pilot's scoring calls per paragraph and price per call, for that tier and arm.
    Rates come from the pilot entries of the same tier, else of the other tier, else defaults. No stops are
    assumed (a stopped writer saves its scoring calls). A1: the cache-only dry run found that R2 recovers no
    new direct-reading draft (both batches of 155600 and 168600 were stopped in round 2; 152700 and 114500 are
    unchanged), so its rescoring is read from the cache: 0 new calls expected. Tier-B entries the draw has not
    named yet are projected like the mean of the named ones (`extra_b` adds named rows).
    """
    root = root or Path.cwd()
    run_dir = run_dir_of(name)
    sizes = _entry_sizes(root)
    missing_b = sizes.pop("_tier_b_missing")["n"]
    for row in extra_b or []:
        sizes[row["mim"]] = {"tier": "B", **{k: row[k] for k in ("n_papers", "chars", "paragraphs")}}
        missing_b = max(0, missing_b - 1)
    data = collect(run_dir) if (run_dir / "entries.json").exists() else {"usage": {}, "info": {}}
    pilot = {m: u for m, u in data["usage"].items() if sizes.get(m, {}).get("tier") in ("A", "B")}
    keys = ("gen_extra", "gen_usd_ratio", "score_calls_per_para", "score_usd_per_call", "setup_calls_per_para",
            "setup_usd_per_call")
    rates: dict[tuple[str, str], dict[str, list[float]]] = {}
    for m, u in pilot.items():
        sz = sizes[m]
        para = max(1, sz["paragraphs"])
        for arm, steps in u.items():
            r = rates.setdefault((sz["tier"], arm), {k: [] for k in keys})
            if arm == "_setup":
                f = steps.get("freeze") or {}
                if f.get("new_calls"):
                    r["setup_calls_per_para"].append(f["new_calls"] / para)
                    r["setup_usd_per_call"].append(f["list_price_usd"] / f["new_calls"])
                continue
            g, sc = steps.get("generate") or {}, steps.get("score") or {}
            if g.get("new_calls"):
                r["gen_extra"].append(g["new_calls"] - _method_calls(arm, sz))
                r["gen_usd_ratio"].append(g["list_price_usd"] / _method_usd(arm, sz, ROUND2_RATES))
            if sc.get("new_calls"):
                r["score_calls_per_para"].append(sc["new_calls"] / para)
                r["score_usd_per_call"].append(sc["list_price_usd"] / sc["new_calls"])

    def rate(tier: str, arm: str, key: str, default: float) -> float:
        for t in (tier, "B" if tier == "A" else "A"):
            xs = (rates.get((t, arm)) or {}).get(key) or []
            if xs:
                return sum(xs) / len(xs)
        return default

    rows = []
    b_named = [s for s in sizes.values() if s["tier"] == "B"]
    if missing_b and b_named:
        mean_b = {k: round(sum(s[k] for s in b_named) / len(b_named)) for k in ("n_papers", "chars", "paragraphs")}
        for i in range(missing_b):
            sizes[f"B-unnamed-{i + 1}"] = {"tier": "B", **mean_b}
    for m, sz in sizes.items():
        tier = sz["tier"]
        if tier == "A1":
            rows.append({"tier": tier, "mim": m, "arm": "all", "calls": 0.0, "usd": 0.0})
            continue
        calls = sz["paragraphs"] * rate(tier, "_setup", "setup_calls_per_para", 2.0)
        rows.append({"tier": tier, "mim": m, "arm": "setup", "calls": calls,
                     "usd": calls * rate(tier, "_setup", "setup_usd_per_call", 0.027)})
        for arm in TIER_ARMS[tier]:
            gen_calls = _method_calls(arm, sz) + max(0.0, rate(tier, arm, "gen_extra", 1.0))
            gen_usd = _method_usd(arm, sz, ROUND2_RATES) * rate(tier, arm, "gen_usd_ratio", 1.0)
            score_calls = max(1.0, sz["paragraphs"] * rate(tier, arm, "score_calls_per_para", 1.0))
            score_usd = score_calls * rate(tier, arm, "score_usd_per_call", 0.027)
            rows.append({"tier": tier, "mim": m, "arm": arm, "calls": gen_calls + score_calls,
                         "gen_calls": gen_calls, "score_calls": score_calls, "usd": gen_usd + score_usd})
    by: dict[str, dict[str, float]] = {}
    for r in rows:
        c = by.setdefault(f"{r['tier']}/{r['arm']}", {"entries": 0, "calls": 0.0, "usd": 0.0})
        c["entries"] += 1
        c["calls"] += r["calls"]
        c["usd"] += r["usd"]
    for c in by.values():
        c["calls"], c["usd"] = round(c["calls"]), round(c["usd"], 2)
    tiers = {t: {"calls": sum(v["calls"] for k, v in by.items() if k.startswith(t + "/")),
                 "usd": round(sum(v["usd"] for k, v in by.items() if k.startswith(t + "/")), 2)} for t in TIERS}
    total = sum(t["calls"] for t in tiers.values())
    used = Ledger(run_dir / LEDGER).used() if (run_dir / LEDGER).exists() else 0
    return {"by_tier_arm": by, "tiers": tiers, "total_calls": total,
            "total_usd": round(sum(t["usd"] for t in tiers.values()), 2), "cap": CALL_CAP,
            "share_of_cap": round(total / CALL_CAP, 3), "ledger_used": used, "tier_b_unnamed": missing_b,
            "pilot_entries": sorted(pilot),
            "pilot_rates": {f"{t}/{a}": {k: round(sum(v) / len(v), 4) for k, v in r.items() if v}
                            for (t, a), r in rates.items()},
            "round2_rates": ROUND2_RATES}


def _method_calls(arm: str, s: dict[str, Any]) -> int:
    """Writer and extraction calls the arm's method makes for an entry of this size (no stops)."""
    if arm == "direct":
        k = _batches(s["chars"], 600_000)
        return k + (1 if k > 1 else 0)
    if arm == "direct_b150":
        k = _batches(s["chars"], 150_000)
        return k + (1 if k > 1 else 0)
    if arm == "agent":
        return 1
    return s["n_papers"] + ROUND2_RATES["extract_overhead_calls"] - 1     # kg, cohort: + the writer counted below


def _method_usd(arm: str, s: dict[str, Any], R: dict[str, Any]) -> float:
    a, b = R["direct_prompt_usd"]
    if arm in ("direct", "direct_b150"):
        unit = 600_000 if arm == "direct" else 150_000
        k = _batches(s["chars"], unit)
        per = s["chars"] / k
        return k * (a + b * per) + (R["merge_usd"] if k > 1 else 0.0)
    if arm == "agent":
        a, b = R["agent_usd"]
        return a + b * s["chars"]
    a, b = R["extract_call_usd"]
    return (s["n_papers"] + R["extract_overhead_calls"]) * (a + b * s["chars"])


# --------------------------------------------------------------------------- #
# Command line
# --------------------------------------------------------------------------- #


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m aiomim.manyrefs", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("setup", "run"):
        p = sub.add_parser(cmd)
        p.add_argument("--tiers", default=",".join(TIERS))
        p.add_argument("--entries", default="")
        p.add_argument("--jobs", type=int, default=1)
        if cmd == "run":
            p.add_argument("--arms", default="")
            p.add_argument("--limit", type=int, default=None)
    sub.add_parser("summarise")
    sub.add_parser("project", help="calls and list price of the whole study, from the pilot and round 2")
    rp = sub.add_parser("report")
    rp.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    if args.cmd in ("setup", "run"):
        tiers = [t.strip() for t in args.tiers.split(",") if t.strip()]
        mims = [m.strip() for m in args.entries.split(",") if m.strip()] or None
        if args.cmd == "setup":
            out = setup(tiers=tiers, mims=mims, jobs=args.jobs)
        else:
            arms = [a.strip() for a in args.arms.split(",") if a.strip()] or None
            out = run(tiers=tiers, mims=mims, arms=arms, jobs=args.jobs, limit=args.limit)
        print(json.dumps(out, indent=1, default=str)[:20000])
    elif args.cmd == "summarise":
        r = summarise()
        print((run_dir_of() / "summary.md").read_text())
        print(r.get("status_note") or "complete")
    elif args.cmd == "project":
        print(json.dumps(project(), indent=1))
    else:
        report(out_dir=Path(args.out) if args.out else None)
        print(str(Path.cwd() / "results" / RUN / f"{RUN}.md"))


if __name__ == "__main__":
    main()
