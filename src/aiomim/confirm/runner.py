"""Study C's runner: the reference frozen before any draft, the seven arms, the audit without repair, the scores.

freeze  For every drawn entry, before any draft (PROTOCOL.md, section 5): the reference as `pipeline.run_entry`
        builds it (`manyrefs.build_reference`: gold, seed with the gene withheld, the cited papers resolved with
        the project's open-access rules); each in-scope paragraph split once into its fixed fact list
        (`facts.frozen_facts`); each fact judged stated or not in the text supplied for its paper
        (`facts.availability`, the paper text cut as `gaps.per_paper_chars` cuts it, as `gaps --frozen` and
        Study L's setup do); and the entry's subsets (section 2): full-text entry (a cited paper readable in full),
        hidden-text entry (a paper readable in full that an in-scope paragraph is about). `frozen.json` records the
        keys, counts and hashes and is never rewritten; `studies/confirmatory/frozen_hashes.tsv` carries the
        per-entry SHA-256s (never the wording). Freeze runs only before the first draft; an entry it could not
        freeze by then is missing, not replaced, and logged as a deviation when the run starts (section 7).
run     The arms of section 4, in its order within an entry (direct, hidden, recommended, agent, kg_matched,
        cohort_matched, closedbook; `recommended` on full-text entries, `hidden` on hidden-text entries), the
        entries in the order `random.Random(20261127).shuffle(sorted by MIM number)`. Per arm:
          generate  the strategy once (`strategies.run_strategy`; `hidden` is `secondhand.check_entry`'s abstract
                    arm: direct reading with every full-text paper's full text removed), then the claim-level audit
                    (`verify.verify_entry`) with no repair, as `directplus.generate_and_audit` audits its sample;
          score     the frozen lists (a list missing from the store, or changed since `frozen.json`, is an error)
                    marked against the draft text citing each paper (`facts.eval_gold_text_frozen`), and the rest
                    of `directplus.score` (references, genes, inheritance, synopsis, variants, faithfulness).
The guard (section 10). The draw, the freeze and the run refuse to start when the tag is missing or a file under
src/aiomim/ or studies/confirmatory/ differs from it (frozen_hashes.tsv aside). Only the run may start anyway, with
`--deviation "<reason>"`, which appends the reason, the time and the `git diff --stat` to
results/confirmatory/deviations.md. The run also requires frozen_hashes.tsv committed.
Errors (section 7). A step that fails with an error (not a stop) is tried again by the next run; failed in two runs it
is final, the arm counts as not run for the entry, and it is logged as a deviation.
Stops (sections 3 and 7). A reply stopped by the safety filter is recorded and never retried, reworded or obtained
another way (`llm.LLM` caches the stop; `StudyLLM` blocks the scorer's reworded retry). A stopped per-paper call drops
its paper (the draft is incomplete); a stopped writer leaves no draft; `recommended` keeps its checklist draft when
its revision is stopped.
The cap (section 9). Every new model call, freezing included, takes a slot in `runs/confirmatory/ledger.json` before
it is made; past `CALL_CAP` (12,000) a call is refused (`CapReached`), the step it belongs to is not saved, and the
run stops. A rerun continues where it stopped (a step whose file exists is skipped; the calls already made are read
from the cache at no cost); at the cap it makes no call.
"""

from __future__ import annotations

import hashlib
import json
import logging
import random
import re
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Iterable

from . import (ARMS, CALL_CAP, EVALSET_FILE, FROZEN_HASHES_FILE, ORDER_SEED, PROMPT_HASHES_FILE, RUN, arms_for)
from ..config import DEFAULT_EFFORT, DEFAULT_MODEL, STAGES, get_settings
from ..llm import LLM, LLMLimitReached, LLMRefusal

log = logging.getLogger("aiomim.confirm")

LEDGER = "ledger.json"
STEPS = ("generate", "score")          # generate includes the audit (no repair)
SETUP = "setup"
FINAL = ("complete", "incomplete", "no_draft")      # a final result: a draft, or a recorded stop
NOT_RUN_FINAL = "not_run_final"                     # a step that failed in MAX_ATTEMPTS runs: counts as not run
MAX_ATTEMPTS = 2

_lock = threading.Lock()


# --------------------------------------------------------------------------- #
# Files
# --------------------------------------------------------------------------- #


def _read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path: Path, data: Any) -> None:
    from ..pipeline import _write as write
    write(path, data)


def _sha(data: Any) -> str:
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def run_dir_of(name: str = RUN) -> Path:
    return get_settings().runs / name


def _progress(run_dir: Path, **row: Any) -> None:
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), **row}
    with _lock:
        run_dir.mkdir(parents=True, exist_ok=True)
        with (run_dir / "progress.log").open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def tsv_mims(path: Path) -> list[str]:
    """The first column of an evaluation set's data rows, in file order."""
    out: list[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            continue
        token = line.split("\t")[0].strip()
        if token.isdigit() and token not in out:
            out.append(token)
    return out


def run_order(mims: Iterable[str], seed: int = ORDER_SEED) -> list[str]:
    """The entries in the protocol's random order: sorted by MIM number, then `random.Random(seed).shuffle`."""
    order = sorted(set(mims), key=int)
    random.Random(seed).shuffle(order)
    return order


# --------------------------------------------------------------------------- #
# Settings
# --------------------------------------------------------------------------- #


def check_settings(settings=None) -> dict[str, Any]:
    """Every stage at the default model and effort (section 3), no replicate salt, direct reading's batches as
    designed (600,000 characters)."""
    from ..gaps import DIRECT_TOTAL_CHARS as GAPS_TOTAL
    from ..strategies import direct
    from ..synthesize import DIRECT_TOTAL_CHARS

    settings = settings or get_settings()
    got = {s: {"model": settings.model_for(s), "effort": settings.effort_for(s)} for s in STAGES}
    wrong = {s: v for s, v in got.items() if v != {"model": DEFAULT_MODEL, "effort": DEFAULT_EFFORT[s]}}
    batching = {"direct_batch_chars": direct.BATCH_CHARS, "direct_threshold_chars": DIRECT_TOTAL_CHARS,
                "per_paper_budget_chars": GAPS_TOTAL}
    designed = {"direct_batch_chars": 600_000, "direct_threshold_chars": 600_000, "per_paper_budget_chars": 600_000}
    if wrong or settings.replicate or batching != designed:
        raise RuntimeError(f"settings differ from the protocol: stages {wrong}, replicate {settings.replicate!r}, "
                           f"batching {batching} (designed {designed})")
    return {"stages": got, "batching": batching}


def _note_settings(root: Path, run_dir: Path, step: str) -> dict[str, Any]:
    """runs/confirmatory/settings.json: the checked settings (fixed at the first step) and every CLI version seen."""
    from .hashes import cli_version, read as read_hashes

    checked = check_settings()
    path = run_dir / "settings.json"
    version = cli_version()
    with _lock:
        if path.exists():
            data = _read(path)
            if data["checked"] != checked:
                raise RuntimeError(f"settings differ from {path}")
        else:
            registered = None
            if (Path(root) / PROMPT_HASHES_FILE).exists():
                registered = read_hashes(root)[0].get("claude_cli_version")
            data = {"checked": checked, "call_cap": CALL_CAP, "registered_cli_version": registered,
                    "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "cli_versions": []}
        new = not any(v["version"] == version for v in data["cli_versions"])
        if new:
            data["cli_versions"].append({"version": version, "first_seen": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                         "step": step})
        _write(path, data)
    if new and data.get("registered_cli_version") and version != data["registered_cli_version"]:
        from .guard import log_deviation
        log_deviation(root, "Claude Code CLI version differs from the registered one",
                      f"Registered (section 11, prompt_hashes.tsv): {data['registered_cli_version']}. "
                      f"First seen at `{step}`: {version}.")
    return data


# --------------------------------------------------------------------------- #
# The ledger and the cap
# --------------------------------------------------------------------------- #


class CapReached(LLMLimitReached):
    """The study's cap of new calls is reached. A subclass of the usage limit, so every layer that lets the usage
    limit through (`LLM.call`, `LLM.map`, `direct.draft_batched`, `completeness_pass`) lets this through too."""


_FIELDS = ("calls", "cost_usd", "input_tokens", "output_tokens", "safety_stops", "refusals", "errors", "limit_hits")


def _blank() -> dict[str, Any]:
    return {**{k: 0 for k in _FIELDS}, "cost_usd": 0.0}


class Ledger:
    """Every new model call of the study in one file, shared by threads and processes (`fcntl` lock).

    A call takes its slot before it is made, so the cap counts calls made, failed or not; once `cap` slots are
    taken every request is refused. Totals, and the same by cell (an arm, or "setup") and step.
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
    """One cell's and step's view of the ledger around the real backend. `cut` remembers a call refused by the cap
    or met by the usage limit: the step is then not saved, even where the code it ran swallowed the error."""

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


_RETRY_NOTE = re.compile(r"\n\nYour verdicts must cover every fact number from 1 to \d+, each number exactly "
                         r"once, and no other numbers\.$")


class StudyLLM(LLM):
    """`llm.LLM` that never sends the scorer's reworded retry (`facts.map_covering`) of a reply the safety filter
    stopped: such a request raises `LLMRefusal` unsent and its facts stay unjudged (as Study L's runner)."""

    def __init__(self, settings=None):
        super().__init__(settings)
        self.blocked_retries = 0

    def call(self, stage, system, prompt, output, **kw):
        from ..llm import cache_key, schema_for

        m = _RETRY_NOTE.search(prompt)
        if m:
            key = cache_key(self.settings.model_for(stage), self.settings.effort_for(stage), system,
                            prompt[:m.start()], schema_for(output), replicate=self.settings.replicate)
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
            from ..llm import ClaudeCode
            _inner_backend = ClaudeCode(get_settings())
        return _inner_backend


def study_llm(run_dir: Path, cell: str, step: str, inner=None) -> StudyLLM:
    """A model wrapper whose new calls go through the study's ledger and cap."""
    llm = StudyLLM(get_settings())
    llm.backend = LedgerBackend(inner or _inner(), Ledger(run_dir / LEDGER), cell, step)
    llm.usage.phase = step
    return llm


def cache_only_llm(step: str) -> LLM:
    """A model wrapper that only reads the cache; every miss is counted and fails."""
    from ..secondhand import CacheOnly
    llm = LLM(get_settings())
    llm.backend = CacheOnly()
    llm.usage.phase = step
    return llm


def _usage(llm, started: float, **extra: Any) -> dict[str, Any]:
    summary = llm.usage.summary()
    by_stage = {k: {kk: v[kk] for kk in ("calls", "cached", "list_price_usd", "full_list_price_usd",
                                         "seconds", "full_seconds")}
                for k, v in summary.items() if k != "total"}
    return {**summary["total"], "new_calls": summary["total"]["calls"] - summary["total"]["cached"],
            "wall_seconds": round(time.time() - started, 1), "by_stage": by_stage,
            "safety_stops": getattr(llm, "safety_stops", 0), "blocked_retries": getattr(llm, "blocked_retries", 0),
            **extra}


# --------------------------------------------------------------------------- #
# Entries
# --------------------------------------------------------------------------- #


class Entry:
    """One entry's folder: the reference, and its papers read back from the HTTP cache as the reference recorded."""

    def __init__(self, run_dir: Path, mim: str):
        from ..models import GoldEntry, Seed
        self.run_dir, self.mim, self.dir = run_dir, mim, run_dir / mim
        self.seed = Seed.model_validate(_read(self.dir / "seed.json"))
        self.gold = GoldEntry.model_validate(_read(self.dir / "gold.json"))
        self.records = _read(self.dir / "papers.json")
        self._papers = None

    @property
    def papers(self):
        if self._papers is None:
            from ..sources.fulltext import load_papers
            papers = load_papers([r["pmid"] for r in self.records], with_fulltext=True)
            recorded = {r["pmid"]: r.get("content_level") for r in self.records}
            wrong = {p.pmid: (p.content_level, recorded.get(p.pmid)) for p in papers
                     if p.content_level != recorded.get(p.pmid)}
            if wrong or len(papers) != len(self.records):
                raise RuntimeError(f"[{self.mim}] papers do not read as the reference recorded them: {wrong}")
            self._papers = papers
        return self._papers

    def frozen(self) -> dict[str, Any]:
        return _read(self.dir / "frozen.json")

    def usage(self) -> dict[str, Any]:
        path = self.dir / "usage.json"
        return _read(path) if path.exists() else {"arms": {}}

    def save_usage(self, arm: str, step: str, block: dict[str, Any]) -> None:
        with _lock:
            data = self.usage()
            data.setdefault("arms", {}).setdefault(arm, {})[step] = block
            _write(self.dir / "usage.json", data)


def write_entries(root: Path, run_dir: Path) -> dict[str, Any]:
    """runs/confirmatory/entries.json from evalsets/confirmatory100.tsv (with the file's hash); never changed."""
    path = Path(root) / EVALSET_FILE
    if not path.exists():
        raise FileNotFoundError(f"{EVALSET_FILE} is missing: run the draw first")
    record = {"entries": tsv_mims(path), "evalset": EVALSET_FILE,
              "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    drawn = run_dir / "draw.json"
    if not drawn.exists() or [r["mim"] for r in _read(drawn)["selected"]] != record["entries"]:
        raise RuntimeError(f"{EVALSET_FILE} is not the record of the draw (runs/confirmatory/draw.json): "
                           "the entries come from `python -m aiomim.confirm draw` only")
    target = run_dir / "entries.json"
    if target.exists():
        old = _read(target)
        if old["entries"] != record["entries"]:
            raise RuntimeError(f"{target} holds other entries than {EVALSET_FILE}; not overwritten")
        return old
    _write(target, record)
    return record


def entries_of(run_dir: Path) -> list[str]:
    return _read(run_dir / "entries.json")["entries"]


def subsets_of(paper_records: list[dict[str, Any]], paragraphs) -> dict[str, Any]:
    """Section 2's subsets from the resolved papers: full-text entry (a cited paper readable in full) and
    hidden-text entry (a paper readable in full that an in-scope paragraph is about). The hidden arm hides every
    full-text paper; H1's facts are those of the in-scope paragraphs about one of them."""
    levels: dict[str, int] = {}
    for r in paper_records:
        levels[r.get("content_level") or "not_retrieved"] = levels.get(r.get("content_level") or "not_retrieved", 0) + 1
    fulltext = sorted({r["pmid"] for r in paper_records if r.get("content_level") == "fulltext"}, key=int)
    about = [i for i, p in enumerate(paragraphs) if set(p.pmids) & set(fulltext)]
    return {"n_papers": len(paper_records), "levels": levels, "fulltext_pmids": fulltext,
            "full_text": bool(fulltext), "hidden_text": bool(about),
            "hidden_pmids": fulltext if about else [], "paragraphs_about_hidden": about}


# --------------------------------------------------------------------------- #
# Freeze
# --------------------------------------------------------------------------- #


def _split_stopped(llm, text: str) -> bool:
    """Whether the frozen-list split of a paragraph is a cached stop (so it is never asked again)."""
    from ..facts import SPLIT_SYSTEM, XSplit, _split_prompt
    from ..llm import cache_key, schema_for

    key = cache_key(llm.settings.model_for("judge"), llm.settings.effort_for("judge"), SPLIT_SYSTEM,
                    _split_prompt(text), schema_for(XSplit), replicate=llm.settings.replicate)
    hit = llm.cache.get_json(key)
    return bool(hit and (hit.get("meta") or {}).get("safety_stops"))


def build_reference(run_dir: Path, mim: str) -> dict[str, Any]:
    """The reference as `pipeline.run_entry` builds it (as Study L's `manyrefs.build_reference`): the gold entry
    (`gold.build_gold`), the seed with the causal gene withheld (`gold.seed_from_gold`), and the cited papers with
    open full text where the project's access rules find it (`retrieve.retrieve_oracle`). Kept once built."""
    out = run_dir / mim
    if all((out / f).exists() for f in ("gold.json", "seed.json", "papers.json")):
        return {"mim": mim, "built": False}
    from ..gold import build_gold, seed_from_gold
    from ..pipeline import _paper_record
    from ..retrieve import retrieve_oracle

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
    levels: dict[str, int] = {}
    for p in papers:
        levels[p.content_level] = levels.get(p.content_level, 0) + 1
    return {"mim": mim, "built": True, "papers": len(papers), "levels": levels,
            "chars": sum(len(p.source_text()) for p in papers)}


def freeze_entry(run_dir: Path, mim: str, inner=None) -> dict[str, Any]:
    """The frozen fact lists, the "stated" judgements and the subsets of one entry, before any draft.

    Writes gold_facts.json (with availability) and then frozen.json. A split or judgement that failed with an error
    (not a stop) leaves frozen.json unwritten, so freeze can be run again; a stopped one is final and recorded.
    """
    from ..facts import FactStore, availability, frozen_facts, write_gold_facts
    from ..gaps import paper_source, per_paper_chars

    e = Entry(run_dir, mim)
    marker = e.dir / "frozen.json"
    if marker.exists():
        return _read(marker)
    if any(e.dir.glob("entry.*.json")):
        raise RuntimeError(f"[{mim}] a draft exists before the fact lists were frozen")
    started = time.time()
    llm = study_llm(run_dir, SETUP, "freeze", inner)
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
    subsets = subsets_of(e.records, paragraphs)
    about = set(subsets["paragraphs_about_hidden"])
    record = {
        "mim": mim, "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "paragraphs": [{"key": r["key"] if r else None, "pmids": list(p.pmids),
                        "n_facts": len(r["facts"]) if r else None,
                        "list_sha256": _sha(r["facts"]) if r else None} for p, r in zip(paragraphs, records)],
        "split_stopped": len(stopped), "per_paper_chars": cap,
        "availability": [{"key": a["key"], "source_key": a["source_key"], "rows_sha256": _sha(a.get("rows")),
                          "error": a.get("error")} for a in avails],
        "availability_stopped": len(avail_stopped), "availability_calls": n_avail_calls,
        "n_facts": sum(len(r["facts"]) for r in records if r),
        "n_facts_about_hidden": sum(len(r["facts"]) for i, r in enumerate(records) if r and i in about),
        "subsets": subsets,
        "hashes": {
            "papers_sha256": _sha([[r["pmid"], r.get("content_level"), r.get("n_chars")] for r in e.records]),
            "fact_lists_sha256": _sha([r["facts"] if r else None for r in records]),
            "availability_sha256": _sha([[a["key"], a["source_key"], a.get("rows")] for a in avails]),
        },
    }
    e.save_usage("_setup", "freeze", _usage(llm, started))
    _write(marker, record)
    return record


FROZEN_COLUMNS = ("mim", "stratum", "n_papers", "n_fulltext", "full_text", "hidden_text", "n_paragraphs",
                  "n_paragraphs_with_list", "n_facts", "n_facts_about_hidden", "split_stopped",
                  "availability_stopped", "papers_sha256", "fact_lists_sha256", "availability_sha256")


def frozen_rows(run_dir: Path, mims: list[str]) -> list[dict[str, Any]]:
    from ..evalset import stratum_of

    rows = []
    for mim in mims:
        fr = _read(run_dir / mim / "frozen.json")
        s = fr["subsets"]
        rows.append({
            "mim": mim, "stratum": stratum_of(mim), "n_papers": s["n_papers"], "n_fulltext": len(s["fulltext_pmids"]),
            "full_text": "yes" if s["full_text"] else "no", "hidden_text": "yes" if s["hidden_text"] else "no",
            "n_paragraphs": len(fr["paragraphs"]),
            "n_paragraphs_with_list": sum(1 for p in fr["paragraphs"] if p["key"] and p["n_facts"] is not None),
            "n_facts": fr["n_facts"], "n_facts_about_hidden": fr["n_facts_about_hidden"],
            "split_stopped": fr["split_stopped"], "availability_stopped": fr["availability_stopped"],
            **fr["hashes"],
        })
    return rows


def frozen_hashes_text(run_dir: Path, mims: list[str], evalset_sha: str) -> str:
    """frozen_hashes.tsv: a row per frozen entry (in file order); the drawn entries not frozen named in the header."""
    frozen = [m for m in mims if (run_dir / m / "frozen.json").exists()]
    missing = [m for m in mims if m not in set(frozen)]
    rows = frozen_rows(run_dir, frozen)
    header = [
        "Study C (studies/confirmatory/PROTOCOL.md, section 5): per-entry SHA-256 of the reference fixed before any "
        "draft. Written by `python -m aiomim.confirm freeze`; the wording stays in runs/ and data/ (not tracked).",
        f"Entries: {len(rows)} frozen of {len(mims)} drawn, {EVALSET_FILE} (SHA-256 {evalset_sha}), in file order.",
        "Not frozen (missing, not replaced; section 7): " + (" ".join(missing) if missing else "none") + ".",
        "papers_sha256: [pmid, content level, characters] of each resolved paper; fact_lists_sha256: the stored fact "
        "list of each in-scope paragraph, in order (null where the split was stopped); availability_sha256: [paragraph "
        "key, source key, verdict rows] of each 'stated' judgement. Each is sha256(json.dumps(x, sort_keys=True, "
        "ensure_ascii=False)) as runs/confirmatory/<mim>/frozen.json records it.",
        "full_text: a cited paper readable in full; hidden_text: a paper readable in full that an in-scope "
        "paragraph is about (section 2). Totals: "
        f"{sum(r['full_text'] == 'yes' for r in rows)} full-text entries, "
        f"{sum(r['hidden_text'] == 'yes' for r in rows)} hidden-text entries, {sum(r['n_facts'] for r in rows)} facts.",
    ]
    lines = [f"# {h}" for h in header] + ["\t".join(FROZEN_COLUMNS)]
    lines += ["\t".join(str(r[c]) for c in FROZEN_COLUMNS) for r in rows]
    return "\n".join(lines) + "\n"


RUN_STARTED = "run_started.json"


def generation_started(run_dir: Path, mims: Iterable[str]) -> list[str]:
    """Entries with a draft (or the record of a stopped writer) of any arm; ["(run started)"] once `run` has passed
    its checks, even before a draft exists."""
    drafted = [m for m in mims if any((run_dir / m).glob("entry.*.json"))]
    return drafted or (["(run started)"] if (run_dir / RUN_STARTED).exists() else [])


def freeze(root: Path, mims: list[str] | None = None, jobs: int = 1, inner=None) -> dict[str, Any]:
    """Build and freeze every drawn entry (or `mims`), then write frozen_hashes.tsv.

    Refused (`guard.Refused`) when the tag is missing or a file under src/aiomim/ or studies/confirmatory/ other than
    frozen_hashes.tsv differs from it. Only before the first run: once any draft exists the reference is fixed and freeze refuses. An entry that
    fails (an error; a stop is final and recorded in its lists) keeps `failed.freeze.json` and may be frozen by a
    later freeze; an entry still not frozen when generation starts is missing (a deviation, not replaced).
    """
    from .guard import check as check_tree

    root = Path(root)
    check_tree(root)              # the same guard as the draw and the run (section 10); no deviation is possible
    run_dir = run_dir_of()
    run_dir.mkdir(parents=True, exist_ok=True)
    record = write_entries(root, run_dir)
    every = record["entries"]
    started_on = generation_started(run_dir, every)
    if started_on:
        raise RuntimeError(f"generation has started ({', '.join(started_on[:5])}): the reference is fixed and no "
                           "entry is frozen once the run has started")
    _note_settings(root, run_dir, "freeze")
    todo = [m for m in every if not mims or m in mims]
    out: dict[str, Any] = {"done": {}, "failed": {}, "stopped": None}

    def one(mim):
        ref = build_reference(run_dir, mim)
        fr = freeze_entry(run_dir, mim, inner)
        return {"reference": ref, "n_facts": fr["n_facts"], "split_stopped": fr["split_stopped"],
                "availability_stopped": fr["availability_stopped"], "full_text": fr["subsets"]["full_text"],
                "hidden_text": fr["subsets"]["hidden_text"]}

    limit_hit: LLMLimitReached | None = None
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {pool.submit(one, m): m for m in todo}
        for f in as_completed(futures):
            mim = futures[f]
            failed = run_dir / mim / "failed.freeze.json"
            try:
                out["done"][mim] = f.result()
                if failed.exists():
                    failed.unlink()
                _progress(run_dir, mim=mim, step="freeze", result=out["done"][mim])
            except LLMLimitReached as exc:
                limit_hit = limit_hit or exc
                out["stopped"] = f"{type(exc).__name__}: {exc}"
                _progress(run_dir, mim=mim, step="freeze", stopped=out["stopped"][:300])
                for g in futures:
                    g.cancel()
            except Exception as exc:  # noqa: BLE001 - one entry must not stop the others
                log.exception("[%s] freeze failed", mim)
                out["failed"][mim] = f"{type(exc).__name__}: {exc}"
                prev = _read(failed) if failed.exists() else {}
                _write(failed, {"step": "freeze", "error": out["failed"][mim][:1000],
                                "attempts": int(prev.get("attempts", 0)) + 1,
                                "traceback": traceback.format_exc()[-4000:], "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
                _progress(run_dir, mim=mim, step="freeze", error=out["failed"][mim][:400])
    out["not_frozen"] = [m for m in every if not (run_dir / m / "frozen.json").exists()]
    text = frozen_hashes_text(run_dir, every, record["sha256"])
    path = root / FROZEN_HASHES_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    out["frozen_hashes"] = {"path": FROZEN_HASHES_FILE, "sha256": hashlib.sha256(text.encode()).hexdigest()}
    out["ledger"] = {k: v for k, v in Ledger(run_dir / LEDGER).read().items() if k != "by_cell"}
    if limit_hit is not None and not isinstance(limit_hit, CapReached):
        raise limit_hit
    return out


# --------------------------------------------------------------------------- #
# Generation (with the audit, no repair) and scoring
# --------------------------------------------------------------------------- #


def _content_levels(papers) -> dict[str, int]:
    out: dict[str, int] = {}
    for p in papers:
        out[p.content_level] = out.get(p.content_level, 0) + 1
    return out


def blind(papers, hidden: Iterable[str]):
    """The papers with the full text of each hidden paper removed: its abstract (or title) only, as
    `secondhand.check_entry` gives the abstract arm."""
    hidden = set(hidden)
    return [p.model_copy(update={"fulltext": None, "fulltext_source": None}) if p.pmid in hidden else p
            for p in papers]


def _save_draft(e: Entry, arm: str, entry) -> None:
    from ..render import entry_markdown
    _write(e.dir / f"entry.{arm}.json", entry.model_dump())
    _write(e.dir / f"entry.{arm}.md", entry_markdown(entry) if not entry.meta.get("stopped")
           else f"# {e.seed.title}\n\nNo entry was written: {entry.meta['stopped']}.\n")


def arm_papers(e: Entry, arm: str, info: dict[str, Any]):
    """The papers an arm is given: the entry's, or (hidden) with every full-text paper as its abstract only."""
    return blind(e.papers, info["hidden_pmids"]) if arm == "hidden" else e.papers


def write_draft(arm: str, seed, papers, llm, out_dir: Path):
    """The arm's draft. `hidden` is direct reading (`strategies.direct.run`) on the blinded papers."""
    from ..strategies import run_strategy

    if arm == "hidden":
        entry = run_strategy("direct", seed, papers, llm, out_dir)
        entry.meta["strategy"] = "hidden"
        return entry
    return run_strategy(arm, seed, papers, llm, out_dir)


def _finish_audit_meta(entry) -> None:
    from ..directplus import _finish_audit_meta as finish
    finish(entry)


def generate(e: Entry, arm: str, inner=None) -> None:
    """One arm once with the study's model, then the claim-level audit without repair. A stopped writer leaves no
    draft (and no audit); nothing is saved if a call was refused by the cap or met the usage limit."""
    from ..models import GeneratedEntry
    from ..strategies import after_audit, audit_papers
    from ..verify import verify_entry

    if not (e.dir / "frozen.json").exists():
        raise RuntimeError(f"[{e.mim}] the fact lists are not frozen: run freeze first")
    info = e.frozen()["subsets"]
    if arm not in arms_for(info):
        raise ValueError(f"[{e.mim}] {arm} does not run on this entry")
    started = time.time()
    llm = study_llm(e.run_dir, arm, "generate", inner)
    papers = arm_papers(e, arm, info)
    try:
        entry = write_draft(arm, e.seed, papers, llm, e.dir)
    except LLMRefusal as exc:
        llm.backend.check()
        log.warning("[%s] %s: no entry written: %s", e.mim, arm, exc)
        entry = GeneratedEntry(mim=e.seed.mim, entry_type=e.seed.entry_type, title=e.seed.title,
                               meta={"strategy": arm, "stopped": str(exc)})
    llm.backend.check()
    gen = _usage(llm, started)
    entry.meta["papers_by_content_level"] = _content_levels(papers)
    if arm == "hidden":
        entry.meta["hidden"] = {"condition": "abstract only", "hidden_papers": list(info["hidden_pmids"]),
                                "rule": "secondhand.check_entry's abstract arm: full text removed, abstract kept"}
    audit = None
    if not entry.meta.get("stopped"):
        t_audit = time.time()
        llm_a = study_llm(e.run_dir, arm, "audit", inner)
        hook = "direct" if arm == "hidden" else arm
        read = audit_papers(hook, papers, e.dir)
        verify_entry(entry, {p.pmid: p for p in read}, llm_a)
        llm_a.backend.check()
        after_audit(hook, entry, read, e.dir)
        _finish_audit_meta(entry)
        audit = _usage(llm_a, t_audit)
    else:
        entry.meta["audit"] = "not run (no draft)"
    _save_draft(e, arm, entry)
    e.save_usage(arm, "generate", gen)
    if audit is not None:
        e.save_usage(arm, "audit", audit)


def score(e: Entry, arm: str, inner=None) -> None:
    """The frozen fact lists marked against the draft text citing each paper, with the rest of `directplus.score`."""
    from collections import defaultdict

    from ..evaluate import (eval_faithfulness, eval_genes, eval_inheritance, eval_references, eval_synopsis,
                            eval_variants)
    from ..facts import FactStore, eval_gold_text_frozen, frozen_facts
    from ..models import GeneratedEntry

    started = time.time()
    entry = GeneratedEntry.model_validate(_read(e.dir / f"entry.{arm}.json"))
    stopped = entry.meta.get("stopped")
    # An empty draft needs no judge: every fact is absent without a call. Cache only, so nothing is spent by mistake.
    llm = cache_only_llm("score") if stopped else study_llm(e.run_dir, arm, "score", inner)
    gold = e.gold
    levels = {r["pmid"]: r.get("content_level", "not_retrieved") for r in e.records}
    access: dict[str, int] = defaultdict(int)
    for pmid in gold.cited_pmids:
        access[levels.get(pmid, "not_retrieved")] += 1
    records = frozen_facts(gold.scoped_paragraphs, llm, FactStore(), split_missing=False) \
        if gold.scoped_paragraphs else []
    marker = e.frozen()
    if [r["key"] if r else None for r in records] != [p["key"] for p in marker["paragraphs"]]:
        raise RuntimeError(f"[{e.mim}] the fact lists in the store differ from frozen.json")
    if any(r is not None and _sha(r["facts"]) != p["list_sha256"] for r, p in zip(records, marker["paragraphs"])):
        raise RuntimeError(f"[{e.mim}] a fact list changed after it was frozen")
    evaluation = {
        "mim": gold.mim, "title": gold.title, "strategy": arm, "gold_reference_access": dict(access),
        "references": eval_references(entry, gold, [r["pmid"] for r in e.records]),
        "genes": eval_genes(entry, gold), "inheritance": eval_inheritance(entry, gold),
        "synopsis": eval_synopsis(entry, gold), "variants": eval_variants(entry, gold, llm),
        "faithfulness": eval_faithfulness(entry),
        # levels: how each paper could be read as resolved for the entry (for `hidden` too).
        "gold_text_frozen": eval_gold_text_frozen(entry, gold, levels, llm, records=records),
        "retrieval": "oracle", "audited": not stopped,
        "scoring": "frozen facts; no adaptive gold_text; audit without repair",
    }
    if stopped:
        if llm.backend.misses:
            raise RuntimeError(f"[{e.mim}] {arm}: scoring an empty draft asked for {llm.backend.misses} call(s)")
        evaluation["stopped"] = stopped
    else:
        llm.backend.check()
    _write(e.dir / f"eval.{arm}.json", evaluation)
    e.save_usage(arm, "score", _usage(llm, started))


def run_entry(run_dir: Path, mim: str, inner=None, arms: Iterable[str] | None = None,
              root: Path | None = None) -> dict[str, str]:
    """Every step of every arm of the entry not yet done, in the protocol's arm order.

    A step that fails with an error (not a stop) is recorded in `failed.<arm>.json` with the number of run
    invocations it failed in, and the entry's next arm runs. It is tried again by the next run; after
    `MAX_ATTEMPTS` (2) failed invocations it is final: the arm counts as not run for the entry (section 7), it is
    logged as a deviation, and later runs skip it. The cap and the usage limit stop the entry at once.
    """
    from .guard import log_deviation

    root = Path(root) if root is not None else Path.cwd()
    e = Entry(run_dir, mim)
    info = e.frozen()["subsets"]
    wanted = [a for a in arms_for(info) if arms is None or a in arms]
    done: dict[str, str] = {}

    def final_failure(arm: str) -> bool:
        path = e.dir / f"failed.{arm}.json"
        return path.exists() and bool(_read(path).get("final"))

    if any(not (e.dir / f"eval.{a}.json").exists() and not final_failure(a) for a in wanted):
        _ = e.papers   # read before any arm, so no arm's wall time includes it
    for arm in wanted:
        failed = e.dir / f"failed.{arm}.json"
        if final_failure(arm):
            done[arm] = "not run (failed in two runs)"
            continue
        for step in STEPS:
            target = e.dir / (f"entry.{arm}.json" if step == "generate" else f"eval.{arm}.json")
            if target.exists():
                continue
            if step == "score" and not (e.dir / f"entry.{arm}.json").exists():
                break
            t0 = time.time()
            before = Ledger(run_dir / LEDGER).used()
            try:
                (generate if step == "generate" else score)(e, arm, inner)
            except LLMLimitReached:
                raise
            except Exception as exc:  # noqa: BLE001 - recorded per arm; the entry's other arms still run
                log.exception("[%s] %s %s failed", mim, arm, step)
                prev = _read(failed) if failed.exists() else {}
                attempts = dict(prev.get("attempts") or {})
                attempts[step] = int(attempts.get(step, 0)) + 1
                final = attempts[step] >= MAX_ATTEMPTS
                error = f"{type(exc).__name__}: {exc}"
                _write(failed, {"arm": arm, "step": step, "error": error, "attempts": attempts, "final": final,
                                "traceback": traceback.format_exc()[-4000:],
                                "time": time.strftime("%Y-%m-%dT%H:%M:%S")})
                _progress(run_dir, mim=mim, arm=arm, step=step, error=error[:400], attempt=attempts[step],
                          final=final)
                if final:
                    log_deviation(root, "a step failed in two runs",
                                  f"Entry {mim}, arm `{arm}`, step `{step}` failed with an error in {attempts[step]} "
                                  f"run invocations; the arm counts as not run for this entry (section 7).\n\n"
                                  f"Last error: {error[:500]}")
                done[arm] = "not run (failed in two runs)" if final else "failed"
                break
            if failed.exists():
                failed.unlink()
            _progress(run_dir, mim=mim, arm=arm, step=step, seconds=round(time.time() - t0, 1),
                      ledger_calls_all_threads=Ledger(run_dir / LEDGER).used() - before)
        done.setdefault(arm, "done" if (e.dir / f"eval.{arm}.json").exists() else "not done")
    return done


def check_frozen(root: Path, run_dir: Path, mims: list[str]) -> None:
    """frozen_hashes.tsv committed (equal to HEAD's, nothing staged or changed) and equal to what the entries' frozen
    records give (section 10)."""
    from .guard import check_committed

    path = Path(root) / FROZEN_HASHES_FILE
    if not path.exists():
        raise RuntimeError(f"{FROZEN_HASHES_FILE} is missing: run freeze first")
    check_committed(root, FROZEN_HASHES_FILE)
    sha = _read(run_dir / "entries.json")["sha256"]
    if path.read_text(encoding="utf-8") != frozen_hashes_text(run_dir, mims, sha):
        raise RuntimeError(f"{FROZEN_HASHES_FILE} does not match the entries' frozen.json records")


def _log_missing(root: Path, run_dir: Path, every: list[str]) -> list[str]:
    """Entries drawn but not frozen when generation starts: missing, not replaced; logged once as a deviation."""
    from .guard import log_deviation

    missing = [m for m in every if not (run_dir / m / "frozen.json").exists()]
    marker = run_dir / "missing.json"
    if missing and not marker.exists():
        lines = []
        for m in missing:
            f = run_dir / m / "failed.freeze.json"
            why = _read(f).get("error", "") if f.exists() else "freeze was not run for it"
            lines.append(f"- {m}: {why[:300]}")
        log_deviation(root, "drawn entries missing (reference or fact lists not built)",
                      f"{len(missing)} of {len(every)} drawn entries were not frozen when generation started; they "
                      "are missing and not replaced (section 7).\n\n" + "\n".join(lines))
        _write(marker, {"missing": missing, "logged": time.strftime("%Y-%m-%dT%H:%M:%S")})
    return missing


def run(root: Path, mims: list[str] | None = None, jobs: int = 1, limit: int | None = None,
        inner=None, deviation: str | None = None, command: str | None = None) -> dict[str, Any]:
    """Run (or continue) the study, entries in the protocol's random order.

    Refused (`guard.Refused`) when the tag is missing, or when a file under src/aiomim/ or studies/confirmatory/
    differs from it (other than frozen_hashes.tsv), unless `deviation` gives the reason: it is then logged with the
    difference (`guard.run_deviation`) and the run starts. Checked in any case, whatever the deviation: the prompts
    and schemas against prompt_hashes.tsv, the settings, and frozen_hashes.tsv (committed, and equal to the frozen
    records).
    """
    from . import guard
    from .hashes import check as check_hashes

    root = Path(root)
    run_dir = run_dir_of()
    d = guard.differences(root)
    if d["differ"] and not (deviation and deviation.strip()):
        raise guard.Refused(f"the working tree differs from {d['tag']} under {', '.join(d['guarded'])}: "
                            f"{', '.join(d['differ'][:20])}; start with --deviation \"<reason>\" to run anyway")
    check_settings()
    differ = check_hashes(root)
    if differ:
        raise RuntimeError(f"the prompts or schemas differ from {PROMPT_HASHES_FILE}: {differ[:5]}")
    if not (run_dir / "entries.json").exists():
        raise RuntimeError("run freeze first: runs/confirmatory/entries.json is missing")
    every = entries_of(run_dir)
    check_frozen(root, run_dir, every)
    unknown = sorted(set(mims or []) - set(every))
    if unknown:
        raise ValueError(f"not among the study's entries: {unknown}")
    _note_settings(root, run_dir, "run")
    # every check passed: a declared deviation is logged now, as the run starts
    if deviation and deviation.strip():
        guard.run_deviation(root, deviation, command or "python -m aiomim.confirm run --deviation ...")
    if not (run_dir / RUN_STARTED).exists():
        _write(run_dir / RUN_STARTED, {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "deviation": deviation})
    missing = _log_missing(root, run_dir, every)
    order = [m for m in run_order(every) if m not in set(missing)]
    todo = [m for m in order if not mims or m in mims]
    if limit:
        todo = todo[:limit]
    ledger = Ledger(run_dir / LEDGER)
    out: dict[str, Any] = {"entries": todo, "missing": missing, "results": {}, "failures": {}, "stopped": None}
    if ledger.used() >= ledger.cap:
        out["stopped"] = f"the cap of {ledger.cap} new calls was already reached"
        out["ledger"] = {k: v for k, v in ledger.read().items() if k != "by_cell"}
        return out
    from ..sources.hpo import get_hpo
    get_hpo()
    limit_hit: LLMLimitReached | None = None
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {pool.submit(run_entry, run_dir, m, inner, None, root): m for m in todo}
        for future in as_completed(futures):
            m = futures[future]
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
# Reading the run (numbers and ids only)
# --------------------------------------------------------------------------- #


def dropped_papers(meta: dict[str, Any]) -> list[str]:
    """Every paper a stopped (or failed) per-paper call left out, from whichever record the strategy keeps
    (`papers_failed` in a `meta` record: extraction, cohort, direct_batching, recommended), all of them pooled."""
    out: set[str] = set()
    for value in (meta or {}).values():
        if isinstance(value, dict) and isinstance(value.get("papers_failed"), list):
            out.update(str(p) for p in value["papers_failed"])
    return sorted(out, key=lambda p: (len(p), p))


def _chars(entry: dict[str, Any]) -> int:
    from ..directplus import _chars as chars
    return chars(entry)


def arm_record(d: Path, arm: str) -> dict[str, Any]:
    """One arm's result on one entry: status, judged facts [id, mark, paragraph PMIDs, paragraph access level],
    dropped papers, length, audited claims. No wording."""
    ev, en, failed = d / f"eval.{arm}.json", d / f"entry.{arm}.json", d / f"failed.{arm}.json"
    usage = (_read(d / "usage.json").get("arms", {}) if (d / "usage.json").exists() else {}).get(arm, {})
    stops = {step: int((usage.get(step) or {}).get("safety_stops") or 0) for step in ("generate", "audit", "score")}
    if ev.exists() and en.exists():
        eval_, entry = _read(ev), _read(en)
        meta = entry.get("meta") or {}
        stopped = eval_.get("stopped") or meta.get("stopped")
        if stopped:
            return {"status": "no_draft", "reason": str(stopped)[:300], "facts": [], "dropped": [], "chars": 0,
                    "claims": 0, "supported": 0, "stops": stops}
        frozen = eval_.get("gold_text_frozen") or {}
        facts, unjudged = [], 0
        for para in frozen.get("paragraphs") or []:
            for f in para.get("facts") or []:
                if f.get("status") == "unjudged":
                    unjudged += 1
                    continue
                facts.append([f["id"], f["status"], [str(p) for p in para.get("pmids") or []],
                              para.get("content_level", "not_retrieved")])
        dropped = dropped_papers(meta)
        faith = eval_.get("faithfulness") or {}
        rec = {"status": "incomplete" if dropped else "complete", "facts": facts, "dropped": dropped,
               "n_unjudged": unjudged, "chars": _chars(entry), "claims": int(faith.get("n_claims") or 0),
               "supported": int(faith.get("supported") or 0), "stops": stops}
        route = (meta.get("recommended") or {}).get("route") if arm == "recommended" else None
        if route:
            rec["route"] = route
        return rec
    if failed.exists():
        f = _read(failed)
        return {"status": NOT_RUN_FINAL if f.get("final") else "failed", "step": f.get("step"),
                "attempts": f.get("attempts"), "facts": [], "dropped": [], "stops": stops}
    return {"status": "not_run", "facts": [], "dropped": [], "stops": stops}


def collect(root: Path, run_dir: Path | None = None) -> dict[str, Any]:
    """Everything the analysis reads, from the run's files: no fact wording, no OMIM text."""
    from ..evalset import stratum_of
    from .hashes import read as read_hashes

    run_dir = run_dir or run_dir_of()
    mims = entries_of(run_dir)
    data: dict[str, Any] = {"entries": mims, "run_order": run_order(mims), "info": {}, "avail": {},
                            "records": {a: {} for a in ARMS}}
    for mim in mims:
        d = run_dir / mim
        if not (d / "frozen.json").exists():
            data["info"][mim] = {"stratum": stratum_of(mim), "frozen": False}
            continue
        fr = _read(d / "frozen.json")
        s = fr["subsets"]
        data["info"][mim] = {"stratum": stratum_of(mim), "frozen": True, "full_text": s["full_text"],
                             "hidden_text": s["hidden_text"], "hidden_pmids": s["hidden_pmids"],
                             "n_papers": s["n_papers"], "n_fulltext": len(s["fulltext_pmids"]),
                             "n_facts": fr["n_facts"], "n_facts_about_hidden": fr["n_facts_about_hidden"]}
        yes, no = [], []
        if (d / "gold_facts.json").exists():
            for para in _read(d / "gold_facts.json").get("paragraphs") or []:
                for row in (para.get("availability") or {}).get("rows") or []:
                    (yes if row.get("in_text") == "yes" else no if row.get("in_text") == "no" else []).append(row["id"])
        data["avail"][mim] = {"yes": yes, "no": no}
        for arm in arms_for(data["info"][mim]):
            data["records"][arm][mim] = arm_record(d, arm)
    ledger = Ledger(run_dir / LEDGER).read()
    data["ledger"] = {k: v for k, v in ledger.items() if k != "by_cell"}
    data["ledger_by_cell"] = ledger.get("by_cell") or {}
    settings = run_dir / "settings.json"
    data["settings"] = _read(settings) if settings.exists() else None
    try:
        data["registered_cli_version"] = read_hashes(root)[0].get("claude_cli_version")
    except FileNotFoundError:
        data["registered_cli_version"] = None
    from .guard import read_deviations
    data["deviations"] = read_deviations(root)
    return data


def unfinished(data: dict[str, Any]) -> dict[str, list[str]]:
    """arm -> entries where the arm has neither a final result nor a final failure (not reached yet, or failed in
    only one run)."""
    out: dict[str, list[str]] = {}
    for arm, recs in data["records"].items():
        bad = [m for m, r in recs.items() if r.get("status") not in (*FINAL, NOT_RUN_FINAL)]
        if bad:
            out[arm] = bad
    return out


def status(root: Path) -> dict[str, Any]:
    """Completion counts per arm and the ledger: what may be read between the first draft and the end of the run
    (section 9). Reads draft records' status only, never a score."""
    run_dir = run_dir_of()
    mims = entries_of(run_dir)
    counts: dict[str, dict[str, int]] = {a: {} for a in ARMS}
    for mim in mims:
        d = run_dir / mim
        if not (d / "frozen.json").exists():
            continue
        info = _read(d / "frozen.json")["subsets"]
        for arm in arms_for(info):
            en, ev, failed = d / f"entry.{arm}.json", d / f"eval.{arm}.json", d / f"failed.{arm}.json"
            if en.exists() and ev.exists():
                meta = _read(en).get("meta") or {}
                key = "no_draft" if meta.get("stopped") else ("incomplete" if dropped_papers(meta) else "complete")
            elif failed.exists():
                key = "not run (failed in two runs)" if _read(failed).get("final") else "failed once"
            elif en.exists():
                key = "drafted, not scored"
            else:
                key = "not_run"
            counts[arm][key] = counts[arm].get(key, 0) + 1
    ledger = Ledger(run_dir / LEDGER).read()
    return {"entries": len(mims), "frozen": sum((run_dir / m / "frozen.json").exists() for m in mims),
            "not_frozen": [m for m in mims if not (run_dir / m / "frozen.json").exists()],
            "arms": counts, "ledger": {k: v for k, v in ledger.items() if k != "by_cell"}}
