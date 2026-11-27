# Confirmatory study protocol (Study C)

Status: **draft, not yet registered.** This file becomes the registered protocol when the commit holding it is tagged
`confirmatory-protocol-v1`, pushed, and registered on OSF. Nothing below may change after that; later changes go to
`results/confirmatory/deviations.md`. No entry for this study has been drawn, built or run before registration.

Design rationale: `docs/experiments-round3.md`, section C, and its "Decisions" section.

## 1. Question

On entries never used to develop or evaluate anything in this project, do these claims hold?
- Access to full text bounds how many curator-written facts a draft conveys.
- The adopted default (checklist with completeness pass) conveys more than direct reading.
- Three other designs convey neither more nor fewer facts than direct reading, within a margin fixed now.

## 2. Entries

- **Pool.** OMIM phenotype entries returned by `aiomim.evalset.candidates()` (an entry with a gene link and HPO
  annotations). Excluded: every MIM number in any file under `evalsets/` or with a folder under `runs/` at the
  registered commit. The exclusion list is written to `studies/confirmatory/excluded_mims.txt` (sorted, one per line)
  and its SHA-256 recorded in section 11 before registration.
- **Eligibility** (as for the main set, `aiomim.evalset.qualifies`):
  - phenotype entry;
  - causal gene recorded;
  - 2–12 cited references;
  - at least 5 HPO phenotype annotations;
  - at least one curator paragraph about a cited paper.
- **Draw.** `aiomim.evalset.sample(n=100, seed=20261127, min_refs=2, max_refs=12, min_hpo=5, min_paragraphs=1)` over
  the pool minus the exclusion list. It gives 20 entries per creation-era band, each band's candidates walked in a
  seeded random order. Entries that fail to build are skipped by the sampler and logged. No other selection.
- **Subsets** (defined by the entry's papers as resolved by the project's open-access rules, before any draft):
  - *Full-text entries*: at least one cited paper readable in full.
  - *Hidden-text entries*: at least one paper readable in full that an in-scope curator paragraph is about.

## 3. Model and settings

- Claude Opus 5.5 (`claude-opus-5-5`) through the Claude Code command line, every reply cached.
- Effort per stage as in `aiomim.config.DEFAULT_EFFORT` at the registered commit (writers high; extraction medium,
  except the matched arms below, which use the stage `extract_matched` at high).
- No temperature or seed control is available.
- A reply stopped by the model's safety filter is recorded and never retried, reworded or obtained another way.

## 4. Arms

| Code name | Arm | Run on |
|---|---|---|
| `direct` | Direct reading | all entries |
| `agent` | Agentic curator | all entries |
| `kg_matched` | Evidence graph, matched: high-effort extraction, writer chooses synopsis terms | all entries |
| `cohort_matched` | Case table first, matched: as above, and the writer also chooses the inheritance | all entries |
| `closedbook` | Memory only (control) | all entries |
| `recommended` | Checklist draft with completeness pass; a stopped revision keeps the checklist draft | full-text entries |
| `hidden` | Direct reading with every full-text paper given as its abstract only (as `aiomim.secondhand`'s abstract arm) | hidden-text entries |

No arm has a repair round. Every draft gets the claim-level audit, without repair, for the secondary fidelity
measure. Arms run in this order within an entry: direct, hidden, recommended, agent, kg_matched, cohort_matched,
closedbook. Entries are run in a random order (seed 20261127), so a stop at the call cap does not fall on one band.

## 5. Reference and scoring, fixed before any draft

For every drawn entry, before its first draft:
- the reference is built (curator paragraphs about cited papers, as deposited in ClinVar; HPO annotations; gene);
- each in-scope paragraph is split once into a fixed fact list (`aiomim.facts.frozen_facts`);
- each fact gets the judgement of whether the supplied text states it (`aiomim.facts.availability`, as `gaps --frozen`).

The SHA-256 of each entry's stored fact lists and judgements (not their wording) is committed in
`studies/confirmatory/frozen_hashes.tsv` before generation starts. Curator wording never enters git.

**Primary measure.**
- OMIM facts conveyed = (present + ½ partly present) / judged facts of the entry's fixed lists, credited to the draft
  text citing the paper. The entry's value is its share, and the study's value is the mean over entries.
- For H1 the facts are those of every in-scope paragraph about a hidden paper.

## 6. Hypotheses and tests (fixed-sequence)

All differences are arm minus direct reading, in percentage points, paired by entry.
- Intervals are 95% (or 90% for equivalence) percentile bootstrap intervals over entries: 10,000 resamples,
  `random.Random(7)`, as in `aiomim.compare`.
- The hypotheses are tested in this order at α = 0.05 each. A hypothesis is tested only if every earlier one was
  rejected; the first failure ends confirmatory testing, and the rest are reported as estimates.

| # | Null hypothesis rejected when | Entries | Decision rule |
|---|---|---|---|
| H1 | Access: direct (full text) minus hidden (abstract only) > 20 points | hidden-text entries with both drafts | lower bound of the two-sided 90% interval > 20 |
| H2 | `recommended` minus direct > 0 | full-text entries with both drafts | lower bound of the two-sided 90% interval > 0 |
| H3 | `agent` minus direct within (−2, +2) | all entries with both drafts | the 90% interval lies inside (−2, +2) (two one-sided tests at 0.05) |
| H4 | `kg_matched` minus direct within (−2, +2) | as H3 | as H3 |
| H5 | `cohort_matched` minus direct within (−2, +2) | as H3 | as H3 |

- **The margin Δ = 2 points is fixed.** Δ = 1.5 and Δ = 3 are reported as estimates only.
- **Robustness condition.** Each rejected null is recomputed with a missing draft scored 0, over every entry of the
  hypothesis's set. If the decision holds, the result is reported as "confirmed". If not, it is "confirmed on
  completed entries only".
- **Reported beside every test:** the t-based interval, better / worse / tied, and the exact sign test.

## 7. Completion and missing data

- An entry enters a comparison if both arms wrote a draft (pairwise completion).
- A stopped per-paper extraction call drops that paper. The draft is kept and marked incomplete; it enters the
  comparison as scored.
- A stopped writer leaves no draft.
- The `recommended` arm keeps the checklist draft when its revision is stopped (its specified behaviour).
- **Sensitivity analyses, reported for every hypothesis:**
  - a missing draft counted as zero;
  - only entries complete for every arm of section 4 that runs on them;
  - the paper-level rule: facts about papers either arm dropped are excluded from both.
- An entry whose reference cannot be built is replaced by the sampler before any draft (logged). After the first draft
  no entry is replaced.

## 8. Secondary measures (estimates only, no claims)

- **Fidelity.** Share of checkable claims judged supported by the cited paper (mean over entries), each arm minus
  direct reading, against a non-inferiority margin of −1 point (lower bound of the 90% interval > −1). Reported, not
  tested in the sequence.
- **Draft length** (characters and audited claims) beside every coverage difference.
- **Coverage restricted:**
  - on facts the supplied text states and does not state;
  - on full-text and abstract-only papers.
- **Memory-only control** by creation-era band.
- **Completion and stops** per arm, with the entries and papers affected.

## 9. Size, power and the call cap

- **Draw.** 100 entries.
- **Expected subsets.** Expect about 55 full-text entries and about 50 hidden-text entries.
- **Expected completion.** Expect 90–95 entries with both drafts per H3–H5 comparison.
- **Assumptions behind the power figures.**
  - H3–H5: paired standard deviation about 5 points (earlier study).
  - TOST at α = 0.05: 80% power if the true difference is within about ±0.7 points; about 60% at ±1 point.
  - H2: power about 85% for a true +1.5 points.
  - H1: power near 1 for any effect above 30 points.
- **Call cap.** 12,000 new model calls for generation, audit and scoring, counted by a ledger.
  - At the cap the run stops.
  - Hypotheses whose data are complete are tested.
  - The others are reported as not tested.
  - The cap is not raised after the first draft.
- **No interim analysis.** Between the first draft and the end of the run, only completion counts and the ledger are
  read.

## 10. Order of operations

1. **Register.** Commit this protocol, the analysis code (`src/aiomim/confirm/`) with its tests on synthetic data, and
   the exclusion list. Tag `confirmatory-protocol-v1` and push. Register on OSF (template "OSF Preregistration", text
   from `studies/confirmatory/OSF_FORM.md`, with the tagged files attached). Embargo it, so the registration stays
   private while the paper is under double-blind review, and create an anonymized view-only link for reviewers.
2. **Prepare the entries.** Draw the entries, build their references, freeze the fact lists and "stated" judgements,
   and commit the entry list and `frozen_hashes.tsv`.
3. **Run.** Generate, audit (no repair) and score.
4. **Analyse.** Run `python -m aiomim.confirm analyse` unchanged. Write `results/confirmatory/confirmatory.md`, `.json`
   and `deviations.md`.

## 11. Fixed artefacts (filled in at registration)

| Artefact | Value |
|---|---|
| Registered commit | (tag `confirmatory-protocol-v1`) |
| SHA-256 of `excluded_mims.txt` | (to fill) |
| SHA-256 of every system prompt and JSON schema the arms use | `studies/confirmatory/prompt_hashes.tsv` |
| Claude Code CLI version | (to fill) |
| Analysis code | `src/aiomim/confirm/analysis.py` at the registered commit |

## 12. Data handling

- Curator-written wording and the fact lists are used for scoring and are not redistributed or committed.
- Result files carry fact identifiers, statuses and counts.
- Generated drafts are machine-written, for expert review, and not clinical guidance.
