"""Direct reading with 150,000-character batches: the tier-B variant of Study L (docs/experiments-round3.md, R3).

The method is direct reading's (`strategies.direct`): the same writer prompt for every batch, the
same merge prompt, the same guards, and rule R2 for stopped batches. Only the reading unit
differs: the papers are read in consecutive date-ordered batches of at most `BATCH_CHARS`
characters (150,000; direct reading's is 600,000) whenever their text exceeds one unit, so a stop
removes fewer papers. An entry whose papers fit one unit is read exactly as direct reading reads
it (the same single prompt, so the same cached reply).

Run settings: `AIOMIM_DIRECT_B150_CHARS` sets the batch size (default 150,000) and
`AIOMIM_DIRECT_B150_THRESHOLD` the text above which the papers are batched (default: the batch
size). Both are recorded in `meta.direct_variant`, and the threshold in `meta.direct_batching`.
"""

from __future__ import annotations

import os
from pathlib import Path

from ..models import GeneratedEntry, Paper, Seed
from . import direct

BATCH_CHARS = int(os.environ.get("AIOMIM_DIRECT_B150_CHARS") or 150_000)
THRESHOLD_CHARS = int(os.environ.get("AIOMIM_DIRECT_B150_THRESHOLD") or BATCH_CHARS)


def run(seed: Seed, papers: list[Paper], llm, out_dir: Path) -> GeneratedEntry:
    if direct.needs_batching(papers, budget=THRESHOLD_CHARS) and direct.needs_batching(papers, budget=BATCH_CHARS):
        entry = direct.run_batched(seed, papers, llm, budget=BATCH_CHARS)
        entry.meta["direct_batching"]["threshold_chars"] = THRESHOLD_CHARS
    else:
        entry = direct.run(seed, papers, llm, out_dir)
    entry.meta["direct_variant"] = {"of": "direct", "batch_chars": BATCH_CHARS, "threshold_chars": THRESHOLD_CHARS}
    return entry
