# Redaction of passages identical to OMIM curator text

Command: `PYTHONPATH=src python -m aiomim.redact results` (no network, no model calls). Date: 2026-11-30.

Rule: Every maximal passage of at least 60 characters identical to a passage of the entry's OMIM curator text (whitespace runs collapsed to one space, case-insensitive) is replaced by `[passage identical to curator text removed]`; overlapping and adjacent passages are merged; citations, PMIDs, Markdown headings, JSON keys and table/TSV cell boundaries are kept. Entry names (OMIM titles and alternative titles) are identifiers, not redacted: a passage counts only if 60 of its characters lie outside them.

Matching: every file is compared, in one pass, with every curator text available locally: all runs' `runs/<run>/<mim>/gold.json` and the gold cache `data/gold/` (allelic-variant paragraphs and names, an OMIM-sourced definition, OMIM text and clinical synopsis where present). That includes each entry's own curator text, other entries' paragraphs and other retrievals of the same entry's record; the last column counts what this removes beyond the entry's own `gold.json` alone. Matching is case-insensitive with whitespace runs collapsed. The text removed is whatever is identical, whoever wrote it first: drafts, the audit's evidence quotes, extracted findings and paper abstracts (`papers.json`) where OMIM's wording repeats a paper's. JSON files stay valid: only string values are changed. Scores are unaffected: they were computed from the unredacted files in `runs/`, which are not tracked.

Counts only; the removed text is not recorded anywhere. Per-file counts: `<run>/redactions.json`. Characters removed excludes citations kept inside a span.

| Run | Files scanned | Files changed | Spans removed | Characters removed | beyond the entry's own gold.json |
|---|---|---|---|---|---|
| ablation40 | 1174 | 538 | 2470 | 186545 | 443 spans, 32473 chars |
| confirmatory | 3 | 0 | 0 | 0 | 0 spans, 0 chars |
| direct_improve | 4 | 0 | 0 | 0 | 0 spans, 0 chars |
| external | 2 | 0 | 0 | 0 | 0 spans, 0 chars |
| large12 | 287 | 134 | 1111 | 88766 | 118 spans, 7542 chars |
| largeft | 83 | 31 | 197 | 18474 | 40 spans, 2940 chars |
| manyrefs | 2 | 0 | 0 | 0 | 0 spans, 0 chars |
| matched93 | 2 | 0 | 0 | 0 | 0 spans, 0 chars |
| omim100 | 2746 | 1038 | 4313 | 331686 | 507 spans, 37225 chars |
| omim100_guided | 708 | 246 | 1254 | 96818 | 172 spans, 12907 chars |
| omim100_reconciled | 1111 | 372 | 1834 | 141067 | 202 spans, 13255 chars |
| omim100_secondhand | 1008 | 335 | 1658 | 130454 | 195 spans, 15438 chars |
| open10 | 102 | 40 | 96 | 7720 | 25 spans, 1570 chars |
| padding | 2 | 0 | 0 | 0 | 0 spans, 0 chars |
| recent | 701 | 250 | 1033 | 75455 | 231 spans, 16274 chars |
| replicate30 | 2 | 0 | 0 | 0 | 0 spans, 0 chars |
| **all** | 7937 | 2984 | 13966 | 1076985 | 1933 spans, 139624 chars |

## By kind of file (all runs)

| File | Spans removed | Characters removed |
|---|---|---|
| `entry.<strategy>.json` | 8403 | 635952 |
| `entry.<strategy>.md` | 3871 | 296989 |
| `papers.json` | 443 | 44726 |
| `cohort.json` | 334 | 29227 |
| `extractions.json` | 338 | 28079 |
| `kg.json` | 176 | 13102 |
| `kg_triples.tsv` | 163 | 12107 |
| `recall.memory_audit.json` | 152 | 10645 |
| `updates.json` | 33 | 2354 |
| `audit_check.json` | 26 | 1769 |
| `updates.md` | 15 | 1035 |
| `variants.tsv` | 4 | 396 |
| `adjudication.json` | 4 | 264 |
| `individuals.tsv` | 2 | 200 |
| `candidate_corrections.md` | 2 | 140 |

## Entry files without a local gold record

None: every entry folder's entry has a local `gold.json`.

## Files with no entry (compared with every curator text available)

- ablation40: `README.md`, `ablation_tables.json`, `comparison.json`, `comparison.md`, `knowledge_graph.cohort.tsv`, `knowledge_graph.cohort_hybrid.tsv`, `knowledge_graph.cohort_matched.tsv`, `knowledge_graph.direct.tsv`, `knowledge_graph.kg.tsv`, `knowledge_graph.kg_hybrid.tsv`, `knowledge_graph.kg_matched.tsv`, `strategies.json`, `strategies.md`, `summary.json`
- confirmatory: `confirmatory.json`, `confirmatory.md`, `deviations.md`
- direct_improve: `direct_improve.json`, `direct_improve.md`, `sensitivity.json`, `sensitivity.md`
- external: `external.json`, `external.md`
- large12: `README.md`, `comparison.json`, `comparison.md`, `knowledge_graph.agent.tsv`, `knowledge_graph.cohort.tsv`, `knowledge_graph.direct.tsv`, `knowledge_graph.kg.tsv`, `knowledge_graph.reconciled.tsv`, `strategies.json`, `strategies.md`, `summary.json`
- largeft: `README.md`, `large_tier.json`, `large_tier.md`, `summary.json`
- manyrefs: `manyrefs.json`, `manyrefs.md`
- matched93: `matched93.json`, `matched93.md`
- omim100: `README.md`, `adjudication.json`, `audit_check.json`, `audit_control.json`, `audit_stress.json`, `audit_stress.md`, `backtest.json`, `candidate_corrections.md`, `comparison.json`, `comparison.md`, `gaps.direct.conveyed.json`, `gaps.direct.conveyed.md`, `gaps.direct.frozen.md`, `gaps.direct.json`, `gaps.direct.md`, `knowledge_graph.agent.tsv`, `knowledge_graph.closedbook.tsv`, `knowledge_graph.cohort.tsv`, `knowledge_graph.direct.tsv`, `knowledge_graph.kg.tsv`, `knowledge_graph.recall.tsv`, `strategies.by_availability.json`, `strategies.by_availability.md`, `strategies.json`, `strategies.md`, `summary.json`
- omim100_guided: `README.md`, `editorial.direct_guided.json`, `editorial.direct_guided.md`, `knowledge_graph.direct.tsv`, `knowledge_graph.guided.tsv`, `strategies.json`, `strategies.md`, `summary.json`
- omim100_reconciled: `README.md`, `casebase/individuals.tsv`, `casebase/phenotypes.tsv`, `casebase/summary.json`, `casebase/summary.md`, `casebase/variants.tsv`, `knowledge_graph.cohort.tsv`, `knowledge_graph.reconciled.tsv`, `strategies.json`, `strategies.md`, `summary.json`
- omim100_secondhand: `README.md`, `knowledge_graph.direct.tsv`, `knowledge_graph.secondhand.tsv`, `secondhand_check.json`, `secondhand_check.md`, `strategies.json`, `strategies.md`, `summary.json`
- open10: `README.md`, `summary.json`
- padding: `padding.json`, `padding.md`
- recent: `README.md`, `comparison.json`, `comparison.md`, `knowledge_graph.agent.tsv`, `knowledge_graph.closedbook.tsv`, `knowledge_graph.cohort.tsv`, `knowledge_graph.direct.tsv`, `knowledge_graph.kg.tsv`, `strategies.json`, `strategies.md`, `summary.json`
- replicate30: `replicates.json`, `replicates.md`

## Limit of this redaction

Only curator wording available locally can be detected: OMIM's allelic-variant paragraphs as deposited in ClinVar,
and the other curator text in the local gold records. The narrative sections of OMIM's phenotype entries (clinical
features, description, the standard opening sentence) are not publicly available and are not held, so a draft
passage identical to them cannot be found or removed. Entry titles and alternative titles are kept: they are the
entry's name, given to the pipeline as input and used as an identifier throughout. Earlier commits in the git history
still contain the unredacted files; rewriting the history has not been done.
