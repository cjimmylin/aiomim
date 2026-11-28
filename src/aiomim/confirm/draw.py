"""The draw of Study C (PROTOCOL.md, section 2), refused unless the registered protocol is in place.

    evalset.sample(n=100, seed=20261127, min_refs=2, max_refs=12, min_hpo=5, min_paragraphs=1,
                   exclude=<studies/confirmatory/excluded_mims.txt>)

over `evalset.candidates()`, written to `evalsets/confirmatory100.tsv` with the selection log in its header and the
full record (the walk, every decision, the sampler's log) in `runs/confirmatory/draw.json`.

The guard (`check_registered`) refuses the draw when

* the tag `confirmatory-protocol-v1` is missing;
* the working tree differs from the tag in `studies/confirmatory/` or `src/aiomim/confirm/` (a tracked file
  changed, added or deleted, or an untracked file present);
* `PROTOCOL.md` does not record the SHA-256 of `excluded_mims.txt` in section 11, or records another one.

The sampler is called unchanged; `evalset.qualifies` is wrapped for the call only to log the walk.
"""

from __future__ import annotations

import contextlib
import json
import logging
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from . import (DRAW_N, DRAW_SEED, EVALSET_FILE, EXCLUDED_FILE, GUARDED, MAX_REFS, MIN_HPO, MIN_PARAGRAPHS,
               MIN_REFS, PROTOCOL_FILE, RUN, TAG)

log = logging.getLogger("aiomim.confirm.draw")

COLUMNS = ["mim", "stratum", "n_refs", "n_hpo", "n_omim_paragraphs", "genes", "inheritance", "title"]
RULE = (f"evalset.sample(n={DRAW_N}, seed={DRAW_SEED}, min_refs={MIN_REFS}, max_refs={MAX_REFS}, min_hpo={MIN_HPO}, "
        f"min_paragraphs={MIN_PARAGRAPHS}, exclude=<{EXCLUDED_FILE}>)")


class DrawRefused(RuntimeError):
    """The registered protocol is not in place: no draw."""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=120)


def check_registered(root: Path, tag: str = TAG, guarded: tuple[str, ...] = GUARDED) -> dict[str, Any]:
    """The tag's commit, if the guarded paths of the working tree equal the tag; `DrawRefused` otherwise."""
    root = Path(root)
    try:
        found = _git(root, "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}")
    except (OSError, subprocess.SubprocessError) as exc:
        raise DrawRefused(f"git is not usable here ({exc}); the tag {tag} cannot be checked") from exc
    commit = found.stdout.strip()
    if found.returncode != 0 or not commit:
        raise DrawRefused(f"the tag {tag} is missing: register the protocol (commit and tag) before the draw")
    changed = _git(root, "diff", "--name-only", commit, "--", *guarded)
    if changed.returncode != 0:
        raise DrawRefused(f"git diff against {tag} failed: {changed.stderr.strip()[:300]}")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "--", *guarded)
    differ = sorted(set(changed.stdout.split()) | set(untracked.stdout.split()))
    if differ:
        raise DrawRefused(f"the working tree differs from {tag} in {', '.join(guarded)}: {', '.join(differ)}")
    return {"tag": tag, "commit": commit, "guarded": list(guarded)}


def registered_exclusion_hash(protocol_text: str) -> str | None:
    """The SHA-256 of `excluded_mims.txt` that PROTOCOL.md section 11 records, or None."""
    for line in protocol_text.splitlines():
        if "excluded_mims.txt" in line and line.lstrip().startswith("|"):
            m = re.search(r"\b[0-9a-f]{64}\b", line)
            if m:
                return m.group(0)
    return None


def check_exclusions(root: Path) -> dict[str, Any]:
    from .exclusions import read, sha256_file

    root = Path(root)
    mims = read(root)
    sha = sha256_file(root / EXCLUDED_FILE)
    recorded = registered_exclusion_hash((root / PROTOCOL_FILE).read_text(encoding="utf-8"))
    if recorded is None:
        raise DrawRefused(f"{PROTOCOL_FILE} records no SHA-256 for excluded_mims.txt (section 11)")
    if recorded != sha:
        raise DrawRefused(f"{EXCLUDED_FILE} has SHA-256 {sha}; {PROTOCOL_FILE} records {recorded}")
    return {"n": len(mims), "sha256": sha, "mims": mims}


@contextlib.contextmanager
def _logged_walk(walk: list[dict[str, Any]]):
    """`evalset.qualifies` wrapped to record each full check; nothing else changes."""
    from .. import evalset

    orig = evalset.qualifies

    def qualifies(gold, *a, **kw):
        ok, why = orig(gold, *a, **kw)
        walk.append({"mim": gold.mim, "stratum": evalset.stratum_of(gold.mim), "reason": why or None,
                     "qualifies": ok})
        return ok, why

    evalset.qualifies = qualifies
    try:
        yield
    finally:
        evalset.qualifies = orig


class _Collect(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record):
        if record.levelno >= logging.INFO:
            self.lines.append(f"{record.levelname}: {record.getMessage()}")


def write_tsv(path: Path, header: list[str], rows: list[dict[str, Any]]) -> None:
    lines = [f"# {h}" for h in header] + ["\t".join(COLUMNS)]
    lines += ["\t".join("" if r.get(c) is None else str(r.get(c)) for c in COLUMNS) for r in rows]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def draw(root: Path, *, sampler=None) -> dict[str, Any]:
    """The draw. `sampler` (tests only) replaces `evalset.sample`; the guard runs first in any case."""
    from .. import evalset
    from ..config import get_settings

    root = Path(root)
    registered = check_registered(root)
    excl = check_exclusions(root)
    out_tsv = root / EVALSET_FILE
    if out_tsv.exists():
        raise DrawRefused(f"{EVALSET_FILE} exists: the draw is made once")
    started = time.time()
    sample = sampler or evalset.sample
    exclude = frozenset(excl["mims"])
    pool = evalset.candidates() if sampler is None else []
    pool_by_stratum: dict[str, dict[str, int]] = {}
    for m in pool:
        row = pool_by_stratum.setdefault(evalset.stratum_of(m), {"candidates": 0, "excluded": 0})
        row["candidates"] += 1
        row["excluded"] += m in exclude
    walk: list[dict[str, Any]] = []
    handler = _Collect()
    logger = logging.getLogger("aiomim.evalset")
    logger.addHandler(handler)
    try:
        with _logged_walk(walk):
            rows = list(sample(n=DRAW_N, seed=DRAW_SEED, min_refs=MIN_REFS, max_refs=MAX_REFS, min_hpo=MIN_HPO,
                               min_paragraphs=MIN_PARAGRAPHS, exclude=exclude))
    finally:
        logger.removeHandler(handler)
    skipped = [line for line in handler.lines if " skipped (" in line]
    quota = {label: DRAW_N // len(evalset.STRATA) + (1 if i < DRAW_N % len(evalset.STRATA) else 0)
             for i, (label, _) in enumerate(evalset.STRATA)}
    by_stratum: dict[str, dict[str, int]] = {label: {"walked": 0, "qualified": 0, "selected": 0}
                                             for label, _ in evalset.STRATA}
    for w in walk:
        cell = by_stratum.setdefault(w["stratum"], {"walked": 0, "qualified": 0, "selected": 0})
        cell["walked"] += 1
        cell["qualified"] += bool(w["qualifies"])
    for r in rows:
        by_stratum.setdefault(r["stratum"], {"walked": 0, "qualified": 0, "selected": 0})["selected"] += 1
    reasons: dict[str, int] = {}
    for w in walk:
        if not w["qualifies"]:
            key = re.sub(r"\d+", "N", w["reason"] or "")
            reasons[key] = reasons.get(key, 0) + 1
    record = {
        "rule": RULE, "registered": registered, "exclusions": {"file": EXCLUDED_FILE, "n": excl["n"],
                                                               "sha256": excl["sha256"]},
        "pool": len(pool), "pool_after_exclusion": len([m for m in pool if m not in exclude]),
        "pool_by_stratum": pool_by_stratum, "quota": quota, "by_stratum": by_stratum,
        "walked_full_check": len(walk), "rejections": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
        "skipped_not_built": skipped, "sampler_log": handler.lines, "selected": rows, "walk": walk,
        "seconds": round(time.time() - started, 1), "drawn_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    run_dir = get_settings().runs / RUN
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "draw.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    short = {label: quota[label] - by_stratum.get(label, {}).get("selected", 0) for label in quota}
    header = [
        "Study C (studies/confirmatory/PROTOCOL.md, section 2): the confirmatory draw, made after registration.",
        f"Registered: tag {registered['tag']} at commit {registered['commit']}; the working tree equalled the tag in "
        f"{', '.join(registered['guarded'])}.",
        f"Rule: {RULE} over evalset.candidates() (phenotype entries with a gene link and HPO annotations).",
        f"Excluded: {excl['n']} MIM numbers, {EXCLUDED_FILE}, SHA-256 {excl['sha256']}.",
        "Eligibility (evalset.qualifies): phenotype entry; causal gene recorded; 2-12 cited references; >= 5 HPO "
        "phenotype annotations; >= 1 OMIM paragraph about a cited paper. 20 entries per creation-era band, each "
        "band's candidates walked in the sampler's seeded order.",
        f"Pool: {record['pool']} candidates, {record['pool_after_exclusion']} after the exclusion; "
        f"{record['walked_full_check']} checked in full; {record['seconds']} s.",
        "Per band (candidates / excluded / quota / checked / qualified / selected): " + "; ".join(
            f"{label}: {pool_by_stratum.get(label, {}).get('candidates', 0)} / "
            f"{pool_by_stratum.get(label, {}).get('excluded', 0)} / {quota[label]} / "
            f"{by_stratum[label]['walked']} / {by_stratum[label]['qualified']} / {by_stratum[label]['selected']}"
            for label, _ in evalset.STRATA) + ".",
        "Not selected, by reason: " + ("; ".join(f"{k}: {v}" for k, v in record["rejections"].items()) or "none") + ".",
        f"Skipped by the sampler (record could not be built): {len(skipped)}"
        + (": " + "; ".join(s.removeprefix("WARNING: evalset: ") for s in skipped) if skipped else "") + ".",
        ("Bands short of their quota: " + "; ".join(f"{k}: {v}" for k, v in short.items() if v) + "."
         if any(short.values()) else "Every band filled its quota."),
        "No other selection. Full record: runs/confirmatory/draw.json (not tracked).",
    ]
    write_tsv(out_tsv, header, rows)
    return record
