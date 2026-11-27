# Study L: many references, with stop handling fixed in advance

Generated 2026-11-27T17:44:39 by `python -m aiomim.manyrefs report` (design: docs/experiments-round3.md, section L). Numbers only: no curator wording, no fact list.

**Run incomplete: 9 of 231 arm-entry cells scored; the figures below cover what finished.**

Measure: OMIM facts conveyed, (present + ½ partial) / judged facts, on unrepaired drafts, against fact lists frozen before any draft of the entry. Scoring rule (fixed before any run): an entry counts for a pair if both arms wrote a draft; facts about papers either arm dropped (a stopped per-paper call, R1; a stopped direct-reading batch, R2) are excluded from both arms; the share excluded is reported. Paired differences in points, percentile bootstrap 95% interval over entries (10,000 resamples, seed 7; none below 5 entries), better / worse / tied, exact two-sided sign test.

## Completion and stops

complete = draft, nothing dropped; incomplete = draft, papers dropped by stops (R1 or R2); no draft = the writer (or the merge, or every batch) was stopped; failed = an error, recorded; not run = not reached.

| Tier | Arm | complete | incomplete | no draft | failed | not run | papers dropped | stopped batches |
|---|---|---|---|---|---|---|---|---|
| A | Direct reading | 1 | 0 | 0 | 0 | 39 | 0 | 0 |
| A | Agentic curator | 1 | 0 | 0 | 0 | 39 | 0 | 0 |
| A | Evidence graph | 1 | 0 | 0 | 0 | 39 | 0 | 0 |
| A | Case table first | 1 | 0 | 0 | 0 | 39 | 0 | 0 |
| B | Direct reading | 1 | 0 | 0 | 0 | 10 | 0 | 0 |
| B | Agentic curator | 1 | 0 | 0 | 0 | 10 | 0 | 0 |
| B | Evidence graph | 0 | 1 | 0 | 0 | 10 | 2 | 0 |
| B | Case table first | 0 | 1 | 0 | 0 | 10 | 2 | 0 |
| B | Direct reading, 150,000-character batches | 0 | 1 | 0 | 0 | 10 | 5 | 1 |
| A1 | Direct reading | 0 | 0 | 0 | 0 | 4 | 0 | 0 |
| A1 | Agentic curator | 0 | 0 | 0 | 0 | 4 | 0 | 0 |
| A1 | Evidence graph | 0 | 0 | 0 | 0 | 4 | 0 | 0 |
| A1 | Case table first | 0 | 0 | 0 | 0 | 4 | 0 | 0 |

## Primary: tier A, each design minus direct reading (pairwise, paper-level)

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 1 | 58.6 | 58.6 | +0.0 | – | 0 / 0 / 1 | – | 0.0 |
| Evidence graph − Direct reading | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |
| Case table first − Direct reading | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |

## Interaction with entry size: tier A's difference minus the same on Study M's 93 small entries

Small entries: Study M's main-setting cells (unrepaired), read from its files; interval from resampling both sets independently (10,000 resamples, seed 7).

| Design | tier A n | tier A mean (pp) | small n | small mean (pp) | interaction (pp) | 95% CI | small-entry source |
|---|---|---|---|---|---|---|---|
| Agentic curator | 1 | +0.0 | 72 | -0.5 | +0.5 | – | runs/matched93 (per-entry files; Study M's result file does not exist yet) |
| Evidence graph | 1 | +10.2 | 72 | -0.2 | +10.3 | – | runs/matched93 (per-entry files; Study M's result file does not exist yet) |
| Case table first | 1 | +10.2 | 72 | -1.1 | +11.3 | – | runs/matched93 (per-entry files; Study M's result file does not exist yet) |

## Tier B (descriptive; no test; intervals indicative only)

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | facts excluded % |
|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |
| Evidence graph − Direct reading | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |
| Case table first − Direct reading | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |
| Direct reading, 150,000-character batches − Direct reading | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |
| Agentic curator − Direct reading, 150,000-character batches | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |
| Evidence graph − Direct reading, 150,000-character batches | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |
| Case table first − Direct reading, 150,000-character batches | 1 | 43.9 | 43.9 | +0.0 | – | 0 / 0 / 1 | 0.0 |

Per pair and entry (tier B): facts excluded / facts, papers excluded.

| Pair | 603075 | 222100 | 273300 | 312750 | 607485 | 105400 | 256700 | 105830 | 105550 | 266600 | 125310 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| agent-direct | 0/33, 0p | – | – | – | – | – | – | – | – | – | – |
| kg-direct | 0/33, 2p | – | – | – | – | – | – | – | – | – | – |
| cohort-direct | 0/33, 2p | – | – | – | – | – | – | – | – | – | – |
| direct_b150-direct | 0/33, 5p | – | – | – | – | – | – | – | – | – | – |
| agent-direct_b150 | 0/33, 5p | – | – | – | – | – | – | – | – | – | – |
| kg-direct_b150 | 0/33, 5p | – | – | – | – | – | – | – | – | – | – |
| cohort-direct_b150 | 0/33, 5p | – | – | – | – | – | – | – | – | – | – |

## The round-2 A1 entries under R2 and the scoring rule (separate row, descriptive)

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | facts excluded % |
|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 0 | – | – | – | – | – | – |
| Evidence graph − Direct reading | 0 | – | – | – | – | – | – |
| Case table first − Direct reading | 0 | – | – | – | – | – | – |

## Secondary

Facts the supplied text states (tier A):

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 1 | 78.9 | 78.9 | +0.0 | – | 0 / 0 / 1 | – | 0.0 |
| Evidence graph − Direct reading | 1 | 91.1 | 78.9 | +12.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |
| Case table first − Direct reading | 1 | 91.1 | 78.9 | +12.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |

Tier A split at its median supplied characters (77,936):

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − direct, at or below the median | 1 | 58.6 | 58.6 | +0.0 | – | 0 / 0 / 1 | – | 0.0 |
| Evidence graph − direct, at or below the median | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |
| Case table first − direct, at or below the median | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |
| Agentic curator − direct, above the median | 0 | – | – | – | – | – | – | – |
| Evidence graph − direct, above the median | 0 | – | – | – | – | – | – | – |
| Case table first − direct, above the median | 0 | – | – | – | – | – | – | – |

## Sensitivity (tier A)

Entry-level rule: entries every arm completed with nothing dropped (1).

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 1 | 58.6 | 58.6 | +0.0 | – | 0 / 0 / 1 | – | 0.0 |
| Evidence graph − Direct reading | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |
| Case table first − Direct reading | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |

A missing draft counted as zero (every entry where at least one arm of the pair wrote a draft):

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 1 | 58.6 | 58.6 | +0.0 | – | 0 / 0 / 1 | – | 0.0 |
| Evidence graph − Direct reading | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |
| Case table first − Direct reading | 1 | 68.8 | 58.6 | +10.2 | – | 1 / 0 / 0 | 1.000 | 0.0 |

## Cost (new calls and list price of the new calls; wall time)

| Tier / arm | entries | new calls | per entry | list price new | per entry | as if all fresh | wall h |
|---|---|---|---|---|---|---|---|
| A/_setup | 1 | 17 | 17.0 | $0.46 | $0.46 | $0.46 | 0.02 |
| A/agent | 1 | 10 | 10.0 | $1.17 | $1.17 | $1.17 | 0.08 |
| A/cohort | 1 | 58 | 58.0 | $2.78 | $2.78 | $2.78 | 0.09 |
| A/direct | 1 | 10 | 10.0 | $0.79 | $0.79 | $0.79 | 0.04 |
| A/kg | 1 | 58 | 58.0 | $2.58 | $2.58 | $2.58 | 0.08 |
| B/_setup | 1 | 6 | 6.0 | $0.19 | $0.19 | $0.19 | 0.05 |
| B/agent | 1 | 5 | 5.0 | $1.82 | $1.82 | $1.84 | 0.11 |
| B/cohort | 1 | 91 | 91.0 | $6.18 | $6.18 | $6.20 | 0.16 |
| B/direct | 1 | 6 | 6.0 | $1.55 | $1.55 | $1.55 | 0.05 |
| B/direct_b150 | 1 | 9 | 9.0 | $2.58 | $2.58 | $2.60 | 0.04 |
| B/kg | 1 | 92 | 92.0 | $6.01 | $6.01 | $6.01 | 0.16 |

Ledger: 362 new calls of the 13000 cap, $26.11 list price, 5 safety stops, 0 refusals, 0 errors, 0 usage-limit hits.

## Decisions made in the code where the design is silent (fixed before any run)

- Variant arm: direct reading with 150,000-character batches batches any entry whose papers exceed 150,000 characters (threshold = batch size, as direct reading's 600,000 is both); an entry within one unit is read exactly as direct reading reads it. Setting AIOMIM_DIRECT_B150_THRESHOLD=600000 would batch only above 600,000 (the variant would then equal direct reading on most tier-B entries).
- R2 covers stops only: a direct-reading batch that failed for another reason (an error, an empty partial entry twice) still leaves no draft, and a merge that failed for another reason still concatenates the partial entries, as before R2.
- Scoring: the scorer's reworded retry of a judge reply (facts.map_covering) is not sent after a stopped reply; those facts stay unjudged. Every other scoring request is as in Study M.
- Entries already used: data rows of evalsets/*.tsv, the round-2 shortlist in largeft8.tsv's header, and MIM folders under runs/ (266 MIM numbers at the tier-A draw; the design's text says 297).
- Tier B, step 1: 273300 (290,519 supplied characters in round 2) is taken as one of the four round-2 entries selected but not run, although later tier-B entries need 300,000.
- A1 row: agent, kg and cohort keep their round-2 drafts (copied, unrepaired); direct reading is regenerated under R2 from the cache, new calls allowed only for a merge; all four are rescored with the frozen lists (new calls only where a draft is new). No availability judgements, so A1 is not in the stated-facts analysis.
