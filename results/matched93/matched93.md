# Study M: matched settings on the main comparison's entries

Design: docs/experiments-round3.md, section M. Run `matched93`, 93 entries (the entries of run `omim100` complete for every strategy). Every draft is scored before the audit's repair round: direct reading, the agentic curator and the main evidence-graph and case-table drafts are the main run's, rebuilt from the cache; the other cells are new. OMIM facts conveyed is (present + ½ partial) / judged facts on the frozen fact lists, mean over entries. Differences are in percentage points, paired over entries, with a 95% percentile bootstrap interval (10,000 resamples, seed 7), entries better / worse / tied and the exact two-sided sign test. † fewer than 20 entries: the interval is unreliable (none below 5).

## Primary: matched minus direct reading

Pairwise completion: the entries on which both arms wrote a draft (an incomplete draft, with a paper dropped by a stopped extraction call, is kept as scored). Holm adjustment across the two comparisons.

| Comparison | Matched | Direct reading | Difference | 95% CI | Better/worse/tied | Sign p | Entries | Holm p | Incomplete drafts included |
|---|---|---|---|---|---|---|---|---|---|
| Evidence graph, matched − direct reading | 49.0 | 49.1 | -0.1 | -1.1 to +0.8 | 38/37/18 | 1.000 | 93 | 1.000 | 2 / 0 |
| Case table, matched − direct reading | 48.1 | 49.1 | -0.9 | -2.2 to +0.3 | 38/47/8 | 0.386 | 93 | 0.771 | 3 / 0 |

## The 2 × 2 per strategy

Extraction effort (medium = the main run's, high = the writer's) by synopsis source (rule, or the writer; for the case table the writer also chooses the inheritance). Entries on which all four cells wrote a draft. Effort = high minus medium averaged over the two synopsis settings; synopsis = writer minus rule averaged over the two efforts; interaction = (high − medium with the writer) − (high − medium by rule).

### Evidence graph: OMIM facts conveyed (93 entries)

| | Synopsis by rule | Synopsis by the writer | Mean |
|---|---|---|---|
| Medium-effort extraction | 48.5 | 48.7 | 48.6 |
| High-effort extraction | 49.4 | 49.0 | 49.2 |
| Mean | 49.0 | 48.8 | |

| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |
|---|---|---|---|---|---|
| Effort | +0.6 | -0.3 to +1.5 | 55/30/8 | 0.009 | 93 |
| Synopsis | -0.2 | -0.5 to +0.2 | 37/45/11 | 0.440 | 93 |
| Interaction | -0.6 | -1.2 to -0.0 | 31/47/15 | 0.089 | 93 |

### Evidence graph: Clinical synopsis HPO F1, exact (93 entries)

| | Synopsis by rule | Synopsis by the writer | Mean |
|---|---|---|---|
| Medium-effort extraction | 34.6 | 35.2 | 34.9 |
| High-effort extraction | 33.7 | 33.9 | 33.8 |
| Mean | 34.2 | 34.6 | |

| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |
|---|---|---|---|---|---|
| Effort | -1.0 | -2.1 to +0.0 | 29/50/14 | 0.024 | 93 |
| Synopsis | +0.4 | -0.4 to +1.3 | 41/40/12 | 1.000 | 93 |
| Interaction | -0.4 | -1.5 to +0.6 | 37/35/21 | 0.906 | 93 |

### Evidence graph: Clinical synopsis HPO F1, hierarchical (93 entries)

| | Synopsis by rule | Synopsis by the writer | Mean |
|---|---|---|---|
| Medium-effort extraction | 54.7 | 55.0 | 54.9 |
| High-effort extraction | 54.1 | 54.2 | 54.2 |
| Mean | 54.4 | 54.6 | |

| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |
|---|---|---|---|---|---|
| Effort | -0.7 | -1.6 to +0.2 | 31/50/12 | 0.045 | 93 |
| Synopsis | +0.2 | -0.6 to +1.0 | 36/28/29 | 0.382 | 93 |
| Interaction | -0.2 | -1.1 to +0.6 | 33/26/34 | 0.435 | 93 |

### Case table first: OMIM facts conveyed (93 entries)

| | Synopsis by rule | Synopsis by the writer | Mean |
|---|---|---|---|
| Medium-effort extraction | 47.2 | 46.8 | 47.0 |
| High-effort extraction | 47.9 | 48.1 | 48.0 |
| Mean | 47.6 | 47.4 | |

| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |
|---|---|---|---|---|---|
| Effort | +1.1 | +0.3 to +1.8 | 56/33/4 | 0.019 | 93 |
| Synopsis | -0.1 | -0.4 to +0.2 | 39/45/9 | 0.586 | 93 |
| Interaction | +0.6 | -0.1 to +1.3 | 49/35/9 | 0.156 | 93 |

### Case table first: Clinical synopsis HPO F1, exact (93 entries)

| | Synopsis by rule | Synopsis by the writer | Mean |
|---|---|---|---|
| Medium-effort extraction | 34.0 | 34.2 | 34.1 |
| High-effort extraction | 32.9 | 33.6 | 33.2 |
| Mean | 33.4 | 33.9 | |

| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |
|---|---|---|---|---|---|
| Effort | -0.9 | -2.5 to +0.7 | 35/44/14 | 0.368 | 93 |
| Synopsis | +0.4 | -0.4 to +1.3 | 37/36/20 | 1.000 | 93 |
| Interaction | +0.4 | -0.9 to +1.6 | 35/33/25 | 0.904 | 93 |

### Case table first: Clinical synopsis HPO F1, hierarchical (93 entries)

| | Synopsis by rule | Synopsis by the writer | Mean |
|---|---|---|---|
| Medium-effort extraction | 53.7 | 53.9 | 53.8 |
| High-effort extraction | 52.6 | 53.7 | 53.2 |
| Mean | 53.2 | 53.8 | |

| Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries |
|---|---|---|---|---|---|
| Effort | -0.7 | -2.2 to +0.6 | 35/48/10 | 0.188 | 93 |
| Synopsis | +0.7 | -0.2 to +1.5 | 34/21/38 | 0.105 | 93 |
| Interaction | +0.7 | -0.4 to +1.9 | 30/22/41 | 0.332 | 93 |

## Secondary

### The primary comparisons on the facts the supplied text states

| Comparison | Matched | Direct reading | Difference | 95% CI | Better/worse/tied | Sign p | Entries |
|---|---|---|---|---|---|---|---|
| Evidence graph, matched − direct reading | 94.8 | 94.4 | +0.4 | -1.1 to +1.9 | 33/16/40 | 0.021 | 89 |
| Case table, matched − direct reading | 92.9 | 94.4 | -1.5 | -3.1 to +0.1 | 22/27/40 | 0.568 | 89 |

### Within the access groups of log 2.9 (observational)

Entries grouped by the share of their OMIM references readable as full text. OMIM facts conveyed.

| Comparison | Access group | Difference | 95% CI | Better/worse/tied | Sign p | Entries |
|---|---|---|---|---|---|---|
| Evidence graph, matched − direct reading | no full text (abstracts only) | +0.1 | -0.7 to +0.8 | 15/17/14 | 0.860 | 46 |
| Evidence graph, matched − direct reading | under half full text | -0.5 | -2.3 to +1.3 | 10/13/2 | 0.678 | 25 |
| Evidence graph, matched − direct reading | half or more full text | -1.1 | -4.1 to +1.1 | 12/7/2 | 0.359 | 21 |
| Evidence graph, matched − direct reading | all full text | +21.4 † | – | 1/0/0 | 1.000 | 1 |
| Case table, matched − direct reading | no full text (abstracts only) | +0.9 | +0.0 to +1.8 | 26/15/5 | 0.117 | 46 |
| Case table, matched − direct reading | under half full text | -2.5 | -4.6 to -0.5 | 8/15/2 | 0.210 | 25 |
| Case table, matched − direct reading | half or more full text | -4.4 | -7.8 to -1.4 | 3/17/1 | 0.003 | 21 |
| Case table, matched − direct reading | all full text | +25.0 † | – | 1/0/0 | 1.000 | 1 |

## Bridge to the paper: matched minus main

On the 38 entries the ablation (run `ablation40`) compared, and on the other 55. Unrepaired drafts from this study; post-repair from the drafts and scores stored by the ablation. OMIM facts conveyed.

| Comparison | Entries | Drafts | Difference | 95% CI | Better/worse/tied | Sign p | n |
|---|---|---|---|---|---|---|---|
| Evidence graph, matched − evidence graph, main | ablation (38) | unrepaired | +0.6 | -0.7 to +1.9 | 17/13/8 | 0.585 | 38 |
| Evidence graph, matched − evidence graph, main | ablation (38) | post-repair (stored) | +0.8 | -0.5 to +2.1 | 18/12/8 | 0.362 | 38 |
| Evidence graph, matched − evidence graph, main | other (55) | unrepaired | +0.4 | -0.9 to +1.5 | 26/20/9 | 0.461 | 55 |
| Case table, matched − case table, main | ablation (38) | unrepaired | +2.3 | +1.5 to +3.2 | 27/6/5 | <0.001 | 38 |
| Case table, matched − case table, main | ablation (38) | post-repair (stored) | +2.1 | +1.1 to +3.2 | 25/8/5 | 0.005 | 38 |
| Case table, matched − case table, main | other (55) | unrepaired | +0.1 | -1.1 to +1.1 | 23/21/11 | 0.880 | 55 |

For reference, each against direct reading on the same entry sets:

| Comparison | Entries | Drafts | Difference | 95% CI | Better/worse/tied | Sign p | n |
|---|---|---|---|---|---|---|---|
| Evidence graph, matched − direct reading | ablation (38) | unrepaired | +1.7 | +0.3 to +3.2 | 24/10/4 | 0.024 | 38 |
| Evidence graph, matched − direct reading | ablation (38) | post-repair (stored) | +1.8 | +0.4 to +3.3 | 24/10/4 | 0.024 | 38 |
| Evidence graph, matched − direct reading | other (55) | unrepaired | -1.3 | -2.6 to -0.3 | 14/27/14 | 0.060 | 55 |
| Evidence graph, main − direct reading | ablation (38) | unrepaired | +1.1 | -0.8 to +3.0 | 20/15/3 | 0.500 | 38 |
| Evidence graph, main − direct reading | ablation (38) | post-repair (stored) | +1.0 | -0.8 to +2.9 | 19/15/4 | 0.608 | 38 |
| Evidence graph, main − direct reading | other (55) | unrepaired | -1.7 | -2.7 to -0.7 | 14/30/11 | 0.023 | 55 |
| Case table, matched − direct reading | ablation (38) | unrepaired | +0.0 | -2.0 to +2.2 | 16/19/3 | 0.736 | 38 |
| Case table, matched − direct reading | ablation (38) | post-repair (stored) | -0.2 | -2.4 to +2.1 | 16/20/2 | 0.618 | 38 |
| Case table, matched − direct reading | other (55) | unrepaired | -1.6 | -3.2 to -0.2 | 22/28/5 | 0.480 | 55 |
| Case table, main − direct reading | ablation (38) | unrepaired | -2.3 | -4.4 to +0.0 | 13/23/2 | 0.133 | 38 |
| Case table, main − direct reading | ablation (38) | post-repair (stored) | -2.3 | -4.5 to +0.0 | 13/24/1 | 0.099 | 38 |
| Case table, main − direct reading | other (55) | unrepaired | -1.7 | -3.0 to -0.4 | 20/24/11 | 0.652 | 55 |

## Sensitivity

### Primary comparisons

| Comparison | Rule | Difference | 95% CI | Better/worse/tied | Sign p | Entries | Note |
|---|---|---|---|---|---|---|---|
| Evidence graph, matched − direct reading | Earlier all-arms rule (entries complete in every compared cell: 90) | +0.3 | -0.5 to +1.1 | 38/34/18 | 0.724 | 90 |  |
| Evidence graph, matched − direct reading | Every entry, a missing draft counted as zero | -0.1 | -1.1 to +0.8 | 38/37/18 | 1.000 | 93 | zero-filled: 0 matched, 0 direct |
| Evidence graph, matched − direct reading | Pairwise, facts about papers either arm dropped excluded from both | +0.1 | -0.6 to +1.0 | 38/37/18 | 1.000 | 93 | 27 of 6239 facts excluded (0.4%), 1 entries |
| Case table, matched − direct reading | Earlier all-arms rule (entries complete in every compared cell: 90) | -0.4 | -1.6 to +0.7 | 38/44/8 | 0.581 | 90 |  |
| Case table, matched − direct reading | Every entry, a missing draft counted as zero | -0.9 | -2.2 to +0.3 | 38/47/8 | 0.386 | 93 | zero-filled: 0 matched, 0 direct |
| Case table, matched − direct reading | Pairwise, facts about papers either arm dropped excluded from both | -0.6 | -1.7 to +0.5 | 38/47/8 | 0.386 | 93 | 56 of 6239 facts excluded (0.9%), 2 entries |

### The 2 × 2 on OMIM facts conveyed

| Strategy | Rule | Effect | Difference | 95% CI | Positive/negative/zero | Sign p | Entries | Note |
|---|---|---|---|---|---|---|---|---|
| Evidence graph | all four cells complete (no paper dropped) | effort | +0.9 | +0.1 to +1.7 | 55/28/8 | 0.004 | 91 |  |
| Evidence graph | all four cells complete (no paper dropped) | synopsis | -0.1 | -0.4 to +0.2 | 37/43/11 | 0.576 | 91 |  |
| Evidence graph | all four cells complete (no paper dropped) | interaction | -0.6 | -1.2 to -0.0 | 30/46/15 | 0.085 | 91 |  |
| Evidence graph | facts about papers any of the four dropped excluded from all four | effort | +0.9 | +0.1 to +1.7 | 55/29/9 | 0.006 | 93 | 27 of 6239 facts excluded |
| Evidence graph | facts about papers any of the four dropped excluded from all four | synopsis | -0.1 | -0.4 to +0.2 | 36/42/15 | 0.572 | 93 | 27 of 6239 facts excluded |
| Evidence graph | facts about papers any of the four dropped excluded from all four | interaction | -0.6 | -1.2 to -0.1 | 30/46/17 | 0.085 | 93 | 27 of 6239 facts excluded |
| Case table first | all four cells complete (no paper dropped) | effort | +1.4 | +0.8 to +2.1 | 56/30/4 | 0.007 | 90 |  |
| Case table first | all four cells complete (no paper dropped) | synopsis | -0.1 | -0.4 to +0.3 | 39/42/9 | 0.824 | 90 |  |
| Case table first | all four cells complete (no paper dropped) | interaction | +0.6 | -0.1 to +1.3 | 47/34/9 | 0.182 | 90 |  |
| Case table first | facts about papers any of the four dropped excluded from all four | effort | +1.5 | +0.8 to +2.1 | 57/31/5 | 0.007 | 93 | 56 of 6239 facts excluded |
| Case table first | facts about papers any of the four dropped excluded from all four | synopsis | -0.1 | -0.5 to +0.2 | 38/44/11 | 0.581 | 93 | 56 of 6239 facts excluded |
| Case table first | facts about papers any of the four dropped excluded from all four | interaction | +0.6 | -0.1 to +1.4 | 49/33/11 | 0.097 | 93 | 56 of 6239 facts excluded |

## Means per cell (descriptive, over each cell's own drafts)

| Cell | Drafts | OMIM facts conveyed | OMIM facts conveyed, facts the supplied text states | Clinical synopsis HPO F1, exact | Clinical synopsis HPO F1, hierarchical | Clinical synopsis HPO F1, semantic | OMIM allelic variants recovered | Generated variants that are OMIM variants |
|---|---|---|---|---|---|---|---|---|
| Direct reading | 93 | 49.1 (n=93) | 94.4 (n=89) | 35.9 (n=93) | 56.1 (n=93) | 66.3 (n=93) | 66.5 (n=93) | 88.7 (n=82) |
| Agentic curator | 93 | 48.4 (n=93) | 93.6 (n=89) | 35.6 (n=93) | 56.2 (n=93) | 66.0 (n=93) | 65.9 (n=93) | 87.9 (n=82) |
| Evidence graph, main | 93 | 48.5 (n=93) | 94.1 (n=89) | 34.6 (n=93) | 54.7 (n=93) | 65.0 (n=93) | 65.9 (n=93) | 76.9 (n=87) |
| Evidence graph, effort only | 93 | 49.4 (n=93) | 95.5 (n=89) | 33.7 (n=93) | 54.1 (n=93) | 64.6 (n=93) | 64.6 (n=93) | 76.1 (n=87) |
| Evidence graph, synopsis only | 93 | 48.7 (n=93) | 94.6 (n=89) | 35.2 (n=93) | 55.0 (n=93) | 65.3 (n=93) | 65.1 (n=93) | 77.8 (n=86) |
| Evidence graph, matched | 93 | 49.0 (n=93) | 94.8 (n=89) | 33.9 (n=93) | 54.2 (n=93) | 65.1 (n=93) | 64.6 (n=93) | 76.1 (n=87) |
| Case table, main | 93 | 47.2 (n=93) | 91.0 (n=89) | 34.0 (n=93) | 53.7 (n=93) | 64.5 (n=93) | 64.3 (n=93) | 72.9 (n=88) |
| Case table, effort only | 93 | 47.9 (n=93) | 93.2 (n=89) | 32.9 (n=93) | 52.6 (n=93) | 64.0 (n=93) | 63.7 (n=93) | 72.5 (n=88) |
| Case table, synopsis only | 93 | 46.8 (n=93) | 89.5 (n=89) | 34.2 (n=93) | 53.9 (n=93) | 64.3 (n=93) | 62.8 (n=93) | 73.2 (n=89) |
| Case table, matched | 93 | 48.1 (n=93) | 92.9 (n=89) | 33.6 (n=93) | 53.7 (n=93) | 64.6 (n=93) | 62.9 (n=93) | 72.6 (n=87) |

## Completion and stops per cell

| Cell | Complete | Incomplete (paper dropped) | No draft (writer stopped) | Failed | Not run | Safety stops | Incomplete entries | No-draft entries |
|---|---|---|---|---|---|---|---|---|
| Direct reading | 93 | 0 | 0 | 0 | 0 | 0 | – | – |
| Agentic curator | 93 | 0 | 0 | 0 | 0 | 0 | – | – |
| Evidence graph, main | 93 | 0 | 0 | 0 | 0 | 0 | – | – |
| Evidence graph, effort only | 91 | 2 | 0 | 0 | 0 | 2 | 615817 (33749590); 619681 (34636445) | – |
| Evidence graph, synopsis only | 93 | 0 | 0 | 0 | 0 | 0 | – | – |
| Evidence graph, matched | 91 | 2 | 0 | 0 | 0 | 2 | 615817 (33749590); 619681 (34636445) | – |
| Case table, main | 93 | 0 | 0 | 0 | 0 | 0 | – | – |
| Case table, effort only | 90 | 3 | 0 | 0 | 0 | 3 | 613744 (30127434); 615817 (33749590); 619681 (34636445) | – |
| Case table, synopsis only | 93 | 0 | 0 | 0 | 0 | 0 | – | – |
| Case table, matched | 90 | 3 | 0 | 0 | 0 | 3 | 613744 (30127434); 615817 (33749590); 619681 (34636445) | – |

## New calls and list price per cell

New calls are calls not served by the cache. A cell rebuilt from the cache makes none in generation; the high-effort extraction is charged to the matched cell, which runs first, and the effort-only cell reads it from the cache.

| Cell | Entries | New calls: generation | New calls: scoring | List price (new) | List price per entry if run from scratch | Wall time (min) |
|---|---|---|---|---|---|---|
| Direct reading | 93 | 0 | 8 | $0.36 | $0.46 | 1.4 |
| Agentic curator | 93 | 0 | 23 | $1.00 | $0.48 | 2.1 |
| Evidence graph, main | 93 | 0 | 25 | $1.26 | $0.76 | 2.6 |
| Evidence graph, effort only | 93 | 93 | 458 | $34.74 | $0.81 | 98.1 |
| Evidence graph, synopsis only | 93 | 102 | 446 | $35.02 | $0.79 | 104.5 |
| Evidence graph, matched | 93 | 385 | 286 | $39.80 | $0.83 | 98.0 |
| Case table, main | 93 | 0 | 23 | $1.05 | $0.82 | 2.6 |
| Case table, effort only | 93 | 93 | 449 | $37.88 | $0.89 | 111.7 |
| Case table, synopsis only | 93 | 106 | 452 | $38.49 | $0.85 | 118.2 |
| Case table, matched | 93 | 383 | 287 | $41.32 | $0.91 | 104.8 |

Ledger (the whole study, pilot included): 3669 new calls of the 6000 cap, $232.17 list price, 2 safety stops, 0 refusals, 0 errors.
