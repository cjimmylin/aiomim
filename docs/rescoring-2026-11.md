# Re-scoring under the fixed fact judge (29–30 November 2026)

## Cause

Until 27 November 2026, `facts.map_covering` re-asked a judge reply that had failed, with a note appended about
covering every fact number. It did this also when the model's safety filter had stopped the reply. That breaks the
rule that a stopped reply is never retried with a changed prompt. Commit `3ee3d04` fixed it: a stopped judge reply is
now final, and its facts stay unjudged (`docs/experiments-round3.md`, "Deviations and findings before the runs").

`map_covering` serves three judges: the facts-conveyed marks (`MARK_SYSTEM`, `MARK_WHOLE_SYSTEM`), the availability
judgement of the gap analyses (`GAPS_SYSTEM`) and the conveyed-facts recheck against the other papers
(`GAPS_OTHER_SYSTEM`). A result can only move where the first reply to one of these prompts was stopped and the
reworded retry then produced verdicts.

## Method

No model call was made. Scratch tooling (not committed) wrapped every `aiomim.llm.LLM` in a backend that cannot call
the model (a cache miss raises and is counted, as `strategies/direct_complete.cache_only` does), blocked every
outbound socket, and read paper text through the project's cache-only source layer
(`openai_study.bundle._cache_only_sources`). That layer was needed because the full-text responses in the HTTP cache
are older than the 7-day re-fetch window of `sources/fulltext.py`, so `aiomim gaps` run as is would go to the
network for the papers' text. The wrapper around `map_covering` looked up every first-attempt judge prompt in the
cache before the fixed scorer ran. For each stopped or missing one, it recorded the run, entry, strategy, paragraph
key and what the pre-fix scorer would have done (the reworded retry's cache key and reply).

Replayed with the fixed code and compared with the stored judgements, nothing written:

| What | Scope | Scored drafts or analyses | Result |
|---|---|---|---|
| Facts-conveyed marks, cited and whole-draft scope, and judge replicates (`judge_j1`, `judge_j2`) | every entry folder of `omim100`, `ablation40`, `omim100_secondhand`, `omim100_guided`, `omim100_reconciled`, `recent`, `large12`, `replicate30_r1`–`r3` (each under its own replicate salt), `direct_improve`, `largeft`, `padding/P0`–`P2`, `matched93`, `manyrefs`, `confirmatory`, and the pilots `ablation_pilot`, `direct_improve_pilot`, `recommended_smoke` | 4,059 | all identical (fact id, status, note) |
| Second-hand check (`secondhand_check_omim100`): abstract-only and second-hand drafts, and the before-repair full-text draft rebuilt from the cache | 46 entries | 138 | all identical |
| Experiment B (`external`): published systems' outputs, cited and whole, and the comparison strategies' whole-draft scores | 6 systems, `_baselines` | 82 | all identical (STORM: no output, not scored) |
| Availability (stored judgements hidden, so every one was judged again from the cache), `gaps --frozen` for direct, kg, agent, cohort, and `gaps --conveyed` for direct | `omim100` | 474 availability records, 394 gap analyses, 97 conveyed analyses | all identical to `data/gold_facts/avail`, the entries' `gold_facts.json`, `gaps.*.frozen.json` and `gaps.direct.conveyed.json` |

Totals: 22,403 first-attempt judge prompts looked up, all in the cache. These are 16,897 distinct prompts, 9,706 of
them in the runs before Studies M, L and C. There were 0 cache misses and 0 network attempts.

`compare --by-availability`, Experiment B's availability restriction and the audit-stress analyses make no judge
call through `map_covering`. They read the stored marks and availability above, which reproduce exactly. The audit
stress test's own judges call `llm.map` without a retry.

## Stopped judge replies, by run, entry and paragraph

| Run | Entry | Judge | Paragraph (key prefix) | Facts | Reworded retry (pre-fix) | Before the fix | After the fix |
|---|---|---|---|---|---|---|---|
| `omim100` (gap / availability analyses) | 621068 | availability | `ac5a8d6f3e89` | 31 | also stopped | unjudged | unjudged |
| `omim100` (gap / availability analyses) | 609296 | availability | `9077e3ca0c12` | 19 | also stopped | unjudged | unjudged |

The availability judgement is shared by every strategy. These two replies are read in the frozen gap analyses of kg,
agent and cohort for 621068, and of kg and cohort for 609296. These are the strategies with a draft for those
entries: the direct-reading writer was stopped on both, and the agent on 609296. Neither entry is in the main
comparison's 93, and neither is in the conveyed-facts analysis (direct reading only).

Every other run had no stopped first-attempt judge reply: no facts-conveyed mark in any experiment and no
conveyed-facts recheck was ever stopped. The stored scores agree. No stored mark has `mark_attempts` above 1, and
`n_mark_retries` is 0 in all 5,109 files that carry it. All 1,466 stored availability records have `attempts` 1. All
385 conveyed rechecks have `other_attempts` 1.

On the figure of 46 stopped judge calls (commit `3ee3d04`, `docs/experiments-round3.md`): this replay finds 2 stopped
first-attempt judge prompts. With their 2 stopped retries, that makes 4 stopped cache entries of the gap-verdict
shape. The model cache holds 359 stopped replies in all. None has the facts-conveyed or fact-split shape. The other
`verdicts`-shaped stops are 32 audit replies (claim verdicts) and 20 empty replies, which no first-attempt or retry
prompt of any scoring above requests. The 46 is therefore not a count of stopped `map_covering` replies used by the
experiments. Its basis could not be reconstructed.

## What changed

Nothing in `results/`: no run had a judgement that came from a retry after a stop. So no results file was
regenerated. Regenerating them would reproduce the stored files, as the replay shows.

`paper/materials/experimental_log.md`, rebuilt with `PYTHONPATH=src python3 paper/build_log.py`:

| Section | Row | Old → new | Cause |
|---|---|---|---|
| 4.5 (new) | re-scoring note | added | this re-scoring |
| 13. Total model usage | cached model calls | 45,291 → 67,284 | recounted from the model cache at build time; the cache grew with Studies M, L and C since the log was last built; unrelated to the judge fix |
| 13. Total model usage | input tokens | 338 → 509 million | as above |
| 13. Total model usage | output tokens | 82 → 121 million | as above |
| 13. Total model usage | list price | $3,587 → $5,133 | as above |

No other number in the log changes. Largest change in a headline figure (the main comparison's facts conveyed, the
paired differences, the hidden-full-text effect, the arms that improve on direct reading): 0.0 points.
