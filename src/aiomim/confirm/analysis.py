"""The registered analysis of Study C (studies/confirmatory/PROTOCOL.md, sections 6-8).

Pure functions of the data `runner.collect` reads from the run (numbers and ids only); `report` writes
results/confirmatory/confirmatory.{json,md}. Nothing here calls a model.

Measure (section 5). OMIM facts conveyed of one draft = (present + ½ partial) / judged facts of the entry's fixed
lists, each fact marked against the draft text citing its paper; the entry's value is that share, the study's the mean
over entries. For H1 the facts are those of every in-scope paragraph about a hidden paper (a paper readable in full,
given to the hidden arm as its abstract only).

Tests (section 6). Differences are arm a minus arm b in points, paired by entry, pairwise completion (an entry enters
when both arms wrote a draft; an incomplete draft as scored). Percentile bootstrap over entries, 10,000 resamples from
a fresh `random.Random(7)` per comparison, as `compare._bootstrap_ci`; the 90% and 95% intervals are read from the
same resamples, and every decision uses the 90% one. With fewer than 5 pairs there is no interval and the null is not
rejected. Fixed sequence H1 -> H5 at alpha = 0.05 each: a hypothesis is tested only if every earlier one was
rejected; the first that is not rejected ends confirmatory testing and the rest are estimates.

Entries (section 7, every analysis, whether the run finished or stopped at the cap). Each comparison of two arms uses
the entries of its set (hidden-text, full-text or all) on which both of its arms have a final result: a draft
(complete or incomplete) or a recorded stop. Within those, the comparison pairs the entries where both wrote a draft;
the robustness condition adds those where one arm's writer was stopped. The entries left out are reported per
comparison: not reached (the cap, or not yet run), or with one of its arms counting as not run (a step that failed in
two runs; it leaves only the comparisons that use that arm). Drawn entries whose reference was not frozen are
missing. The secondary measures follow the same rule, comparison by comparison.

    H1  direct - hidden        hidden-text entries, H1 facts   rejected when the 90% interval's lower bound > 20
    H2  recommended - direct   full-text entries                rejected when the 90% interval's lower bound > 0
    H3  agent - direct         all entries                      rejected when the 90% interval lies inside (-2, +2)
    H4  kg_matched - direct    all entries                      as H3
    H5  cohort_matched - direct all entries                     as H3

Robustness: a rejected null is recomputed with a missing draft (a recorded stop) scored 0 over every entry of the
hypothesis's set where the other arm wrote a draft (an entry neither arm drafted has no pair); the result is
"confirmed" if the decision holds, else "confirmed on completed entries only". Beside every test: the t-based 90% and
95% intervals, better / worse / tied, and the exact two-sided sign test. Sensitivity for every hypothesis: a missing
draft as zero; only entries complete (a draft, no paper dropped) for every arm of section 4 that runs on them; the
paper-level rule (`aiomim.pairwise`: facts about papers either arm dropped excluded from both). Margins 1.5 and 3 for
H3-H5 are estimates only.

Secondary (section 8, estimates only): fidelity (supported / checkable audited claims) of each arm minus direct
reading against a non-inferiority bound of -1 point; draft length (characters, audited claims) beside every coverage
difference; coverage on facts the supplied text states / does not state, and on papers readable in full / as abstract
only; the memory-only control by creation-era band; completion and stops per arm.
"""

from __future__ import annotations

import json
import math
import random
import statistics
import time
from pathlib import Path
from typing import Any, Callable

from . import ARMS, BASELINE, CALL_CAP, LABELS, RESULTS_DIR, RUN_ON, TAG, arms_for

BOOTSTRAP_SEED = 7
RESAMPLES = 10_000
MIN_BOOTSTRAP = 5            # as compare._bootstrap_ci
SMALL_N = 20                 # as compare.SMALL_N: below this an interval is flagged unreliable
ALPHA = 0.05
MARGIN = 0.02                # Δ = 2 points
ESTIMATE_MARGINS = (0.015, 0.03)
FIDELITY_MARGIN = -0.01      # non-inferiority bound for fidelity, -1 point
DRAFTED = ("complete", "incomplete")
FINAL = ("complete", "incomplete", "no_draft")      # a final result: a draft or a recorded stop
NOT_RUN_FINAL = "not_run_final"                     # failed in two runs: counts as not run (section 7)

HYPOTHESES: tuple[dict[str, Any], ...] = (
    {"id": "H1", "a": "direct", "b": "hidden", "entries": "hidden_text", "facts": "hidden", "test": "superiority",
     "bound": 0.20, "claim": "Access: direct reading (full text) minus hidden (abstract only) > 20 points"},
    {"id": "H2", "a": "recommended", "b": "direct", "entries": "full_text", "facts": "all", "test": "superiority",
     "bound": 0.0, "claim": "recommended minus direct reading > 0"},
    {"id": "H3", "a": "agent", "b": "direct", "entries": "all", "facts": "all", "test": "equivalence",
     "margin": MARGIN, "claim": "agent minus direct reading within (-2, +2)"},
    {"id": "H4", "a": "kg_matched", "b": "direct", "entries": "all", "facts": "all", "test": "equivalence",
     "margin": MARGIN, "claim": "kg_matched minus direct reading within (-2, +2)"},
    {"id": "H5", "a": "cohort_matched", "b": "direct", "entries": "all", "facts": "all", "test": "equivalence",
     "margin": MARGIN, "claim": "cohort_matched minus direct reading within (-2, +2)"},
)
# The secondary coverage views: each hypothesis's comparison, and the memory-only control.
SECONDARY = tuple((h["a"], h["b"], h["entries"], h["facts"]) for h in HYPOTHESES) + \
    (("closedbook", "direct", "all", "all"),)
RESTRICTIONS = ("stated", "not_stated", "fulltext", "abstract")
RULES = ("as_zero", "all_arms", "paper_level")


# --------------------------------------------------------------------------- #
# Statistics
# --------------------------------------------------------------------------- #


def _betacf(a: float, b: float, x: float) -> float:
    """Continued fraction of the regularized incomplete beta function (modified Lentz)."""
    tiny, eps = 1e-300, 1e-15
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 1000):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


def t_cdf(t: float, df: int) -> float:
    tail = 0.5 * betainc(df / 2.0, 0.5, df / (df + t * t))
    return 1.0 - tail if t >= 0 else tail


def t_quantile(p: float, df: int) -> float:
    """The p-quantile of Student's t with `df` degrees of freedom, p in (0.5, 1), by bisection on the CDF."""
    if not 0.5 < p < 1.0:
        raise ValueError("p must lie in (0.5, 1)")
    lo, hi = 0.0, 1.0
    while t_cdf(hi, df) < p:
        hi *= 2.0
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if t_cdf(mid, df) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def bootstrap(diffs: list[float], seed: int = BOOTSTRAP_SEED, n: int = RESAMPLES) -> dict[str, list[float]] | None:
    """Percentile 90% and 95% intervals of the mean from one set of `n` resamples (fresh `random.Random(seed)`),
    drawn and indexed exactly as `compare._bootstrap_ci`; None below 5 values."""
    if len(diffs) < MIN_BOOTSTRAP:
        return None
    rng = random.Random(seed)
    k = len(diffs)
    means = sorted(sum(rng.choices(diffs, k=k)) / k for _ in range(n))
    return {"ci90": [means[int(0.05 * n)], means[int(0.95 * n) - 1]],
            "ci95": [means[int(0.025 * n)], means[int(0.975 * n) - 1]]}


def t_interval(diffs: list[float], level: float) -> list[float] | None:
    n = len(diffs)
    if n < 2:
        return None
    m, s = statistics.mean(diffs), statistics.stdev(diffs)
    h = t_quantile(1.0 - (1.0 - level) / 2.0, n - 1) * s / math.sqrt(n)
    return [m - h, m + h]


def sign_test(wins: int, losses: int) -> float | None:
    from ..compare import _sign_test
    return _sign_test(wins, losses)


def paired(pairs: list[tuple[float, float]], seed: int = BOOTSTRAP_SEED) -> dict[str, Any] | None:
    """Mean of a - b over entries, its bootstrap and t intervals (90%, 95%), better / worse / tied (a tolerance of
    1e-9, as `compare._pair_stats`) and the exact two-sided sign test."""
    if not pairs:
        return None
    diffs = [a - b for a, b in pairs]
    wins, losses = sum(1 for d in diffs if d > 1e-9), sum(1 for d in diffs if d < -1e-9)
    boot = bootstrap(diffs, seed)
    return {
        "n": len(pairs), "mean_a": statistics.mean(a for a, _ in pairs), "mean_b": statistics.mean(b for _, b in pairs),
        "difference": statistics.mean(diffs), "median_difference": statistics.median(diffs),
        "sd": statistics.stdev(diffs) if len(diffs) > 1 else None,
        "ci90": boot["ci90"] if boot else None, "ci95": boot["ci95"] if boot else None,
        "t_ci90": t_interval(diffs, 0.90), "t_ci95": t_interval(diffs, 0.95),
        "better": wins, "worse": losses, "ties": len(diffs) - wins - losses, "sign_test_p": sign_test(wins, losses),
        "ci_unreliable": len(pairs) < SMALL_N,
    }


def inside(st: dict[str, Any] | None, margin: float, key: str = "ci90") -> bool:
    if not st or not st.get(key):
        return False
    lo, hi = st[key]
    return lo > -margin and hi < margin


def rule_met(h: dict[str, Any], st: dict[str, Any] | None) -> bool:
    """The decision rule of section 6 on a comparison's statistics (no interval: not met)."""
    if not st or not st.get("ci90"):
        return False
    if h["test"] == "superiority":
        return st["ci90"][0] > h["bound"]
    return inside(st, h["margin"])


# --------------------------------------------------------------------------- #
# Entry values
# --------------------------------------------------------------------------- #


def drafted(rec: dict[str, Any] | None) -> bool:
    return bool(rec) and rec.get("status") in DRAFTED


def coverage(facts: list[list[Any]], keep: Callable[[list[Any]], bool]) -> float | None:
    kept = [f for f in facts if keep(f)]
    if not kept:
        return None
    return (sum(f[1] == "present" for f in kept) + 0.5 * sum(f[1] == "partial" for f in kept)) / len(kept)


def fact_filter(data: dict[str, Any], mim: str, facts: str = "all", restrict: str | None = None
                ) -> Callable[[list[Any]], bool]:
    """Which judged facts [id, mark, paragraph PMIDs, paragraph access level] count for an entry.

    facts     all, or hidden (the paragraph is about a hidden paper: H1);
    restrict  None, stated / not_stated (the stored availability verdict is yes / no), fulltext / abstract
              (the paragraph's papers are readable in full / as abstract only, its least readable paper deciding).
    """
    hidden = set((data["info"].get(mim) or {}).get("hidden_pmids") or [])
    avail = data.get("avail", {}).get(mim) or {}
    yes, no = set(avail.get("yes") or []), set(avail.get("no") or [])
    base = {"all": lambda f: True, "hidden": lambda f: bool(set(f[2]) & hidden)}[facts]
    extra = {None: lambda f: True, "stated": lambda f: f[0] in yes, "not_stated": lambda f: f[0] in no,
             "fulltext": lambda f: f[3] == "fulltext", "abstract": lambda f: f[3] == "abstract"}[restrict]
    return lambda f: base(f) and extra(f)


def entry_set(data: dict[str, Any], kind: str) -> list[str]:
    """all, full_text or hidden_text entries (of those whose reference was frozen), in entry order."""
    return [m for m in data["entries"] if (data["info"].get(m) or {}).get("frozen")
            and (kind == "all" or (data["info"][m] or {}).get(kind))]


def final_for(data: dict[str, Any], mim: str, arms: tuple[str, ...]) -> bool:
    """Each of `arms` has a final result on the entry (a draft or a recorded stop)."""
    return all(_rec(data, a, mim).get("status") in FINAL for a in arms)


def pair_set(data: dict[str, Any], a: str, b: str, kind: str) -> list[str]:
    """Section 7: the entries of a set on which both arms of a comparison have a final result."""
    return [m for m in entry_set(data, kind) if final_for(data, m, (a, b))]


def left_out_of(data: dict[str, Any], a: str, b: str, kind: str) -> dict[str, list[str]]:
    """The entries of a set a comparison of `a` and `b` leaves out, by why."""
    out: dict[str, list[str]] = {"not_reached": [], "arm_not_run_after_two_failures": []}
    for m in entry_set(data, kind):
        if final_for(data, m, (a, b)):
            continue
        statuses = {_rec(data, x, m).get("status") for x in (a, b)}
        out["arm_not_run_after_two_failures" if NOT_RUN_FINAL in statuses else "not_reached"].append(m)
    return out


def every_arm_final(data: dict[str, Any], kind: str = "all") -> list[str]:
    """Entries on which every arm of section 4 that runs on them has a final result (reported, not a rule)."""
    return [m for m in entry_set(data, kind) if final_for(data, m, arms_for(data["info"][m]))]


def all_arms_complete(data: dict[str, Any], mim: str) -> bool:
    """Every arm of section 4 that runs on the entry wrote a complete draft (no paper dropped)."""
    return all((data["records"][a].get(mim) or {}).get("status") == "complete" for a in arms_for(data["info"][mim]))


def _rec(data: dict[str, Any], arm: str, mim: str) -> dict[str, Any]:
    return data["records"].get(arm, {}).get(mim) or {"status": "not_run", "facts": [], "dropped": []}


def comparison(data: dict[str, Any], a: str, b: str, entries: list[str], facts: str = "all",
               restrict: str | None = None, rule: str = "pairwise") -> dict[str, Any]:
    """a minus b over `entries` under one rule:

    pairwise     both arms wrote a draft (incomplete drafts as scored);
    as_zero      as pairwise, and where one arm wrote a draft and the other's writer was stopped (no draft), the
                 missing draft scores 0; an entry neither arm drafted has no pair;
    all_arms     pairwise, on the entries complete for every arm that runs on them;
    paper_level  pairwise, facts about papers either arm dropped excluded from both (`aiomim.pairwise`).
    """
    from .. import pairwise

    pairs: list[tuple[float, float]] = []
    used: list[str] = []
    left_out: dict[str, str] = {}
    out: dict[str, Any] = {"a": a, "b": b, "facts": facts, "restrict": restrict, "rule": rule,
                           "entry_set": len(entries)}
    if rule == "paper_level":
        keep = {}
        for m in entries:
            flt = fact_filter(data, m, facts, restrict)
            keep[m] = {f[0] for x in (a, b) for f in _rec(data, x, m).get("facts", []) if flt(f)}
        res = pairwise.compare_pair({m: _rec(data, a, m) for m in entries}, {m: _rec(data, b, m) for m in entries},
                                    entries, keep=keep)
        used, pairs, left_out = list(res["entries"]), list(res["pairs"]), dict(res["left_out"])
        out["exclusions"] = {"facts_total": res["facts_total"], "facts_excluded": res["facts_excluded"],
                             "share_excluded": res["share_excluded"], "papers_excluded": res["papers_excluded"],
                             "entries_with_exclusions": res["entries_with_exclusions"]}
    else:
        if rule == "all_arms":
            dropped = [m for m in entries if not all_arms_complete(data, m)]
            left_out.update({m: "not complete for every arm" for m in dropped})
            entries = [m for m in entries if m not in set(dropped)]
        zero = {a: 0, b: 0}
        for m in entries:
            ra, rb = _rec(data, a, m), _rec(data, b, m)
            flt = fact_filter(data, m, facts, restrict)
            if drafted(ra) and drafted(rb):
                va, vb = coverage(ra["facts"], flt), coverage(rb["facts"], flt)
            elif rule == "as_zero" and drafted(ra) and rb.get("status") == "no_draft":
                va, vb = coverage(ra["facts"], flt), 0.0
                zero[b] += va is not None
            elif rule == "as_zero" and drafted(rb) and ra.get("status") == "no_draft":
                va, vb = 0.0, coverage(rb["facts"], flt)
                zero[a] += vb is not None
            else:
                left_out[m] = "no draft: " + ", ".join(x for x, r in ((a, ra), (b, rb)) if not drafted(r))
                continue
            if va is None or vb is None:
                left_out[m] = "no judged fact in the set"
                continue
            pairs.append((va, vb))
            used.append(m)
        if rule == "as_zero":
            out["missing_scored_zero"] = zero
        out["incomplete_included"] = {x: [m for m in used if _rec(data, x, m)["status"] == "incomplete"]
                                      for x in (a, b)}
    out.update({"n": len(pairs), "entries": used, "left_out": left_out, "stats": paired(pairs),
                "per_entry": {m: [va, vb] for m, (va, vb) in zip(used, pairs)}})
    return out


def length(data: dict[str, Any], a: str, b: str, entries: list[str]) -> dict[str, Any]:
    """Draft length beside a coverage difference: mean characters and audited claims of each arm on `entries`."""
    out: dict[str, Any] = {"n": len(entries)}
    for key in ("chars", "claims"):
        xa = [_rec(data, a, m).get(key, 0) for m in entries]
        xb = [_rec(data, b, m).get(key, 0) for m in entries]
        out[key] = {"mean_a": statistics.mean(xa) if xa else None, "mean_b": statistics.mean(xb) if xb else None,
                    "difference": statistics.mean(x - y for x, y in zip(xa, xb)) if xa else None}
    return out


# --------------------------------------------------------------------------- #
# Hypotheses (section 6)
# --------------------------------------------------------------------------- #


def hypotheses(data: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    testing = True
    for h in HYPOTHESES:
        entries = pair_set(data, h["a"], h["b"], h["entries"])
        left = left_out_of(data, h["a"], h["b"], h["entries"])
        main = comparison(data, h["a"], h["b"], entries, h["facts"])
        met = rule_met(h, main["stats"])
        row: dict[str, Any] = {**h, "n_drawn_in_set": len(entry_set(data, h["entries"])), "n_entry_set": len(entries),
                               "main": main, "decision_rule_met": met, "left_out": left}
        if not testing:
            row.update(tested=False, result="not tested", why="an earlier hypothesis was not rejected; estimate only")
        else:
            row.update(tested=True, result="rejected" if met else "not rejected")
            if met:
                z = comparison(data, h["a"], h["b"], entries, h["facts"], rule="as_zero")
                holds = rule_met(h, z["stats"])
                row["robustness"] = {"rule": "missing draft scored 0", "decision_holds": holds,
                                     "label": "confirmed" if holds else "confirmed on completed entries only",
                                     "stats": z["stats"], "n": z["n"], "missing_scored_zero": z["missing_scored_zero"]}
            else:
                testing = False
        row["sensitivity"] = {}
        for rule in RULES:
            c = comparison(data, h["a"], h["b"], entries, h["facts"], rule=rule)
            row["sensitivity"][rule] = {k: c[k] for k in ("n", "entries", "stats", "left_out")
                                        if k in c} | {"decision_rule_met": rule_met(h, c["stats"])} \
                | ({"exclusions": c["exclusions"]} if "exclusions" in c else {}) \
                | ({"missing_scored_zero": c["missing_scored_zero"]} if "missing_scored_zero" in c else {})
        if h["test"] == "equivalence":
            row["margins_estimate"] = {f"{100 * m:g}": inside(main["stats"], m) for m in ESTIMATE_MARGINS}
        row["length"] = length(data, h["a"], h["b"], main["entries"])
        out.append(row)
    return out


# --------------------------------------------------------------------------- #
# Secondary (section 8)
# --------------------------------------------------------------------------- #


def fidelity(data: dict[str, Any]) -> dict[str, Any]:
    """Supported / checkable audited claims, each arm minus direct reading, on the arm's entries where both wrote a
    draft with at least one checkable claim; non-inferiority bound -1 point (lower 90% bound > -1), an estimate."""
    out = {}
    for arm in ARMS:
        if arm == BASELINE:
            continue
        entries = pair_set(data, arm, BASELINE, RUN_ON[arm])
        pairs, used = [], []
        for m in entries:
            ra, rb = _rec(data, arm, m), _rec(data, BASELINE, m)
            if drafted(ra) and drafted(rb) and ra.get("claims") and rb.get("claims"):
                pairs.append((ra["supported"] / ra["claims"], rb["supported"] / rb["claims"]))
                used.append(m)
        st = paired(pairs)
        out[arm] = {"n": len(pairs), "entries": used, "stats": st, "left_out": left_out_of(data, arm, BASELINE,
                                                                                         RUN_ON[arm]),
                    "non_inferior_estimate": bool(st and st.get("ci90") and st["ci90"][0] > FIDELITY_MARGIN),
                    "length": length(data, arm, BASELINE, used)}
    return out


def restricted(data: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for a, b, kind, facts in SECONDARY:
        entries = pair_set(data, a, b, kind)
        cells = {}
        for r in RESTRICTIONS:
            c = comparison(data, a, b, entries, facts, r)
            cells[r] = {"n": c["n"], "entries": c["entries"], "stats": c["stats"],
                        "length": length(data, a, b, c["entries"])}
        out[f"{a}-{b}"] = cells
    return out


def memory_by_era(data: dict[str, Any]) -> dict[str, Any]:
    from ..evalset import STRATA

    out = {}
    for label, _ in STRATA:
        entries = [m for m in pair_set(data, "closedbook", BASELINE, "all") if data["info"][m]["stratum"] == label]
        vals = {arm: [v for v in (coverage(_rec(data, arm, m)["facts"], lambda f: True) for m in entries
                                  if drafted(_rec(data, arm, m))) if v is not None]
                for arm in ("closedbook", BASELINE)}
        c = comparison(data, "closedbook", BASELINE, entries)
        out[label] = {"entries": len(entries),
                      "closedbook_mean": statistics.mean(vals["closedbook"]) if vals["closedbook"] else None,
                      "closedbook_n": len(vals["closedbook"]),
                      "direct_mean": statistics.mean(vals[BASELINE]) if vals[BASELINE] else None,
                      "direct_n": len(vals[BASELINE]), "closedbook_minus_direct": {
                          "n": c["n"], "stats": c["stats"], "length": length(data, "closedbook", BASELINE, c["entries"])}}
    return out


def completion(data: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for arm in ARMS:
        entries = entry_set(data, RUN_ON[arm])
        recs = {m: _rec(data, arm, m) for m in entries}
        counts = {k: sum(1 for r in recs.values() if r.get("status") == k)
                  for k in ("complete", "incomplete", "no_draft", "failed", NOT_RUN_FINAL, "not_run")}
        stops: dict[str, int] = {}
        for r in recs.values():
            for step, n in (r.get("stops") or {}).items():
                stops[step] = stops.get(step, 0) + n
        row = {"entries": len(entries), "counts": counts,
               "incomplete": {m: r["dropped"] for m, r in recs.items() if r.get("status") == "incomplete"},
               "papers_dropped": sum(len(r["dropped"]) for r in recs.values() if r.get("status") == "incomplete"),
               "no_draft": sorted(m for m, r in recs.items() if r.get("status") == "no_draft"),
               "failed": sorted(m for m, r in recs.items() if r.get("status") == "failed"),
               "not_run_after_two_failures": sorted(m for m, r in recs.items() if r.get("status") == NOT_RUN_FINAL),
               "not_run": sorted(m for m, r in recs.items() if r.get("status") == "not_run"),
               "safety_stops_by_step": stops,
               "facts_unjudged": sum(int(r.get("n_unjudged") or 0) for r in recs.values())}
        if arm == "recommended":
            routes: dict[str, int] = {}
            for r in recs.values():
                if r.get("route"):
                    routes[r["route"]] = routes.get(r["route"], 0) + 1
            row["routes"] = routes
        out[arm] = row
    return out


def arm_means(data: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for arm in ARMS:
        recs = [_rec(data, arm, m) for m in entry_set(data, RUN_ON[arm])]
        recs = [r for r in recs if drafted(r)]
        vals = [v for v in (coverage(r["facts"], lambda f: True) for r in recs) if v is not None]
        out[arm] = {"drafts": len(recs), "facts_conveyed": statistics.mean(vals) if vals else None,
                    "chars": statistics.mean(r["chars"] for r in recs) if recs else None,
                    "claims": statistics.mean(r["claims"] for r in recs) if recs else None}
    return out


def analyse(data: dict[str, Any]) -> dict[str, Any]:
    """Sections 6-8 from collected data."""
    ledger = data.get("ledger") or {}
    settings = data.get("settings") or {}
    seen = [v["version"] for v in settings.get("cli_versions") or []]
    return {
        "protocol": f"studies/confirmatory/PROTOCOL.md at tag {TAG}",
        "n_entries": len(data["entries"]),
        "subsets": {k: len(entry_set(data, k)) for k in ("all", "full_text", "hidden_text")},
        "missing_entries": [m for m in data["entries"] if not (data["info"].get(m) or {}).get("frozen")],
        "every_arm_final": {k: len(every_arm_final(data, k)) for k in ("all", "full_text", "hidden_text")},
        "deviations": list(data.get("deviations") or []),
        "bootstrap": {"seed": BOOTSTRAP_SEED, "resamples": RESAMPLES, "min_entries": MIN_BOOTSTRAP,
                      "interval": "percentile 90% and 95% over entries, one set of resamples per comparison"},
        "hypotheses": hypotheses(data),
        "secondary": {"fidelity": fidelity(data), "restricted": restricted(data), "memory_by_era": memory_by_era(data)},
        "completion": completion(data),
        "means": arm_means(data),
        "ledger": {k: ledger.get(k) for k in ("calls", "cap", "cost_usd", "input_tokens", "output_tokens",
                                              "safety_stops", "refusals", "errors", "limit_hits")},
        "cli": {"registered": data.get("registered_cli_version"), "seen": seen,
                "same": bool(seen) and all(v == data.get("registered_cli_version") for v in seen)},
    }


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #


def _rounded(x: Any, nd: int = 6) -> Any:
    if isinstance(x, float):
        return round(x, nd)
    if isinstance(x, dict):
        return {k: _rounded(v, nd) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_rounded(v, nd) for v in x]
    return x


def _pp(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:+.1f}"


def _pc(x: float | None) -> str:
    return "–" if x is None else f"{100 * x:.1f}"


def _ci(ci: list[float] | None) -> str:
    return "–" if not ci else f"{100 * ci[0]:+.1f} to {100 * ci[1]:+.1f}"


def _p(x: float | None) -> str:
    return "–" if x is None else ("<0.001" if x < 0.001 else f"{x:.3f}")


def _rule_text(h: dict[str, Any]) -> str:
    if h["test"] == "superiority":
        return f"lower 90% bound > {100 * h['bound']:g}"
    return f"90% interval inside (−{100 * h['margin']:g}, +{100 * h['margin']:g})"


def _stat_cells(st: dict[str, Any] | None, n: int) -> str:
    if not st:
        return f"– | – | – | – | – | – | – | – | {n}"
    dag = " †" if st.get("ci_unreliable") else ""
    return (f"{_pc(st['mean_a'])} | {_pc(st['mean_b'])} | {_pp(st['difference'])}{dag} | {_ci(st['ci90'])} | "
            f"{_ci(st['ci95'])} | {_ci(st['t_ci90'])} / {_ci(st['t_ci95'])} | "
            f"{st['better']}/{st['worse']}/{st['ties']} | {_p(st['sign_test_p'])} | {st['n']}")


def markdown(r: dict[str, Any]) -> str:
    L = ["# Study C: confirmatory rerun", "",
         f"Protocol: {r['protocol']}. {r['n_entries']} entries drawn; {r['subsets']['full_text']} full-text entries, "
         f"{r['subsets']['hidden_text']} hidden-text entries. Every draft is unrepaired. OMIM facts conveyed = (present + "
         "½ partial) / judged facts of the frozen lists, mean over entries; differences are arm minus arm in percentage "
         f"points, paired by entry. Percentile bootstrap over entries ({r['bootstrap']['resamples']:,} resamples, "
         f"random.Random({r['bootstrap']['seed']}) per comparison); t-based intervals beside them; better / worse / tied "
         "and the exact two-sided sign test. † fewer than 20 entries (no interval below 5).", ""]
    rs = r.get("run_state") or {}
    if rs.get("unfinished"):
        L += [f"**The run did not finish** ({rs.get('why')}); untested hypotheses make no claim.", ""]
    ef = r.get("every_arm_final") or {}
    L += [f"Entries: {r['n_entries']} drawn; missing (reference or fact lists not frozen; not replaced): "
          f"{len(r.get('missing_entries') or [])}"
          + (f" ({', '.join(r['missing_entries'])})" if r.get("missing_entries") else "")
          + f". Every arm that runs on the entry has a draft or a recorded stop on {ef.get('all', 0)} of "
          f"{r['subsets']['all']} entries. Each comparison uses the entries of its set where both of its arms have "
          "a final result (section 7); the others are counted per hypothesis below. Deviations: "
          f"{len(r.get('deviations') or [])} (listed at the end).", ""]
    L += ["## Hypotheses, fixed sequence H1 → H5 (α = 0.05 each)", "",
          "| # | Comparison | Entries both final / in set | Mean a | Mean b | Difference | 90% CI | 95% CI | "
          "t 90% / 95% | Better/worse/tied | Sign p | Pairs | Decision rule | Result |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for h in r["hypotheses"]:
        res = h["result"]
        if h.get("robustness"):
            res += f"; {h['robustness']['label']}"
        if not h["tested"]:
            res += f": {h['why']}; decision rule {'met' if h['decision_rule_met'] else 'not met'} as an estimate"
        L.append(f"| {h['id']} | {h['a']} − {h['b']} | {h['n_entry_set']} / {h['n_drawn_in_set']} | "
                 f"{_stat_cells(h['main']['stats'], h['main']['n'])} | {_rule_text(h)} | {res} |")
    L += ["", "Entries of each set left out (section 7):", "",
          "| # | Not reached | An arm not run after failing in two runs |", "|---|---|---|"]
    for h in r["hypotheses"]:
        lo = h["left_out"]
        L.append(f"| {h['id']} | {len(lo['not_reached'])} | {len(lo['arm_not_run_after_two_failures'])} |")
    L += ["", "### Robustness and sensitivity", "",
          "| # | Rule | Pairs | Difference | 90% CI | 95% CI | Decision rule met |", "|---|---|---|---|---|---|---|"]
    names = {"as_zero": "missing draft scored 0", "all_arms": "entries complete for every arm",
             "paper_level": "paper-level rule"}
    for h in r["hypotheses"]:
        for rule, c in h["sensitivity"].items():
            st = c["stats"] or {}
            extra = ""
            if rule == "paper_level" and c.get("exclusions"):
                ex = c["exclusions"]
                extra = f" ({ex['facts_excluded']} of {ex['facts_total']} facts excluded)"
            L.append(f"| {h['id']} | {names[rule]}{extra} | {c['n']} | {_pp(st.get('difference'))} | "
                     f"{_ci(st.get('ci90'))} | {_ci(st.get('ci95'))} | {'yes' if c['decision_rule_met'] else 'no'} |")
    L += ["", "Margins 1.5 and 3 points (estimates only, no claim):", ""]
    for h in r["hypotheses"]:
        if h.get("margins_estimate"):
            L.append(f"- {h['id']}: 90% interval inside ±1.5: {'yes' if h['margins_estimate']['1.5'] else 'no'}; "
                     f"inside ±3: {'yes' if h['margins_estimate']['3'] else 'no'}.")
    L += ["", "Draft length beside each comparison (mean over the paired entries):", "",
          "| # | Characters a | Characters b | Claims a | Claims b |", "|---|---|---|---|---|"]
    for h in r["hypotheses"]:
        ln = h["length"]
        fmt = lambda x: "–" if x is None else f"{x:,.0f}"  # noqa: E731
        L.append(f"| {h['id']} | {fmt(ln['chars']['mean_a'])} | {fmt(ln['chars']['mean_b'])} | "
                 f"{fmt(ln['claims']['mean_a'])} | {fmt(ln['claims']['mean_b'])} |")
    L += ["", "## Secondary measures (estimates only, no claims)", "", "### Fidelity: claims judged supported",
          "", "Supported / checkable audited claims, arm minus direct reading; non-inferiority bound −1 point (lower 90% "
          "bound > −1).", "",
          "| Arm | Mean arm | Mean direct | Difference | 90% CI | 95% CI | t 90% / 95% | Better/worse/tied | Sign p | "
          "Pairs | Lower 90% > −1 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for arm, f in r["secondary"]["fidelity"].items():
        L.append(f"| {arm} | {_stat_cells(f['stats'], f['n'])} | {'yes' if f['non_inferior_estimate'] else 'no'} |")
    fmt = lambda x: "–" if x is None else f"{x:,.0f}"  # noqa: E731
    L += ["", "### Coverage restricted", "",
          "| Comparison | Facts | Pairs | Difference | 90% CI | 95% CI | Characters a / b | Claims a / b |",
          "|---|---|---|---|---|---|---|---|"]
    rnames = {"stated": "the supplied text states", "not_stated": "the supplied text does not state",
              "fulltext": "papers readable in full", "abstract": "papers readable as abstract only"}
    for comp, cells in r["secondary"]["restricted"].items():
        for key, c in cells.items():
            st = c["stats"] or {}
            ln = c["length"]
            L.append(f"| {comp.replace('-', ' − ')} | {rnames[key]} | {c['n']} | {_pp(st.get('difference'))} | "
                     f"{_ci(st.get('ci90'))} | {_ci(st.get('ci95'))} | {fmt(ln['chars']['mean_a'])} / "
                     f"{fmt(ln['chars']['mean_b'])} | {fmt(ln['claims']['mean_a'])} / {fmt(ln['claims']['mean_b'])} |")
    L += ["", "### Memory-only control by creation-era band", "",
          "| Band | Entries | Memory only | Direct reading | Memory only − direct | 95% CI | Pairs | Characters a / b |",
          "|---|---|---|---|---|---|---|---|"]
    for band, c in r["secondary"]["memory_by_era"].items():
        st = c["closedbook_minus_direct"]["stats"] or {}
        ln = c["closedbook_minus_direct"]["length"]
        L.append(f"| {band} | {c['entries']} | {_pc(c['closedbook_mean'])} | {_pc(c['direct_mean'])} | "
                 f"{_pp(st.get('difference'))} | {_ci(st.get('ci95'))} | {c['closedbook_minus_direct']['n']} | "
                 f"{fmt(ln['chars']['mean_a'])} / {fmt(ln['chars']['mean_b'])} |")
    L += ["", "## Completion and stops", "",
          "| Arm | Entries | Complete | Incomplete (papers dropped) | No draft | Failed once | Not run after two failures "
          "| Not run | Safety stops (generate / audit / score) | Facts unjudged | Mean facts conveyed | Mean characters "
          "| Mean claims |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for arm, c in r["completion"].items():
        k, s, mn = c["counts"], c["safety_stops_by_step"], r["means"][arm]
        chars = "–" if mn["chars"] is None else f"{mn['chars']:,.0f}"
        claims = "–" if mn["claims"] is None else f"{mn['claims']:.0f}"
        L.append(f"| {LABELS[arm]} | {c['entries']} | {k['complete']} | {k['incomplete']} ({c['papers_dropped']}) | "
                 f"{k['no_draft']} | {k['failed']} | {k[NOT_RUN_FINAL]} | {k['not_run']} | "
                 f"{s.get('generate', 0)} / {s.get('audit', 0)} / "
                 f"{s.get('score', 0)} | {c['facts_unjudged']} | {_pc(mn['facts_conveyed'])} | {chars} | {claims} |")
    lg = r["ledger"]
    L += ["", f"Ledger: {lg.get('calls')} new calls of the {lg.get('cap') or CALL_CAP:,} cap; "
              f"${(lg.get('cost_usd') or 0):,.2f} at list price; {lg.get('safety_stops')} safety stops. "
              f"Claude Code CLI: registered {r['cli']['registered']}; seen {', '.join(r['cli']['seen']) or '–'}.", ""]
    L += ["## Deviations", "", "From results/confirmatory/deviations.md (every section of the file):", ""]
    L += [f"- {d['heading']}" + (f": {d['first_line']}" if d.get("first_line") else "")
          for d in r.get("deviations") or []] or ["- none"]
    L.append("")
    return "\n".join(L)


def report(root: Path, out_dir: Path | None = None, allow_unfinished: bool = False) -> dict[str, Any]:
    """Collect the run, analyse it and write results/confirmatory/confirmatory.{json,md}.

    Refused while the run is unfinished and the cap is not reached (no interim analysis, section 9), unless
    `allow_unfinished` (a deviation, recorded in the output)."""
    from .runner import collect, unfinished

    root = Path(root)
    data = collect(root)
    left = unfinished(data)
    ledger = data.get("ledger") or {}
    at_cap = (ledger.get("calls") or 0) >= (ledger.get("cap") or CALL_CAP)
    if left and not at_cap and not allow_unfinished:
        raise RuntimeError(f"the run is not finished ({sum(len(v) for v in left.values())} arm results missing) and "
                           "the cap is not reached: no interim analysis")
    if left and not at_cap:
        from .guard import log_deviation, read_deviations
        log_deviation(root, "analysed before the run finished (--allow-unfinished)",
                      f"{sum(len(v) for v in left.values())} arm results had no final state and the cap was not "
                      "reached: " + "; ".join(f"{a}: {len(v)}" for a, v in left.items()) + ".")
        data["deviations"] = read_deviations(root)
    result = analyse(data)
    result["run_state"] = {"unfinished": bool(left), "at_cap": at_cap, "allow_unfinished": allow_unfinished,
                           "missing": {a: len(v) for a, v in left.items()},
                           "why": "the cap was reached" if at_cap else ("analysed unfinished (deviation)" if left
                                                                         else None),
                           "analysed_at": time.strftime("%Y-%m-%dT%H:%M:%S")}
    out_dir = Path(out_dir) if out_dir else root / RESULTS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    result = _rounded(result)
    (out_dir / "confirmatory.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out_dir / "confirmatory.md").write_text(markdown(result), encoding="utf-8")
    return result
