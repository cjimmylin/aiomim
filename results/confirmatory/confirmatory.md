# Study C: confirmatory rerun

Protocol: studies/confirmatory/PROTOCOL.md at tag confirmatory-protocol-v1. 100 entries drawn; 51 full-text entries, 43 hidden-text entries. Every draft is unrepaired. OMIM facts conveyed = (present + ½ partial) / judged facts of the frozen lists, mean over entries; differences are arm minus arm in percentage points, paired by entry. Percentile bootstrap over entries (10,000 resamples, random.Random(7) per comparison); t-based intervals beside them; better / worse / tied and the exact two-sided sign test. † fewer than 20 entries (no interval below 5).

Entries: 100 drawn; missing (reference or fact lists not frozen; not replaced): 0. Every arm that runs on the entry has a draft or a recorded stop on 100 of 100 entries. Each comparison uses the entries of its set where both of its arms have a final result (section 7); the others are counted per hypothesis below. Deviations: 1 (listed at the end).

## Hypotheses, fixed sequence H1 → H5 (α = 0.05 each)

| # | Comparison | Entries both final / in set | Mean a | Mean b | Difference | 90% CI | 95% CI | t 90% / 95% | Better/worse/tied | Sign p | Pairs | Decision rule | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 | direct − hidden | 43 / 43 | 81.5 | 29.6 | +51.9 | +47.3 to +56.4 | +46.4 to +57.2 | +47.1 to +56.6 / +46.2 to +57.5 | 43/0/0 | <0.001 | 43 | lower 90% bound > 20 | rejected; confirmed |
| H2 | recommended − direct | 51 / 51 | 64.6 | 61.0 | +3.7 | +2.4 to +5.0 | +2.2 to +5.3 | +2.3 to +5.0 / +2.1 to +5.3 | 32/6/12 | <0.001 | 50 | lower 90% bound > 0 | rejected; confirmed on completed entries only |
| H3 | agent − direct | 100 / 100 | 48.8 | 49.4 | -0.6 | -1.5 to +0.3 | -1.6 to +0.4 | -1.5 to +0.3 / -1.7 to +0.5 | 31/53/14 | 0.021 | 98 | 90% interval inside (−2, +2) | rejected; confirmed on completed entries only |
| H4 | kg_matched − direct | 100 / 100 | 47.4 | 50.1 | -2.7 | -5.1 to -0.6 | -5.6 to -0.3 | -4.9 to -0.4 / -5.4 to +0.0 | 38/38/24 | 1.000 | 100 | 90% interval inside (−2, +2) | not rejected |
| H5 | cohort_matched − direct | 100 / 100 | 45.6 | 50.1 | -4.5 | -7.0 to -2.4 | -7.5 to -2.0 | -6.8 to -2.1 / -7.3 to -1.7 | 30/52/18 | 0.020 | 100 | 90% interval inside (−2, +2) | not tested: an earlier hypothesis was not rejected; estimate only; decision rule not met as an estimate |

Entries of each set left out (section 7):

| # | Not reached | An arm not run after failing in two runs |
|---|---|---|
| H1 | 0 | 0 |
| H2 | 0 | 0 |
| H3 | 0 | 0 |
| H4 | 0 | 0 |
| H5 | 0 | 0 |

### Robustness and sensitivity

| # | Rule | Pairs | Difference | 90% CI | 95% CI | Decision rule met |
|---|---|---|---|---|---|---|
| H1 | missing draft scored 0 | 43 | +51.9 | +47.3 to +56.4 | +46.4 to +57.2 | yes |
| H1 | entries complete for every arm | 37 | +52.0 | +47.4 to +56.6 | +46.5 to +57.5 | yes |
| H1 | paper-level rule (0 of 1540 facts excluded) | 43 | +51.9 | +47.3 to +56.4 | +46.4 to +57.2 | yes |
| H2 | missing draft scored 0 | 51 | +1.8 | -1.9 to +4.5 | -2.7 to +4.8 | no |
| H2 | entries complete for every arm | 45 | +3.7 | +2.4 to +5.1 | +2.2 to +5.4 | yes |
| H2 | paper-level rule (67 of 3104 facts excluded) | 50 | +4.5 | +2.7 to +6.5 | +2.5 to +7.1 | yes |
| H3 | missing draft scored 0 | 100 | -2.3 | -4.6 to -0.4 | -5.1 to -0.1 | no |
| H3 | entries complete for every arm | 94 | -0.5 | -1.3 to +0.4 | -1.5 to +0.6 | yes |
| H3 | paper-level rule (0 of 5660 facts excluded) | 98 | -0.6 | -1.5 to +0.3 | -1.6 to +0.4 | yes |
| H4 | missing draft scored 0 | 100 | -2.7 | -5.1 to -0.6 | -5.6 to -0.3 | no |
| H4 | entries complete for every arm | 94 | -0.0 | -0.9 to +0.8 | -1.2 to +1.0 | yes |
| H4 | paper-level rule (77 of 5736 facts excluded) | 99 | -0.4 | -1.5 to +0.6 | -1.7 to +0.8 | yes |
| H5 | missing draft scored 0 | 100 | -4.5 | -7.0 to -2.4 | -7.5 to -2.0 | no |
| H5 | entries complete for every arm | 94 | -2.0 | -3.3 to -0.8 | -3.6 to -0.6 | no |
| H5 | paper-level rule (77 of 5736 facts excluded) | 99 | -2.2 | -3.6 to -1.0 | -4.0 to -0.8 | no |

Margins 1.5 and 3 points (estimates only, no claim):

- H3: 90% interval inside ±1.5: yes; inside ±3: yes.
- H4: 90% interval inside ±1.5: no; inside ±3: no.
- H5: 90% interval inside ±1.5: no; inside ±3: no.

Draft length beside each comparison (mean over the paired entries):

| # | Characters a | Characters b | Claims a | Claims b |
|---|---|---|---|---|
| H1 | 9,156 | 4,496 | 122 | 57 |
| H2 | 12,337 | 8,732 | 150 | 116 |
| H3 | 6,746 | 7,155 | 86 | 92 |
| H4 | 8,193 | 7,213 | 104 | 92 |
| H5 | 7,894 | 7,213 | 105 | 92 |

## Secondary measures (estimates only, no claims)

### Fidelity: claims judged supported

Supported / checkable audited claims, arm minus direct reading; non-inferiority bound −1 point (lower 90% bound > −1).

| Arm | Mean arm | Mean direct | Difference | 90% CI | 95% CI | t 90% / 95% | Better/worse/tied | Sign p | Pairs | Lower 90% > −1 |
|---|---|---|---|---|---|---|---|---|---|---|
| hidden | 95.1 | 97.2 | -2.2 | -3.5 to -0.8 | -3.8 to -0.5 | -3.5 to -0.8 / -3.8 to -0.5 | 11/31/1 | 0.003 | 43 | no |
| recommended | 97.5 | 97.1 | +0.4 | -0.3 to +1.1 | -0.4 to +1.2 | -0.3 to +1.1 / -0.4 to +1.2 | 26/21/3 | 0.560 | 50 | yes |
| agent | 97.5 | 96.7 | +0.8 | +0.3 to +1.3 | +0.2 to +1.5 | +0.2 to +1.3 / +0.1 to +1.4 | 54/35/9 | 0.056 | 98 | yes |
| kg_matched | 96.9 | 96.7 | +0.2 | -0.3 to +0.7 | -0.4 to +0.8 | -0.3 to +0.7 / -0.4 to +0.8 | 50/44/6 | 0.606 | 100 | yes |
| cohort_matched | 94.8 | 96.7 | -1.9 | -2.7 to -1.1 | -2.8 to -1.0 | -2.7 to -1.1 / -2.9 to -1.0 | 38/58/3 | 0.052 | 99 | no |
| closedbook | 46.6 | 96.7 | -50.1 | -54.0 to -46.2 | -54.7 to -45.4 | -54.1 to -46.1 / -54.9 to -45.3 | 2/98/0 | <0.001 | 100 | no |

### Coverage restricted

| Comparison | Facts | Pairs | Difference | 90% CI | 95% CI | Characters a / b | Claims a / b |
|---|---|---|---|---|---|---|---|
| direct − hidden | the supplied text states | 42 | +59.7 | +54.5 to +64.8 | +53.4 to +65.8 | 9,285 / 4,531 | 124 / 58 |
| direct − hidden | the supplied text does not state | 28 | +11.5 | +6.2 to +17.2 | +5.3 to +18.3 | 9,829 / 4,616 | 132 / 59 |
| direct − hidden | papers readable in full | 41 | +51.5 | +46.6 to +56.3 | +45.7 to +57.2 | 9,213 / 4,409 | 123 / 57 |
| direct − hidden | papers readable as abstract only | 7 | +49.0 | +32.4 to +65.7 | +30.0 to +68.4 | 10,014 / 5,704 | 125 / 73 |
| recommended − direct | the supplied text states | 50 | +4.4 | +2.7 to +6.3 | +2.4 to +6.7 | 12,337 / 8,732 | 150 / 116 |
| recommended − direct | the supplied text does not state | 47 | +2.0 | +0.1 to +4.3 | -0.2 to +4.9 | 12,566 / 8,879 | 152 / 119 |
| recommended − direct | papers readable in full | 40 | +5.8 | +3.6 to +8.2 | +3.3 to +8.7 | 12,779 / 9,216 | 155 / 124 |
| recommended − direct | papers readable as abstract only | 39 | +1.9 | +0.6 to +3.3 | +0.4 to +3.6 | 12,450 / 8,781 | 152 / 117 |
| agent − direct | the supplied text states | 90 | +0.2 | -0.8 to +1.3 | -1.0 to +1.5 | 7,031 / 7,460 | 90 / 96 |
| agent − direct | the supplied text does not state | 95 | -1.2 | -2.3 to -0.1 | -2.5 to +0.1 | 6,767 / 7,178 | 86 / 92 |
| agent − direct | papers readable in full | 39 | -0.6 | -2.8 to +1.5 | -3.2 to +1.8 | 8,575 / 9,169 | 114 / 123 |
| agent − direct | papers readable as abstract only | 87 | -1.3 | -2.3 to -0.2 | -2.6 to -0.1 | 6,655 / 7,069 | 84 / 90 |
| kg_matched − direct | the supplied text states | 92 | -1.1 | -4.2 to +1.6 | -5.0 to +2.0 | 8,593 / 7,517 | 109 / 96 |
| kg_matched − direct | the supplied text does not state | 96 | -2.8 | -4.5 to -1.3 | -4.8 to -1.0 | 8,310 / 7,219 | 105 / 93 |
| kg_matched − direct | papers readable in full | 41 | -4.3 | -11.0 to +1.5 | -12.4 to +2.4 | 10,373 / 9,213 | 137 / 123 |
| kg_matched − direct | papers readable as abstract only | 87 | -1.9 | -3.7 to -0.4 | -4.1 to -0.2 | 8,231 / 7,069 | 103 / 90 |
| cohort_matched − direct | the supplied text states | 92 | -4.4 | -7.7 to -1.6 | -8.4 to -1.1 | 8,262 / 7,517 | 110 / 96 |
| cohort_matched − direct | the supplied text does not state | 96 | -2.7 | -4.4 to -1.2 | -4.8 to -0.9 | 8,011 / 7,219 | 106 / 93 |
| cohort_matched − direct | papers readable in full | 41 | -10.3 | -17.0 to -4.3 | -18.3 to -3.4 | 9,723 / 9,213 | 136 / 123 |
| cohort_matched − direct | papers readable as abstract only | 87 | -2.9 | -4.8 to -1.3 | -5.1 to -1.0 | 7,909 / 7,069 | 104 / 90 |
| closedbook − direct | the supplied text states | 92 | -68.7 | -73.4 to -63.8 | -74.2 to -62.7 | 2,058 / 7,517 | 28 / 96 |
| closedbook − direct | the supplied text does not state | 96 | +0.4 | -2.1 to +2.9 | -2.7 to +3.4 | 2,093 / 7,219 | 29 / 93 |
| closedbook − direct | papers readable in full | 41 | -71.0 | -76.2 to -65.4 | -77.2 to -64.2 | 1,734 / 9,213 | 24 / 123 |
| closedbook − direct | papers readable as abstract only | 87 | -22.6 | -26.8 to -18.5 | -27.5 to -17.8 | 2,163 / 7,069 | 30 / 90 |

### Memory-only control by creation-era band

| Band | Entries | Memory only | Direct reading | Memory only − direct | 95% CI | Pairs | Characters a / b |
|---|---|---|---|---|---|---|---|
| classic (1xxxxx-5xxxxx) | 20 | 22.1 | 50.4 | -28.3 | -39.2 to -17.2 | 20 | 2,407 / 7,458 |
| 600000-609999 | 20 | 24.2 | 43.9 | -19.7 | -32.4 to -7.8 | 20 | 2,434 / 6,590 |
| 610000-615999 | 20 | 22.6 | 52.8 | -30.3 | -40.6 to -19.4 | 20 | 2,300 / 6,813 |
| 616000-619999 | 20 | 18.9 | 45.2 | -26.3 | -37.5 to -15.5 | 20 | 2,009 / 7,646 |
| 620000 onward | 20 | 2.4 | 58.0 | -55.6 | -66.1 to -45.0 | 20 | 1,133 / 7,560 |

## Completion and stops

| Arm | Entries | Complete | Incomplete (papers dropped) | No draft | Failed once | Not run after two failures | Not run | Safety stops (generate / audit / score) | Facts unjudged | Mean facts conveyed | Mean characters | Mean claims |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Direct reading | 100 | 100 | 0 (0) | 0 | 0 | 0 | 0 | 0 / 3 / 0 | 0 | 50.1 | 7,213 | 92 |
| Direct reading, full text hidden (abstract only) | 43 | 43 | 0 (0) | 0 | 0 | 0 | 0 | 0 / 0 / 0 | 0 | 31.6 | 4,496 | 57 |
| Checklist draft with completeness pass (recommended) | 51 | 47 | 3 (3) | 1 | 0 | 0 | 0 | 5 / 3 / 0 | 0 | 64.6 | 12,337 | 150 |
| Agentic curator | 100 | 98 | 0 (0) | 2 | 0 | 0 | 0 | 2 / 2 / 0 | 0 | 48.8 | 6,746 | 86 |
| Evidence graph, matched | 100 | 95 | 5 (5) | 0 | 0 | 0 | 0 | 5 / 1 / 0 | 0 | 47.4 | 8,193 | 104 |
| Case table first, matched | 100 | 94 | 6 (6) | 0 | 0 | 0 | 0 | 6 / 0 / 0 | 0 | 45.6 | 7,894 | 105 |
| Memory only (control) | 100 | 100 | 0 (0) | 0 | 0 | 0 | 0 | 0 / 1 / 0 | 0 | 18.0 | 2,056 | 28 |

Ledger: 9409 new calls of the 12,000 cap; $745.64 at list price; 28 safety stops. Claude Code CLI: registered 2.1.332 (Claude Code); seen 2.1.332 (Claude Code).

## Deviations

From results/confirmatory/deviations.md (every section of the file):

- The registration tag could not be pushed (28 November 2026, before the draw): The protocol (section 10) says the commit holding it is tagged `confirmatory-protocol-v1` and pushed. The commit,
