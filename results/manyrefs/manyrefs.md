# Study L: many references, with stop handling fixed in advance

Generated 2026-11-29T03:28:39 by `python -m aiomim.manyrefs report` (design: docs/experiments-round3.md, section L). Numbers only: no curator wording, no fact list.

Measure: OMIM facts conveyed, (present + ½ partial) / judged facts, on unrepaired drafts, against fact lists frozen before any draft of the entry. Scoring rule (fixed before any run): an entry counts for a pair if both arms wrote a draft; facts about papers either arm dropped (a stopped per-paper call, R1; a stopped direct-reading batch, R2) are excluded from both arms; the share excluded is reported. Paired differences in points, percentile bootstrap 95% interval over entries (10,000 resamples, seed 7; none below 5 entries), better / worse / tied, exact two-sided sign test.

## Completion and stops

complete = draft, nothing dropped; incomplete = draft, papers dropped by stops (R1 or R2); no draft = the writer (or the merge, or every batch) was stopped; failed = an error, recorded; not run = not reached.

| Tier | Arm | complete | incomplete | no draft | failed | not run | papers dropped | stopped batches |
|---|---|---|---|---|---|---|---|---|
| A | Direct reading | 39 | 0 | 1 | 0 | 0 | 0 | 0 |
| A | Agentic curator | 39 | 0 | 1 | 0 | 0 | 0 | 0 |
| A | Evidence graph | 35 | 5 | 0 | 0 | 0 | 8 | 0 |
| A | Case table first | 36 | 4 | 0 | 0 | 0 | 6 | 0 |
| B | Direct reading | 10 | 1 | 0 | 0 | 0 | 16 | 1 |
| B | Agentic curator | 11 | 0 | 0 | 0 | 0 | 0 | 0 |
| B | Evidence graph | 1 | 10 | 0 | 0 | 0 | 33 | 0 |
| B | Case table first | 1 | 9 | 1 | 0 | 0 | 27 | 0 |
| B | Direct reading, 150,000-character batches | 7 | 4 | 0 | 0 | 0 | 104 | 4 |
| A1 | Direct reading | 1 | 0 | 3 | 0 | 0 | 0 | 0 |
| A1 | Agentic curator | 2 | 0 | 2 | 0 | 0 | 0 | 0 |
| A1 | Evidence graph | 0 | 4 | 0 | 0 | 0 | 37 | 0 |
| A1 | Case table first | 0 | 3 | 1 | 0 | 0 | 25 | 0 |

## Primary: tier A, each design minus direct reading (pairwise, paper-level)

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 39 | 37.1 | 37.8 | -0.7 | [-1.8, +0.2] | 12 / 18 / 9 | 0.362 | 0.0 |
| Evidence graph − Direct reading | 39 | 39.7 | 37.8 | +1.9 | [+1.1, +2.8] | 27 / 5 / 7 | 0.000 | 0.0 |
| Case table first − Direct reading | 39 | 39.7 | 37.8 | +1.9 | [+0.9, +2.9] | 27 / 7 / 5 | 0.001 | 0.0 |

## Interaction with entry size: tier A's difference minus the same on Study M's 93 small entries

Small entries: Study M's main-setting cells (unrepaired), read from its files; interval from resampling both sets independently (10,000 resamples, seed 7).

| Design | tier A n | tier A mean (pp) | small n | small mean (pp) | interaction (pp) | 95% CI | small-entry source |
|---|---|---|---|---|---|---|---|
| Agentic curator | 39 | -0.7 | 93 | -0.7 | -0.0 | [-1.3, +1.1] | results/matched93/matched93.json |
| Evidence graph | 39 | +1.9 | 93 | -0.6 | +2.5 | [+1.2, +3.8] | results/matched93/matched93.json |
| Case table first | 39 | +1.9 | 93 | -1.9 | +3.8 | [+2.2, +5.3] | results/matched93/matched93.json |

## Tier B (descriptive; no test; intervals indicative only)

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | facts excluded % |
|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 11 | 37.9 | 38.1 | -0.2 | [-2.8, +2.0] | 4 / 5 / 2 | 0.0 |
| Evidence graph − Direct reading | 11 | 40.2 | 36.7 | +3.5 | [-0.7, +8.0] | 7 / 3 / 1 | 1.7 |
| Case table first − Direct reading | 10 | 39.9 | 37.0 | +2.9 | [-0.4, +7.1] | 7 / 1 / 2 | 2.0 |
| Direct reading, 150,000-character batches − Direct reading | 11 | 40.1 | 35.5 | +4.7 | [+0.1, +10.1] | 6 / 4 / 1 | 12.8 |
| Agentic curator − Direct reading, 150,000-character batches | 11 | 35.1 | 40.1 | -5.0 | [-9.9, -1.4] | 2 / 7 / 2 | 12.8 |
| Evidence graph − Direct reading, 150,000-character batches | 11 | 37.8 | 38.4 | -0.6 | [-6.3, +3.3] | 6 / 3 / 2 | 14.6 |
| Case table first − Direct reading, 150,000-character batches | 10 | 39.9 | 39.3 | +0.6 | [-1.3, +2.5] | 5 / 2 / 3 | 2.0 |

Per pair and entry (tier B): facts excluded / facts, papers excluded.

| Pair | 603075 | 222100 | 273300 | 312750 | 607485 | 105400 | 256700 | 105830 | 105550 | 266600 | 125310 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| agent-direct | 0/33, 0p | 0/132, 0p | 0/67, 0p | 0/286, 0p | 0/370, 0p | 0/216, 0p | 0/50, 0p | 0/72, 0p | 0/76, 16p | 0/42, 0p | 0/261, 0p |
| kg-direct | 0/33, 2p | 0/132, 8p | 0/67, 0p | 0/286, 4p | 0/370, 1p | 0/216, 3p | 0/50, 3p | 0/72, 2p | 0/76, 16p | 9/42, 4p | 19/261, 2p |
| cohort-direct | 0/33, 2p | 0/132, 7p | 0/67, 0p | 0/286, 4p | 0/370, 1p | – | 0/50, 2p | 0/72, 2p | 0/76, 16p | 9/42, 4p | 19/261, 2p |
| direct_b150-direct | 0/33, 5p | 0/132, 0p | 0/67, 0p | 0/286, 0p | 0/370, 0p | 206/216, 93p | 0/50, 0p | 0/72, 3p | 0/76, 16p | 0/42, 3p | 0/261, 0p |
| agent-direct_b150 | 0/33, 5p | 0/132, 0p | 0/67, 0p | 0/286, 0p | 0/370, 0p | 206/216, 93p | 0/50, 0p | 0/72, 3p | 0/76, 0p | 0/42, 3p | 0/261, 0p |
| kg-direct_b150 | 0/33, 5p | 0/132, 8p | 0/67, 0p | 0/286, 4p | 0/370, 1p | 206/216, 93p | 0/50, 3p | 0/72, 3p | 0/76, 4p | 9/42, 5p | 19/261, 2p |
| cohort-direct_b150 | 0/33, 5p | 0/132, 7p | 0/67, 0p | 0/286, 4p | 0/370, 1p | – | 0/50, 2p | 0/72, 3p | 0/76, 3p | 9/42, 5p | 19/261, 2p |

## The round-2 A1 entries under R2 and the scoring rule (separate row, descriptive)

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | facts excluded % |
|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 1 | 51.5 | 52.3 | -0.8 | – | 0 / 1 / 0 | 0.0 |
| Evidence graph − Direct reading | 1 | 39.9 | 52.3 | -12.4 | – | 0 / 1 / 0 | 0.0 |
| Case table first − Direct reading | 1 | 49.6 | 52.3 | -2.6 | – | 0 / 1 / 0 | 0.0 |

## Secondary

Facts the supplied text states (tier A):

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 36 | 88.5 | 91.6 | -3.1 | [-7.0, +0.0] | 9 / 13 / 14 | 0.523 | 0.0 |
| Evidence graph − Direct reading | 36 | 95.8 | 91.6 | +4.2 | [+2.2, +6.3] | 21 / 3 / 12 | 0.000 | 0.0 |
| Case table first − Direct reading | 36 | 94.0 | 91.6 | +2.5 | [+0.2, +5.0] | 16 / 8 / 12 | 0.152 | 0.0 |

Tier A split at its median supplied characters (61,781):

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − direct, at or below the median | 20 | 39.7 | 40.3 | -0.6 | [-2.2, +0.5] | 6 / 9 / 5 | 0.607 | 0.0 |
| Evidence graph − direct, at or below the median | 20 | 42.2 | 40.3 | +1.8 | [+1.1, +2.7] | 16 / 1 / 3 | 0.000 | 0.0 |
| Case table first − direct, at or below the median | 20 | 42.3 | 40.3 | +2.0 | [+1.1, +2.9] | 16 / 2 / 2 | 0.001 | 0.0 |
| Agentic curator − direct, above the median | 19 | 34.4 | 35.1 | -0.8 | [-2.3, +0.3] | 6 / 9 / 4 | 0.607 | 0.0 |
| Evidence graph − direct, above the median | 19 | 37.1 | 35.1 | +2.0 | [+0.6, +3.5] | 11 / 4 / 4 | 0.118 | 0.0 |
| Case table first − direct, above the median | 19 | 36.9 | 35.1 | +1.8 | [+0.0, +3.8] | 11 / 5 / 3 | 0.210 | 0.0 |

## Sensitivity (tier A)

Entry-level rule: entries every arm completed with nothing dropped (35).

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 35 | 37.6 | 38.4 | -0.8 | [-2.0, +0.1] | 10 / 17 / 8 | 0.248 | 0.0 |
| Evidence graph − Direct reading | 35 | 40.3 | 38.4 | +1.9 | [+1.0, +2.9] | 24 / 5 / 6 | 0.001 | 0.0 |
| Case table first − Direct reading | 35 | 40.3 | 38.4 | +1.9 | [+0.9, +3.0] | 24 / 6 / 5 | 0.001 | 0.0 |

A missing draft counted as zero (every entry where at least one arm of the pair wrote a draft):

| Comparison | n | arm % | baseline % | difference (pp) | 95% CI | better / worse / tied | sign p | facts excluded % |
|---|---|---|---|---|---|---|---|---|
| Agentic curator − Direct reading | 39 | 37.1 | 37.8 | -0.7 | [-1.8, +0.2] | 12 / 18 / 9 | 0.362 | 0.0 |
| Evidence graph − Direct reading | 40 | 40.0 | 36.8 | +3.2 | [+1.3, +6.2] | 28 / 5 / 7 | 0.000 | 0.0 |
| Case table first − Direct reading | 40 | 40.0 | 36.8 | +3.2 | [+1.1, +6.3] | 28 / 7 / 5 | 0.001 | 0.0 |

## Cost (new calls and list price of the new calls; wall time)

| Tier / arm | entries | new calls | per entry | list price new | per entry | as if all fresh | wall h |
|---|---|---|---|---|---|---|---|
| A/_setup | 40 | 803 | 20.1 | $23.24 | $0.58 | $23.24 | 0.80 |
| A/agent | 40 | 479 | 12.0 | $44.57 | $1.11 | $44.68 | 2.81 |
| A/cohort | 40 | 1947 | 48.7 | $101.01 | $2.53 | $104.64 | 3.15 |
| A/direct | 40 | 487 | 12.2 | $35.36 | $0.88 | $35.36 | 1.76 |
| A/kg | 40 | 1898 | 47.5 | $95.06 | $2.38 | $100.73 | 2.95 |
| A1/agent | 4 | 0 | 0.0 | $0.00 | $0.00 | $0.81 | 0.00 |
| A1/cohort | 4 | 0 | 0.0 | $0.00 | $0.00 | $1.07 | 0.00 |
| A1/direct | 4 | 0 | 0.0 | $0.00 | $0.00 | $17.59 | 0.00 |
| A1/kg | 4 | 0 | 0.0 | $0.00 | $0.00 | $1.46 | 0.00 |
| B/_setup | 11 | 284 | 25.8 | $9.27 | $0.84 | $9.27 | 0.42 |
| B/agent | 11 | 170 | 15.5 | $27.63 | $2.51 | $27.65 | 1.56 |
| B/cohort | 11 | 1086 | 98.7 | $75.73 | $6.88 | $79.83 | 1.97 |
| B/direct | 11 | 178 | 16.2 | $27.24 | $2.48 | $27.24 | 0.82 |
| B/direct_b150 | 11 | 194 | 17.6 | $36.73 | $3.34 | $36.84 | 0.79 |
| B/kg | 11 | 1177 | 107.0 | $79.50 | $7.23 | $79.50 | 1.98 |

Ledger: 8973 new calls of the 13000 cap, $568.56 list price, 84 safety stops, 0 refusals, 1 errors, 0 usage-limit hits.

## Decisions made in the code where the design is silent (fixed before any run)

- Variant arm: direct reading with 150,000-character batches batches any entry whose papers exceed 150,000 characters (threshold = batch size, as direct reading's 600,000 is both); an entry within one unit is read exactly as direct reading reads it. Setting AIOMIM_DIRECT_B150_THRESHOLD=600000 would batch only above 600,000 (the variant would then equal direct reading on most tier-B entries).
- R2 covers stops only: a direct-reading batch that failed for another reason (an error, an empty partial entry twice) still leaves no draft, and a merge that failed for another reason still concatenates the partial entries, as before R2.
- Scoring: the scorer's reworded retry of a judge reply (facts.map_covering) is not sent after a stopped reply; those facts stay unjudged. Every other scoring request is as in Study M.
- Entries already used: data rows of evalsets/*.tsv, the round-2 shortlist in largeft8.tsv's header, and MIM folders under runs/ (266 MIM numbers at the tier-A draw; the design's text says 297).
- Tier B, step 1: 273300 (290,519 supplied characters in round 2) is taken as one of the four round-2 entries selected but not run, although later tier-B entries need 300,000.
- A1 row: agent, kg and cohort keep their round-2 drafts (copied, unrepaired); direct reading is regenerated under R2 from the cache, new calls allowed only for a merge; all four are rescored with the frozen lists (new calls only where a draft is new). No availability judgements, so A1 is not in the stated-facts analysis.
