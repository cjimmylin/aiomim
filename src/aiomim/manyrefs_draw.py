"""The entry draws of Study L (docs/experiments-round3.md, section L), written as evaluation sets.

    python -m aiomim.manyrefs_draw a40     evalsets/manyrefs_a40.tsv  (tier A, many papers)
    python -m aiomim.manyrefs_draw b12     evalsets/manyrefs_b12.tsv  (tier B, much text; after a40)

Tier A (40 entries). The main set's eligibility rules (phenotype entry, a causal gene recorded,
at least 5 HPO phenotype annotations, at least one OMIM paragraph about a cited paper) with
30-75 references, drawn at random and not selected for full text: `evalset.sample(n=40,
seed=31127, min_refs=30, max_refs=75, prefilter=True, fill_short=True)`, i.e. stratified by
creation era with the quota a stratum cannot fill handed to the others. The pool is
`evalset.candidates()` without the entries already used (below); `evalset.sample` is called
unchanged, with `evalset.candidates` narrowed for the call (and `_cheap_reject` / `qualifies`
wrapped only to log the walk). After the draw, each selected entry's papers are described
(`evalset.describe_papers`) for the file's columns; that does not change the selection.

Tier B (12 entries), in this order:
  1. the four entries the round-2 rule selected but did not run: 603075, 222100, 273300, 312750
     (taken as they are; their figures are the round-2 selection's);
  2. then the next entries of the round-2 shortlist (the header of evalsets/largeft8.tsv) in its
     rank order that have at least 5 references readable in full and at least 300,000 supplied
     characters, until 12; where the shortlist shows no characters ('-'), the entry is resolved
     now with `evalset.describe_papers` and the criteria are applied to the resolved figures;
  3. where the shortlist runs out, the round-2 rule (`largetier.draw_sample`, `pmc_bounds`) is
     applied to a new seeded sample (seed 31128, up to 200 eligible entries with 30-150
     references, not yet used), and its rank order (most references readable in full, ties by
     entry number) is walked the same way, resolving as few entries as the order allows
     (`ranked_accept`): an entry is decided only once no unresolved entry could rank above it.

Entries already used: every MIM number in a data row of `evalsets/*.tsv` or in the round-2
shortlist of a header there, and every folder named by a MIM number under `runs/`; Study L's own
files (`evalsets/manyrefs_*.tsv`, `runs/manyrefs/`) are left out of that scan so that a rerun
of the draw reproduces it, and tier B excludes tier A's entries by name. The exclusion list, the
walk and every decision are kept in `runs/manyrefs/draw/<tier>.json` and summarised in the
evaluation set's header.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, Iterable

log = logging.getLogger("aiomim.manyrefs_draw")

A_SEED, A_N, A_MIN_REFS, A_MAX_REFS = 31127, 40, 30, 75
B_SEED, B_N, B_MIN_REFS, B_MAX_REFS = 31128, 12, 30, 150
MIN_HPO, MIN_PARAGRAPHS = 5, 1
B_FIRST = ("603075", "222100", "273300", "312750")
B_MIN_FULLTEXT, B_MIN_CHARS = 5, 300_000
B_SAMPLE_SIZE = 200          # the round-2 rule as run (largetier.SAMPLE_SIZE)
RESOLVE_PARALLEL = 4         # as largetier.RESOLVE_PARALLEL
ROUND2_FILE = "evalsets/largeft8.tsv"
OWN_PREFIX = "manyrefs"

A_COLUMNS = ["mim", "stratum", "n_refs", "n_hpo", "n_omim_paragraphs", "n_papers", "n_fulltext", "n_abstract",
             "n_title", "source_chars", "genes", "inheritance", "title"]
B_COLUMNS = ["mim", "stratum", "n_refs", "n_hpo", "n_omim_paragraphs", "n_pmc", "n_papers", "n_fulltext",
             "n_abstract", "n_title", "source_chars", "genes", "inheritance", "chosen", "title"]

_SHORTLIST_LINE = re.compile(r"^#\s+(\d{6}) (\d+) (\d+) (\d+) (\d+|-) (yes|no) (yes|no)\s*$")


# --------------------------------------------------------------------------- #
# Pure helpers (unit-tested)
# --------------------------------------------------------------------------- #


def data_row_mims(lines: Iterable[str]) -> list[str]:
    """MIM numbers in the first column of data rows (comment and header lines skipped)."""
    out: list[str] = []
    for line in lines:
        if line.startswith("#"):
            continue
        token = line.split("\t")[0].strip()
        if token.isdigit() and token not in out:
            out.append(token)
    return out


def shortlist(lines: Iterable[str]) -> list[dict[str, Any]]:
    """The round-2 shortlist from an evaluation set's header, in its rank order."""
    out = []
    for line in lines:
        m = _SHORTLIST_LINE.match(line.rstrip("\n"))
        if m:
            out.append({"mim": m.group(1), "n_refs": int(m.group(2)), "n_pmc": int(m.group(3)),
                        "n_fulltext": int(m.group(4)),
                        "source_chars": None if m.group(5) == "-" else int(m.group(5)),
                        "selected": m.group(6) == "yes", "run": m.group(7) == "yes"})
    return out


def used_mims(root: Path, skip_prefix: str = OWN_PREFIX) -> dict[str, Any]:
    """Entries already used: data rows and header shortlists of evalsets/*.tsv, MIM folders under runs/.

    Files and run folders whose name starts with `skip_prefix` (this study's own) are not scanned.
    """
    rows: set[str] = set()
    listed: set[str] = set()
    files = []
    for path in sorted((root / "evalsets").glob("*.tsv")):
        if path.name.startswith(skip_prefix):
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        rows.update(data_row_mims(lines))
        listed.update(s["mim"] for s in shortlist(lines))
        files.append(path.name)
    folders: set[str] = set()
    runs = root / "runs"
    if runs.exists():
        for top in sorted(runs.iterdir()):
            if not top.is_dir() or top.name.startswith(skip_prefix):
                continue
            for p in top.rglob("*"):
                if p.is_dir() and re.fullmatch(r"\d{6}", p.name):
                    folders.add(p.name)
    every = rows | listed | folders
    return {"mims": sorted(every, key=int), "n": len(every), "evalset_rows": len(rows),
            "shortlist_only": len(listed - rows), "run_folders_only": len(folders - rows - listed),
            "files": files, "rows": sorted(rows, key=int), "shortlist": sorted(listed, key=int),
            "folders": sorted(folders, key=int)}


def rank_key(mim: str, n_fulltext: int) -> tuple[int, int]:
    """The round-2 rule's order: most references readable in full first, ties by entry number."""
    return (-n_fulltext, int(mim))


def ranked_accept(bounds: dict[str, int], resolve: Callable[[str], dict[str, Any]], need: int,
                  accept: Callable[[dict[str, Any]], str], batch: int = 1,
                  mapper: Callable | None = None, min_count: int = B_MIN_FULLTEXT
                  ) -> tuple[list[str], list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Walk the rank order of `bounds`' entries, accepting the first `need` that pass `accept`.

    `bounds[m]` is an upper bound on the entry's count readable in full; `resolve(m)` returns
    {"n_fulltext": ..., ...}. Entries are resolved in order of (-bound, mim). A resolved entry is
    decided (accepted, or rejected with `accept`'s reason) only once its place in the rank order is
    certain: its key ranks above every unresolved entry's best possible key. Resolution stops once
    `need` entries are accepted, or once no unresolved entry can reach `min_count` (an entry below it
    cannot pass). With `batch` > 1 up to `batch` entries are resolved at a time through `mapper`; that
    may resolve a few more than needed but never changes the result.

    Returns (accepted in rank order, every decision in rank order, every resolved record).
    """
    mapper = mapper or map
    order = sorted(bounds, key=lambda m: rank_key(m, bounds[m]))
    resolved: dict[str, dict[str, Any]] = {}
    decided: dict[str, str] = {}
    accepted: list[str] = []
    decisions: list[dict[str, Any]] = []
    i = 0

    def decide(final: bool) -> None:
        frontier = rank_key(order[i], bounds[order[i]]) if i < len(order) else None
        for m in sorted(resolved, key=lambda m: rank_key(m, resolved[m]["n_fulltext"])):
            if len(accepted) >= need:
                return
            if m in decided:
                continue
            if not final and frontier is not None and rank_key(m, resolved[m]["n_fulltext"]) > frontier:
                return
            why = accept(resolved[m])
            decided[m] = why
            decisions.append({"mim": m, "n_fulltext": resolved[m]["n_fulltext"],
                              "source_chars": resolved[m].get("source_chars"), "accepted": not why,
                              "reason": why or None})
            if not why:
                accepted.append(m)

    while True:
        no_more = i >= len(order) or bounds[order[i]] < min_count
        decide(final=no_more)
        if len(accepted) >= need or no_more:
            break
        chunk = order[i:i + max(1, batch)]
        for m, rec in zip(chunk, mapper(resolve, chunk)):
            resolved[m] = rec
        i += len(chunk)
    return accepted, decisions, resolved


def b_accept(rec: dict[str, Any]) -> str:
    """Why an entry fails tier B's added criteria ('' if it passes)."""
    if rec.get("n_fulltext", 0) < B_MIN_FULLTEXT:
        return f"{rec.get('n_fulltext')} readable in full (< {B_MIN_FULLTEXT})"
    if rec.get("source_chars") is None:
        return "supplied characters unknown"
    if rec["source_chars"] < B_MIN_CHARS:
        return f"{rec['source_chars']:,} supplied characters (< {B_MIN_CHARS:,})"
    return ""


def write_tsv(path: Path, header: list[str], columns: list[str], rows: list[dict[str, Any]]) -> None:
    lines = [f"# {h}" for h in header] + ["\t".join(columns)]
    lines += ["\t".join("" if r.get(c) is None else str(r.get(c)) for c in columns) for r in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- #
# Tier A
# --------------------------------------------------------------------------- #


@contextlib.contextmanager
def _narrowed_sample(exclude: set[str], walk: list[dict[str, Any]]):
    """`evalset.sample` with the used entries out of its pool, and its walk logged (nothing else changes)."""
    from . import evalset

    orig_candidates, orig_reject, orig_qualifies = evalset.candidates, evalset._cheap_reject, evalset.qualifies

    def candidates():
        return [m for m in orig_candidates() if m not in exclude]

    def cheap_reject(mim, *a, **kw):
        try:
            why = orig_reject(mim, *a, **kw)
        except Exception as exc:  # noqa: BLE001 - recorded; evalset.sample falls through to the full check
            walk.append({"mim": mim, "stage": "prefilter", "error": f"{type(exc).__name__}: {exc}"[:200]})
            raise
        walk.append({"mim": mim, "stage": "prefilter", "reason": why})
        return why

    def qualifies(gold, *a, **kw):
        ok, why = orig_qualifies(gold, *a, **kw)
        walk.append({"mim": gold.mim, "stage": "full", "reason": why})
        return ok, why

    evalset.candidates, evalset._cheap_reject, evalset.qualifies = candidates, cheap_reject, qualifies
    try:
        yield
    finally:
        evalset.candidates, evalset._cheap_reject, evalset.qualifies = orig_candidates, orig_reject, orig_qualifies


class _Collect(logging.Handler):
    def __init__(self):
        super().__init__(logging.INFO)
        self.lines: list[str] = []

    def emit(self, record):
        self.lines.append(record.getMessage())


def _describe_all(mims: list[str], store: Path) -> dict[str, dict[str, Any]]:
    """`evalset.describe_papers` for each entry (resumable through `store`), a few at a time."""
    from .evalset import describe_papers

    done: dict[str, dict[str, Any]] = json.loads(store.read_text()) if store.exists() else {}
    lock = threading.Lock()

    def one(mim: str) -> dict[str, Any]:
        if mim in done:
            return done[mim]
        d = describe_papers(mim)
        with lock:
            done[mim] = d
            store.write_text(json.dumps(done, indent=1))
        log.info("described %s: %d papers, %d readable in full, %d characters", mim, d["n_papers"],
                 d["n_fulltext"], d["source_chars"])
        return d

    with ThreadPoolExecutor(max_workers=RESOLVE_PARALLEL) as pool:
        list(pool.map(one, mims))
    return done


def draw_a(root: Path, seed: int = A_SEED, n: int = A_N, describe: bool = True) -> dict[str, Any]:
    from . import evalset
    from .sources.hpo import get_hpo

    started = time.time()
    get_hpo()
    out_dir = root / "runs" / "manyrefs" / "draw"
    out_dir.mkdir(parents=True, exist_ok=True)
    used = used_mims(root)
    exclude = set(used["mims"])
    pool = evalset.candidates()
    pool_by_stratum: dict[str, dict[str, int]] = {}
    for m in pool:
        row = pool_by_stratum.setdefault(evalset.stratum_of(m), {"candidates": 0, "excluded": 0})
        row["candidates"] += 1
        row["excluded"] += m in exclude
    walk: list[dict[str, Any]] = []
    handler = _Collect()
    logging.getLogger("aiomim.evalset").addHandler(handler)
    try:
        with _narrowed_sample(exclude, walk):
            rows = list(evalset.sample(n=n, seed=seed, min_refs=A_MIN_REFS, max_refs=A_MAX_REFS, min_hpo=MIN_HPO,
                                       min_paragraphs=MIN_PARAGRAPHS, prefilter=True, fill_short=True))
    finally:
        logging.getLogger("aiomim.evalset").removeHandler(handler)
    walked = list(dict.fromkeys(w["mim"] for w in walk))
    by_stratum: dict[str, dict[str, int]] = {}
    for m in walked:
        by_stratum.setdefault(evalset.stratum_of(m), {"walked": 0, "selected": 0})["walked"] += 1
    for r in rows:
        by_stratum.setdefault(r["stratum"], {"walked": 0, "selected": 0})["selected"] += 1
    reasons: dict[str, int] = {}
    final: dict[str, str] = {}
    for w in walk:
        final[w["mim"]] = w.get("reason", w.get("error", "")) or ""
    selected = {r["mim"] for r in rows}
    for m, why in final.items():
        if m in selected:
            continue
        key = re.sub(r"\d+", "N", why) or "full check not reached (prefilter error, gold not built)"
        reasons[key] = reasons.get(key, 0) + 1
    if describe:
        described = _describe_all([r["mim"] for r in rows], out_dir / "a40.described.json")
        for r in rows:
            r.update({k: described[r["mim"]][k] for k in ("n_papers", "n_fulltext", "n_abstract", "n_title",
                                                         "source_chars")})
    quota = {label: n // len(evalset.STRATA) + (1 if i < n % len(evalset.STRATA) else 0)
             for i, (label, _) in enumerate(evalset.STRATA)}
    result = {
        "tier": "A", "seed": seed, "n": n, "rule": (
            f"evalset.sample(n={n}, seed={seed}, min_refs={A_MIN_REFS}, max_refs={A_MAX_REFS}, min_hpo={MIN_HPO}, "
            f"min_paragraphs={MIN_PARAGRAPHS}, prefilter=True, fill_short=True) over evalset.candidates() minus "
            "the entries already used"),
        "used": used, "pool": len(pool), "pool_after_exclusion": len([m for m in pool if m not in exclude]),
        "pool_by_stratum": pool_by_stratum, "quota": quota, "by_stratum": by_stratum, "walked": len(walked),
        "rejections": dict(sorted(reasons.items(), key=lambda kv: -kv[1])), "sample_log": handler.lines,
        "selected": rows, "walk": walk, "seconds": round(time.time() - started, 1),
    }
    (out_dir / "a40.json").write_text(json.dumps(result, indent=1))
    header = [
        "Study L, tier A (docs/experiments-round3.md, section L): 40 entries with many references (30-75), "
        "drawn at random, not selected for full text.",
        f"Rule: {result['rule']}.",
        "Eligibility (the main set's): phenotype entry, causal gene recorded, >= 5 HPO phenotype annotations, "
        ">= 1 OMIM paragraph about a cited paper; 30-75 references. Strata by MIM number (creation era); a "
        "stratum's unfilled quota is handed to the others one entry at a time (fill_short).",
        f"Excluded as already used: {used['n']} MIM numbers ({used['evalset_rows']} in data rows of "
        f"{', '.join(used['files'])}; {used['shortlist_only']} more in the round-2 shortlist of largeft8.tsv's "
        f"header; {used['run_folders_only']} more as folders under runs/). Study L's own files are not scanned.",
        f"Pool: {result['pool']} candidates (evalset.candidates), {result['pool_after_exclusion']} after the "
        f"exclusion; {result['walked']} walked; {result['seconds']} s.",
        "Per stratum (candidates in pool / excluded / quota / walked / selected): " + "; ".join(
            f"{label}: {pool_by_stratum.get(label, {}).get('candidates', 0)} / "
            f"{pool_by_stratum.get(label, {}).get('excluded', 0)} / {quota[label]} / "
            f"{by_stratum.get(label, {}).get('walked', 0)} / {by_stratum.get(label, {}).get('selected', 0)}"
            for label, _ in evalset.STRATA) + ".",
        "Quota handed on (evalset.sample's log): " + ("; ".join(
            line for line in handler.lines if "in place of" in line or "yielded only" in line) or "none") + ".",
        "Walked but not selected, by reason: " + "; ".join(f"{k}: {v}" for k, v in result["rejections"].items()) + ".",
        "Columns n_papers..source_chars: evalset.describe_papers after the draw (what a run is given); they "
        "played no part in the selection." if describe else "Papers not described (--no-describe).",
        "Full record: runs/manyrefs/draw/a40.json.",
    ]
    write_tsv(root / "evalsets" / "manyrefs_a40.tsv", header, A_COLUMNS, rows)
    return result


# --------------------------------------------------------------------------- #
# Tier B
# --------------------------------------------------------------------------- #


def _gold_row(mim: str) -> dict[str, Any]:
    from .evalset import stratum_of
    from .gold import build_gold

    gold = build_gold(mim)
    return {"mim": mim, "stratum": stratum_of(mim), "n_refs": len(gold.cited_pmids),
            "n_hpo": sum(1 for a in gold.hpo_annotations if a.aspect == "P"),
            "n_omim_paragraphs": len(gold.scoped_paragraphs),
            "genes": ",".join(g.symbol for g in gold.genes), "inheritance": ",".join(gold.inheritance),
            "title": gold.title}


def draw_b(root: Path, seed: int = B_SEED, n: int = B_N, first: tuple[str, ...] = B_FIRST,
           sample_size: int = B_SAMPLE_SIZE) -> dict[str, Any]:
    from .evalset import describe_papers
    from .largetier import draw_sample, pmc_bounds
    from .sources.hpo import get_hpo

    started = time.time()
    get_hpo()
    out_dir = root / "runs" / "manyrefs" / "draw"
    out_dir.mkdir(parents=True, exist_ok=True)
    a_file = root / "evalsets" / "manyrefs_a40.tsv"
    if not a_file.exists():
        raise FileNotFoundError("tier A is drawn first: evalsets/manyrefs_a40.tsv is missing")
    tier_a = data_row_mims(a_file.read_text(encoding="utf-8").splitlines())
    used = used_mims(root)
    round2 = (root / ROUND2_FILE).read_text(encoding="utf-8").splitlines()
    short = shortlist(round2)
    if not short:
        raise RuntimeError(f"no shortlist in the header of {ROUND2_FILE}")
    prev = json.loads((root / "runs" / "largeft" / "selection.json").read_text())
    selected_rows = {r["mim"]: r for r in prev["selected"]}
    not_run = [s["mim"] for s in short if s["selected"] and not s["run"]]
    if list(first) != not_run:
        raise RuntimeError(f"the round-2 entries selected but not run are {not_run}, not {list(first)}")
    store = out_dir / "b12.resolved.json"
    described: dict[str, dict[str, Any]] = json.loads(store.read_text()) if store.exists() else {}
    lock = threading.Lock()

    def resolve(mim: str) -> dict[str, Any]:
        if mim not in described:
            d = describe_papers(mim)
            with lock:
                described[mim] = d
                store.write_text(json.dumps(described, indent=1))
            log.info("resolved %s: %d of %d readable in full, %d characters", mim, d["n_fulltext"], d["n_papers"],
                     d["source_chars"])
        return described[mim]

    rows: list[dict[str, Any]] = []
    steps: list[dict[str, Any]] = []
    # Used other than by being listed in the round-2 shortlist: a data row, a run folder, or tier A.
    blocked = set(used["rows"]) | set(used["folders"]) | set(tier_a)
    for rank, mim in enumerate(first, 1):
        r = selected_rows[mim]
        rows.append({**{k: r.get(k) for k in B_COLUMNS if k != "chosen"},
                     "chosen": "round-2 rule: selected, not run"})
        steps.append({"step": 1, "mim": mim, "accepted": True, "how": "round-2 rule: selected, not run",
                      "n_fulltext": r["n_fulltext"], "source_chars": r["source_chars"],
                      "note": None if r["source_chars"] >= B_MIN_CHARS else
                      f"{r['source_chars']:,} supplied characters, below the 300,000 that applies to the later entries"})
    # Step 2: the rest of the shortlist in rank order.
    for pos, s in enumerate(short, 1):
        if s["selected"]:
            continue
        if len(rows) >= n:
            break
        mim = s["mim"]
        if mim in blocked:
            steps.append({"step": 2, "mim": mim, "rank": pos, "accepted": False, "reason": "already used"})
            continue
        if s["n_fulltext"] < B_MIN_FULLTEXT:
            steps.append({"step": 2, "mim": mim, "rank": pos, "accepted": False, "n_fulltext": s["n_fulltext"],
                          "reason": f"{s['n_fulltext']} readable in full in the shortlist (< {B_MIN_FULLTEXT}); "
                                    "the shortlist runs out here (rank order)"})
            break
        if s["source_chars"] is None:
            rec = resolve(mim)
            figures = {"n_fulltext": rec["n_fulltext"], "source_chars": rec["source_chars"], "resolved_now": True,
                       "n_fulltext_shortlist": s["n_fulltext"]}
        else:
            rec = None
            figures = {"n_fulltext": s["n_fulltext"], "source_chars": s["source_chars"], "resolved_now": False}
        why = b_accept(figures)
        steps.append({"step": 2, "mim": mim, "rank": pos, "accepted": not why, "reason": why or None, **figures})
        if not why:
            rec = rec or resolve(mim)
            rows.append({**_gold_row(mim), "n_pmc": s["n_pmc"],
                         **{k: rec[k] for k in ("n_papers", "n_fulltext", "n_abstract", "n_title", "source_chars")},
                         "chosen": f"round-2 shortlist, rank {pos}"})
    sample_record: dict[str, Any] | None = None
    if len(rows) < n:
        # Step 3: the round-2 rule on a new seeded sample.
        exclude = set(used["mims"]) | set(tier_a) | {r["mim"] for r in rows}
        sample, walk = draw_sample(exclude, seed, sample_size)
        bounds_full = pmc_bounds(sample)
        bounds = {m: b["n_pmc"] for m, b in bounds_full.items()}
        with ThreadPoolExecutor(max_workers=RESOLVE_PARALLEL) as pool:
            accepted, decisions, resolved = ranked_accept(bounds, resolve, n - len(rows), b_accept,
                                                          batch=RESOLVE_PARALLEL, mapper=pool.map)
        ranks = {m: i for i, m in enumerate(sorted(resolved, key=lambda m: rank_key(m, resolved[m]["n_fulltext"])), 1)}
        for d in decisions:
            steps.append({"step": 3, "rank": ranks[d["mim"]], **d})
        for mim in accepted:
            rec = resolved[mim]
            rows.append({**_gold_row(mim), "n_pmc": bounds[mim],
                         **{k: rec[k] for k in ("n_papers", "n_fulltext", "n_abstract", "n_title", "source_chars")},
                         "chosen": f"new sample (seed {seed}), rank {ranks[mim]}"})
        hist: dict[int, int] = {}
        for b in bounds.values():
            hist[b] = hist.get(b, 0) + 1
        sample_record = {"seed": seed, "sample_size": sample_size, **walk, "sample": sample,
                         "pmc_bound_histogram": dict(sorted(hist.items())), "n_resolved": len(resolved),
                         "resolved": {m: {"n_fulltext": r["n_fulltext"], "source_chars": r["source_chars"],
                                          "bound": bounds[m]} for m, r in resolved.items()},
                         "excluded": len(exclude)}
    result = {"tier": "B", "n": n, "first": list(first), "rows": rows, "steps": steps, "used": used,
              "tier_a": tier_a, "new_sample": sample_record, "complete": len(rows) >= n,
              "seconds": round(time.time() - started, 1)}
    (out_dir / "b12.json").write_text(json.dumps(result, indent=1))
    accepted2 = [s for s in steps if s["step"] == 2 and s["accepted"]]
    header = [
        f"Study L, tier B (docs/experiments-round3.md, section L): {len(rows)} of {n} entries with much text.",
        f"Step 1: the four entries the round-2 rule selected but did not run ({ROUND2_FILE}): {' '.join(first)}; "
        "figures from runs/largeft/selection.json"
        + "".join(f"; {s['mim']}: {s['note']}" for s in steps if s["step"] == 1 and s.get("note")) + ".",
        f"Step 2: the round-2 shortlist (header of {ROUND2_FILE}) in its rank order, after its 8 selected entries: "
        f"accepted if >= {B_MIN_FULLTEXT} references readable in full and >= {B_MIN_CHARS:,} supplied characters; "
        "an entry with no characters in the shortlist ('-') resolved now with evalset.describe_papers and judged on "
        f"the resolved figures; {len(accepted2)} accepted.",
    ] + [f"  rank {s['rank']} {s['mim']}: {'accepted' if s['accepted'] else 'not taken'}"
         + (f" ({s['reason']})" if s.get("reason") else "")
         + (f"; resolved now: {s['n_fulltext']} readable in full (shortlist {s['n_fulltext_shortlist']}), "
            f"{s['source_chars']:,} characters" if s.get("resolved_now") else "")
         for s in steps if s["step"] == 2]
    if sample_record:
        accepted3 = [s for s in steps if s["step"] == 3 and s["accepted"]]
        header += [
            f"Step 3: the shortlist ran out; the round-2 rule (largetier.draw_sample, pmc_bounds) on a new sample: "
            f"seed {seed} (candidates sorted by MIM number, then random.Random(seed).shuffle), up to {sample_size} "
            f"eligible entries with {B_MIN_REFS}-{B_MAX_REFS} references, excluding {sample_record['excluded']} used "
            f"entries (as tier A's, plus tier A's entries and the entries above); {sample_record['walked']} walked to "
            f"find {sample_record['eligible']}; PMC-id bound per entry; resolved in descending bound order and decided "
            f"in rank order (most readable in full, ties by entry number) only once no unresolved entry could rank "
            f"above (ranked_accept); {sample_record['n_resolved']} resolved; {len(accepted3)} accepted.",
        ] + [f"  rank {s['rank']} {s['mim']}: {'accepted' if s['accepted'] else 'not taken'}"
             + f" ({s['n_fulltext']} readable in full, {s['source_chars']:,} characters"
             + (f"; {s['reason']})" if s.get("reason") else ")")
             for s in steps if s["step"] == 3]
    if len(rows) < n:
        header.append(f"INCOMPLETE: only {len(rows)} of {n} entries meet the rule.")
    header.append("Full record: runs/manyrefs/draw/b12.json.")
    write_tsv(root / "evalsets" / "manyrefs_b12.tsv", header, B_COLUMNS, rows)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m aiomim.manyrefs_draw", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("a40", help="draw tier A -> evalsets/manyrefs_a40.tsv")
    a.add_argument("--no-describe", action="store_true")
    sub.add_parser("b12", help="draw tier B -> evalsets/manyrefs_b12.tsv (after a40)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    root = Path.cwd()
    if args.cmd == "a40":
        r = draw_a(root, describe=not args.no_describe)
        for row in r["selected"]:
            print(row["mim"], row["stratum"], row["n_refs"], row.get("source_chars"), row["title"][:60], sep="\t")
        print(f"walked {r['walked']}; {r['seconds']} s")
    else:
        r = draw_b(root)
        for row in r["rows"]:
            print(row["mim"], row["chosen"], row.get("n_fulltext"), row.get("source_chars"), sep="\t")
        print(f"complete: {r['complete']}; {r['seconds']} s")


if __name__ == "__main__":
    main()
