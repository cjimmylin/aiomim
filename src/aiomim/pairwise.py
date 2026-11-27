"""The pairwise paper-level scoring rule (docs/experiments-round3.md, Study L; reused by Study C).

For a pair of arms on one entry:

* the entry counts only if both arms wrote a draft;
* the facts about papers that either arm dropped are excluded from both arms, so that each arm is
  scored only on what both actually read. A paper is dropped when a call that read it was stopped
  by the safety filter: a per-paper extraction call (rule R1: the evidence graph's
  `meta.extraction.papers_failed`, the case table's `meta.cohort.papers_failed`) or a direct-reading
  batch (rule R2: `meta.direct_batching.papers_failed`); `compare._papers_failed` reads either.
  A fact is about a paper when the OMIM paragraph it was split from cites that paper (a paragraph
  about two papers, one of them dropped, is excluded whole: its facts cannot be told apart);
* each arm's value is OMIM facts conveyed on what remains, `(present + ½ partial) / judged facts`;
* the share of facts excluded is reported for every pair and entry.

The unit of input is a *draft record*, the same shape `matched93.draft_record` produces, so Study
M's data can be read with this module too:

    {"status": "complete" | "incomplete" | "no_draft" | ...,   # anything else counts as no draft
     "facts": [[fact_id, mark, [paragraph PMIDs]], ...],       # judged frozen facts (unjudged left out)
     "dropped": [PMID, ...]}                                   # papers the arm did not read (stops)

Interface:

    draft_record(eval_, entry)                  a record from an `eval.<arm>.json` and `entry.<arm>.json`
    stated_ids(gold_facts)                      fact ids the supplied text states (availability "yes")
    pair_value(ra, rb, keep=None)               one entry: values, facts and papers excluded; None if not both drafted
    pair_value_as_zero(ra, rb, keep=None)       sensitivity: a missing draft counts as zero
    compare_pair(records_a, records_b, ...)     over entries: per-entry values and the pooled share excluded
    paired_stats(pairs, seed=7)                 mean difference, percentile bootstrap 95% interval, signs, sign test
    difference_of_means(xs, ys, seed=7)         mean(xs) - mean(ys), interval by resampling both sets independently

Everything here is a pure function of the records: no model calls, no file wording.
"""

from __future__ import annotations

import random
import statistics
from typing import Any, Iterable

BOOTSTRAP_SEED = 7
RESAMPLES = 10_000
DRAFTED = ("complete", "incomplete")


# --------------------------------------------------------------------------- #
# Records
# --------------------------------------------------------------------------- #


def draft_record(eval_: dict[str, Any] | None, entry: dict[str, Any] | None) -> dict[str, Any]:
    """A draft record from one arm's stored files (`eval.<arm>.json`, `entry.<arm>.json`).

    No draft when either file is missing or marks the writer as stopped. The facts are the judged
    frozen facts of `eval_["gold_text_frozen"]`, with their paragraph's PMIDs; no wording is kept.
    """
    from .compare import _papers_failed

    if not eval_ or not entry:
        return {"status": "no_draft", "reason": "not scored", "facts": [], "dropped": []}
    meta = entry.get("meta") or {}
    if eval_.get("stopped") or meta.get("stopped"):
        return {"status": "no_draft", "reason": str(eval_.get("stopped") or meta.get("stopped")), "facts": [],
                "dropped": []}
    dropped = [str(p) for p in (_papers_failed(meta) or [])]
    frozen = eval_.get("gold_text_frozen") or {}
    facts = [[f["id"], f["status"], [str(p) for p in para.get("pmids") or []]]
             for para in frozen.get("paragraphs") or [] for f in para.get("facts") or []
             if f.get("status") != "unjudged"]
    return {"status": "incomplete" if dropped else "complete", "facts": facts, "dropped": dropped,
            "n_unjudged": sum(1 for para in frozen.get("paragraphs") or [] for f in para.get("facts") or []
                              if f.get("status") == "unjudged")}


def stated_ids(gold_facts: dict[str, Any]) -> set[str]:
    """Fact ids whose stored availability verdict is "yes": the supplied text states the fact."""
    return {row["id"] for para in (gold_facts or {}).get("paragraphs") or []
            for row in ((para.get("availability") or {}).get("rows") or []) if row.get("in_text") == "yes"}


def drafted(rec: dict[str, Any] | None) -> bool:
    return bool(rec) and rec.get("status") in DRAFTED


def coverage(facts: Iterable[list[Any]], exclude: set[str] = frozenset(),
             keep: set[str] | None = None) -> tuple[float | None, int]:
    """(present + ½ partial) / facts over the facts kept: paragraph cites no excluded paper, id in `keep`."""
    kept = [f for f in facts if not (set(f[2]) & exclude) and (keep is None or f[0] in keep)]
    n = len(kept)
    if not n:
        return None, 0
    return (sum(f[1] == "present" for f in kept) + 0.5 * sum(f[1] == "partial" for f in kept)) / n, n


# --------------------------------------------------------------------------- #
# One entry
# --------------------------------------------------------------------------- #


def _excluded_facts(ra: dict[str, Any], rb: dict[str, Any], exclude: set[str], keep: set[str] | None
                    ) -> tuple[int, int]:
    """Facts (by id, either arm's judged facts, within `keep`) before and after the exclusion."""
    by_id: dict[str, list[str]] = {}
    for f in [*ra.get("facts", []), *rb.get("facts", [])]:
        if keep is None or f[0] in keep:
            by_id.setdefault(f[0], f[2])
    out = sum(1 for pmids in by_id.values() if set(pmids) & exclude)
    return len(by_id), out


def pair_value(ra: dict[str, Any] | None, rb: dict[str, Any] | None, keep: set[str] | None = None
               ) -> dict[str, Any] | None:
    """Arm a and arm b on one entry under the paper-level rule; None unless both wrote a draft.

    Returns {"a", "b": facts conveyed (None when no fact remains for that arm), "n_facts_a", "n_facts_b":
    facts each was scored on, "facts_total", "facts_excluded", "share_excluded" (facts of the entry by id,
    within `keep`), "papers_excluded": the PMIDs either arm dropped}.
    """
    if not (drafted(ra) and drafted(rb)):
        return None
    exclude = {str(p) for p in ra.get("dropped", [])} | {str(p) for p in rb.get("dropped", [])}
    va, na = coverage(ra.get("facts", []), exclude, keep)
    vb, nb = coverage(rb.get("facts", []), exclude, keep)
    total, out = _excluded_facts(ra, rb, exclude, keep)
    return {"a": va, "b": vb, "n_facts_a": na, "n_facts_b": nb, "facts_total": total, "facts_excluded": out,
            "share_excluded": round(out / total, 4) if total else None, "papers_excluded": sorted(exclude)}


def pair_value_as_zero(ra: dict[str, Any] | None, rb: dict[str, Any] | None, keep: set[str] | None = None
                       ) -> dict[str, Any] | None:
    """Sensitivity: an arm with no draft counts as zero where the other arm wrote one.

    Both drafted: as `pair_value`. One drafted: its value on its facts without the papers it dropped,
    the other arm 0.0 (`zero` names it). Neither, or no fact remains: None.
    """
    if drafted(ra) and drafted(rb):
        return pair_value(ra, rb, keep)
    if not (drafted(ra) or drafted(rb)):
        return None
    have, side = (ra, "a") if drafted(ra) else (rb, "b")
    exclude = {str(p) for p in have.get("dropped", [])}
    v, n = coverage(have.get("facts", []), exclude, keep)
    if v is None:
        return None
    total, out = _excluded_facts(have, {"facts": []}, exclude, keep)
    other = "b" if side == "a" else "a"
    return {side: v, other: 0.0, f"n_facts_{side}": n, f"n_facts_{other}": n, "facts_total": total,
            "facts_excluded": out, "share_excluded": round(out / total, 4) if total else None,
            "papers_excluded": sorted(exclude), "zero": other}


# --------------------------------------------------------------------------- #
# Over entries
# --------------------------------------------------------------------------- #


def compare_pair(records_a: dict[str, dict[str, Any]], records_b: dict[str, dict[str, Any]],
                 entries: Iterable[str] | None = None, *, keep: dict[str, set[str]] | None = None,
                 as_zero: bool = False) -> dict[str, Any]:
    """Arm a minus arm b over entries, under the paper-level rule (or with a missing draft as zero).

    `records_x[entry]` is a draft record; `keep[entry]`, if given, restricts the facts (e.g. to those the
    supplied text states). Returns the entries used in order, per entry the values and exclusions, the
    pairs (a, b) for `paired_stats`, entries left out with why, and the facts and papers excluded pooled.
    """
    entries = list(entries if entries is not None else sorted(set(records_a) | set(records_b)))
    per_entry: dict[str, Any] = {}
    left_out: dict[str, str] = {}
    for m in entries:
        ra, rb = records_a.get(m), records_b.get(m)
        k = None if keep is None else keep.get(m, set())
        v = pair_value_as_zero(ra, rb, k) if as_zero else pair_value(ra, rb, k)
        if v is None:
            left_out[m] = ("no draft: " + ", ".join(x for x, r in (("a", ra), ("b", rb)) if not drafted(r))
                           if not (drafted(ra) and drafted(rb)) else "no fact")
            continue
        if v["a"] is None or v["b"] is None:
            left_out[m] = "no fact left after the exclusion"
            continue
        per_entry[m] = v
    total = sum(v["facts_total"] for v in per_entry.values())
    out = sum(v["facts_excluded"] for v in per_entry.values())
    return {
        "rule": "missing draft counted as zero" if as_zero else "pairwise, paper-level",
        "entries": list(per_entry), "n": len(per_entry), "per_entry": per_entry,
        "pairs": [(v["a"], v["b"]) for v in per_entry.values()], "left_out": left_out,
        "facts_total": total, "facts_excluded": out, "share_excluded": round(out / total, 4) if total else None,
        "entries_with_exclusions": [m for m, v in per_entry.items() if v["facts_excluded"]],
        "papers_excluded": sum(len(v["papers_excluded"]) for v in per_entry.values()),
    }


def all_complete(records_by_arm: dict[str, dict[str, dict[str, Any]]], arms: Iterable[str],
                 entries: Iterable[str]) -> list[str]:
    """The earlier entry-level rule: entries every arm completed (a draft, no paper dropped)."""
    arms = list(arms)
    return [m for m in entries if all((records_by_arm.get(a, {}).get(m) or {}).get("status") == "complete"
                                      for a in arms)]


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #


def paired_stats(pairs: list[tuple[float, float]], seed: int = BOOTSTRAP_SEED) -> dict[str, Any] | None:
    """`compare._pair_stats` (mean a - b, percentile bootstrap 95% interval over entries with 10,000
    resamples from a fresh random.Random(seed), none below 5 entries; better / worse / ties; exact
    two-sided sign test), plus the two means."""
    from .compare import _pair_stats

    if not pairs:
        return None
    st = _pair_stats(list(pairs), True, random.Random(seed))
    st["mean_a"] = round(statistics.mean(a for a, _ in pairs), 4)
    st["mean_b"] = round(statistics.mean(b for _, b in pairs), 4)
    return st


def difference_of_means(xs: list[float], ys: list[float], seed: int = BOOTSTRAP_SEED, n: int = RESAMPLES
                        ) -> dict[str, Any] | None:
    """mean(xs) - mean(ys) with a percentile 95% interval from resampling both sets independently.

    Each of `n` resamples draws len(xs) values from xs and len(ys) from ys, with replacement, from one
    random.Random(seed); the interval's ends are the 2.5th and 97.5th percentiles as `compare._bootstrap_ci`
    takes them. No interval below 5 values in either set.
    """
    if not xs or not ys:
        return None
    est = statistics.mean(xs) - statistics.mean(ys)
    out: dict[str, Any] = {"estimate": round(est, 4), "n_x": len(xs), "n_y": len(ys),
                           "mean_x": round(statistics.mean(xs), 4), "mean_y": round(statistics.mean(ys), 4),
                           "ci95": None}
    if len(xs) >= 5 and len(ys) >= 5:
        rng = random.Random(seed)
        kx, ky = len(xs), len(ys)
        means = sorted(sum(rng.choices(xs, k=kx)) / kx - sum(rng.choices(ys, k=ky)) / ky for _ in range(n))
        out["ci95"] = [round(means[int(0.025 * n)], 4), round(means[int(0.975 * n) - 1], 4)]
    return out
