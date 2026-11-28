# Confirmatory study protocol (Study C)

Status: **registered** by the git tag `confirmatory-protocol-v1` on the commit holding this file, pushed on
28 November 2026; the tag's timestamp is the registration. No OSF registration is made. Nothing below may change after that; later changes go to
`results/confirmatory/deviations.md`. No entry for this study has been drawn, built or run before registration.

Design rationale: `docs/experiments-round3.md`, section C, and its "Decisions" section.

## 1. Question

On entries never used to develop or evaluate anything in this project, do these claims hold?
- Access to full text bounds how many curator-written facts a draft conveys.
- The adopted default (checklist with completeness pass) conveys more than direct reading.
- Three other designs convey neither more nor fewer facts than direct reading, within a margin fixed now.

## 2. Entries

- **Pool.** OMIM phenotype entries returned by `aiomim.evalset.candidates()` (an entry with a gene link and HPO
  annotations).
- **Excluded**, when the list is written (`python -m aiomim.confirm exclusions`) just before registration:
  - every MIM number in a data row of a file under `evalsets/` (header and comment lines skipped);
  - the round-2 shortlist in the header of `evalsets/largeft8.tsv`;
  - every folder named by a MIM number at any depth under `runs/`.

  This study's own files (`evalsets/confirmatory*`, `runs/confirmatory*`) are not scanned. The list is
  `studies/confirmatory/excluded_mims.txt` (sorted, one per line), and its SHA-256 is recorded in section 11.
- **Eligibility** (as for the main set, `aiomim.evalset.qualifies`):
  - phenotype entry;
  - causal gene recorded;
  - 2–12 cited references;
  - at least 5 HPO phenotype annotations;
  - at least one curator paragraph about a cited paper.
- **Draw.** `aiomim.evalset.sample(n=100, seed=20261127, min_refs=2, max_refs=12, min_hpo=5, min_paragraphs=1,
  exclude=<the list>)`:
  - the excluded numbers are removed from the candidates before each band is shuffled;
  - it takes 20 entries per creation-era band, walking each band's candidates in a seeded random order;
  - entries whose OMIM record cannot be built during the draw are skipped by the sampler and logged.

  There is no other selection, and after the draw no entry is replaced.
- **Subsets.** Defined by the entry's papers as resolved by the project's open-access rules, before any draft. A
  curator paragraph about several papers is classed by its least readable paper wherever paragraphs are split by
  access (section 8).
  - *Full-text entries*: at least one cited paper readable in full.
  - *Hidden-text entries*: at least one paper readable in full that an in-scope curator paragraph is about.

## 3. Model and settings

- Claude Opus 5.5 (`claude-opus-5-5`) through the Claude Code command line, every reply cached.
- Effort per stage as in `aiomim.config.DEFAULT_EFFORT` at the registered commit (writers high; extraction medium,
  except the matched arms below, which use the stages `extract_matched` / `cases_matched` at high).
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
| `hidden` | Direct reading with every full-text paper given as its abstract only (as `aiomim.secondhand`'s abstract arm); audited against the text it was given | hidden-text entries |

No arm has a repair round. Every draft gets the claim-level audit, without repair, for the secondary fidelity
measure. Arms run in this order within an entry: direct, hidden, recommended, agent, kg_matched, cohort_matched,
closedbook. Entries are run in one random order for the whole run, `random.Random(20261127).shuffle(sorted(entries,
key=int))`, so a stop at the call cap does not fall on one band. With `--jobs N`, N entries run at a time in that
order.

Scoring also makes the calls the main pipeline makes and the analysis does not use: up to one allelic-variant judge
call per draft, and the writers' synopsis-normalisation calls. They are listed in `prompt_hashes.tsv` and count
towards the cap.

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

All differences are in percentage points, paired by entry: arm minus direct reading, except H1 (direct reading minus hidden).
- **Intervals.** Each comparison reports 90% and 95% percentile bootstrap intervals over entries, from one set of
  10,000 resamples (a fresh `random.Random(7)` per comparison). Every decision uses the two-sided 90% interval. With
  fewer than 5 pairs no interval is computed and the null is not rejected.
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
- **Robustness condition.** Each rejected null is recomputed over every entry of the hypothesis's set. Where one arm
  wrote a draft and the other's writer was stopped, the missing draft scores 0. An entry neither arm drafted is left
  out. If the decision holds, the result is reported as "confirmed"; if not, as "confirmed on completed entries
  only".
- **Reported beside every test:** the t-based interval, better / worse / tied, and the exact sign test.

## 7. Completion and missing data

- **Which entries a hypothesis uses.** Each hypothesis uses the entries of its set on which both of its arms have a
  final result: a draft, or a recorded stop. This holds for every analysis, whether the run finished or stopped at the
  cap.
  - The comparison itself uses the entries where both arms wrote a draft (pairwise completion).
  - The robustness condition adds the entries where one arm's writer was stopped.
- A stopped per-paper extraction call drops that paper. The draft is kept and marked incomplete; it enters the
  comparison as scored.
- A stopped writer leaves no draft.
- The `recommended` arm keeps the checklist draft when its revision is stopped (its specified behaviour). A stopped
  completeness check on one paper leaves that paper unrevised. The draft is marked incomplete, and under the
  paper-level rule that paper counts as dropped.
- A step that fails with an error (not a stop) is rerun at the next `run` invocation. If it fails again there, that is
  a deviation, and the arm counts as not run for that entry. An arm that counts as not run removes the entry only from
  the comparisons that use that arm.
- **Sensitivity analyses, reported for every hypothesis:**
  - a missing draft counted as zero;
  - only entries complete for every arm of section 4 that runs on them;
  - the paper-level rule: facts about papers either arm dropped are excluded from both.
- A drawn entry whose reference or fact lists cannot be built before the run starts is a deviation. The entry is
  missing and is not replaced. `freeze` may be rerun until the first `run`, and not after.

## 8. Secondary measures (estimates only, no claims)

- **Fidelity.** Supported / (supported + partly supported + unsupported + contradicted) claims per entry. Claims the
  audit could not check are excluded, and entries with no checkable claim are left out. It is the mean over entries,
  each arm minus direct reading, against a non-inferiority margin of −1 point (lower bound of the 90% interval > −1).
  Reported, not tested in the sequence.
- **Draft length** (characters and audited claims) beside every coverage difference.
- **Coverage restricted:**
  - on facts the supplied text states and does not state (for the hidden arm, the judgements on the normally supplied
    text);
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
- **Call cap.** 12,000 new model calls, counted by one ledger from the first fact-list split on: freezing,
  generation, audit and scoring.
  - At the cap the run stops.
  - Each hypothesis is then tested by the rule of section 7.
  - Entries not reached are reported as not reached. Because entries run in a random order, the reached entries are a
    random subset of the draw.
  - The cap is not raised after the first draft.
- **No interim analysis.** Between the first draft and the end of the run, only completion counts and the ledger are
  read.

## 10. Order of operations

1. **Register.** Commit this protocol, the analysis code (`src/aiomim/confirm/`) with its tests on synthetic data, and
   the exclusion list. Tag `confirmatory-protocol-v1` and push; the tag is the registration.
2. **Prepare the entries.** Draw the entries, build their references, freeze the fact lists and "stated" judgements,
   and commit the entry list and `frozen_hashes.tsv`.
3. **Run.** Generate, audit (no repair) and score.
4. **Analyse.** Run `python -m aiomim.confirm analyse` unchanged.

**The code guard.**
- The draw, the freeze and the run refuse to start if any file under `src/aiomim/` or `studies/confirmatory/`
  differs from the tag. The one exception is `studies/confirmatory/frozen_hashes.tsv`, which freeze writes after the
  tag.
- The run also refuses unless `frozen_hashes.tsv` is committed and matches the frozen records.
- A change needed during the run, such as a transport fix, is made only as a recorded deviation (`--deviation
  "<reason>"`), with its `git diff --stat` logged.
- `--deviation` never excuses a changed prompt or schema. Those are checked against `prompt_hashes.tsv`.
- A Claude Code CLI version other than the registered one (detected at freeze or run), and an analysis of an
  unfinished run, are logged as deviations automatically. Write `results/confirmatory/confirmatory.md`, `.json`
   and `deviations.md`.

## 11. Fixed artefacts (filled in at registration)

| Artefact | Value |
|---|---|
| Registered commit | (tag `confirmatory-protocol-v1`) |
| SHA-256 of `excluded_mims.txt` | `e826e79f63a2f8deb3f332f0bf733864f07535b768153c9a8f4ccf25ea36ba04` (309 MIM numbers) |
| SHA-256 of every system prompt and JSON schema the arms use | `studies/confirmatory/prompt_hashes.tsv` (27 rows) |
| Claude Code CLI version | `2.1.332 (Claude Code)` |
| Analysis code | `src/aiomim/confirm/analysis.py` at the registered commit |

## 12. Data handling

- Curator-written wording and the fact lists are used for scoring and are not redistributed or committed.
- Result files carry per-entry values, counts and entry numbers.
- Generated drafts are machine-written, for expert review, and not clinical guidance.
