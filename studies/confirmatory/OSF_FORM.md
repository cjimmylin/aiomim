# Text for the OSF registration (template "OSF Preregistration")

Paste each block into the matching question of the template. The wording of OSF's questions may differ slightly from
the headings below; the sections follow the template's order. Attach the files listed at the end. Write nothing that
identifies the authors: the paper is under double-blind review.

## Study information

**Title.** Confirmatory test of generation strategies for writing knowledge-base entries from cited papers

**Description.**
- **What the study compares.** Strategies for writing an entry of a curated genetic-disease knowledge base from the
  papers the entry cites, with one large language model doing all the work.
- **Scoring.** Drafts are scored against curator-written per-paper facts (variant descriptions deposited in ClinVar),
  split into fixed fact lists before any draft exists.
- **Why a confirmatory study.** An earlier study on 100 entries, used during development, found three things: access
  to full text dominated agreement; the designs differed from direct reading by a few points; a completeness pass
  added about 3 points.
- **This study.** It tests those findings on 100 entries never used before, under a protocol fixed in advance.

**Hypotheses** (tested in this fixed order, each at α = 0.05; testing stops at the first that is not rejected):
1. **H1.** Reading the full text conveys more than 20 percentage points more curator facts than reading the same
   papers' abstracts only (direct reading, same entries, same facts).
2. **H2.** The checklist-with-completeness-pass strategy conveys more facts than direct reading, on entries with at
   least one paper readable in full.
3. **H3.** The agentic curator is equivalent to direct reading within ±2 points.
4. **H4.** The evidence graph, with extraction at the writer's effort and the writer choosing synopsis terms
   (matched settings), is equivalent to direct reading within ±2 points.
5. **H5.** The case table, at matched settings, is equivalent to direct reading within ±2 points.

## Design plan

**Study type.** Experiment: every arm is applied to every eligible entry (within-entry, paired comparison).
Observational elements: none in the confirmatory tests.

**Blinding.** No human judgement is involved. Fact lists and the judgement of whether the supplied text states each
fact are fixed before any draft of the entry is generated. Scoring is automatic, by the same model, and the analysis
code is fixed at registration.

**Study design.** Seven arms; arm and run order as in the protocol, section 4:
- direct reading;
- agentic curator;
- evidence graph (matched settings);
- case table (matched settings);
- memory-only control;
- the checklist with completeness pass, on entries with a paper readable in full;
- direct reading with full texts hidden, on entries with a full-text paper about which a curator paragraph exists.

No repair round. Every draft gets a claim-level audit without repair, for a secondary fidelity measure.

**Randomization.** The entries are a seeded random draw (seed 20261127), stratified by creation-era band (20 per
band). Entries are processed in a seeded random order. The model has no temperature or seed control.

## Sampling plan

**Existing data.** Registration prior to creation of data. No entry of this study has been drawn, built or run.

**Explanation of existing data.** The candidate pool exists in public resources (OMIM numbers with gene links and HPO
annotations). The draw happens after registration. Every entry used in any earlier run is excluded, by a list attached
to this registration.

**Data collection procedures.** For each drawn entry:
- the reference is built from public resources (NCBI, ClinVar, HPO, MedGen, Europe PMC);
- the cited papers are read as openly licensed full text, abstract or title;
- the fact lists are frozen;
- the arms are run through one model (Claude Opus 5.5 via the Claude Code command line), every reply cached.

A reply stopped by the model's safety filter is recorded and never retried or reworded.

**Sample size.** 100 entries. Expected subsets: about 55 with a paper readable in full (for H2), about 50 with a
full-text paper that a curator paragraph is about (for H1), and 90–95 with both drafts for each of H3–H5.

**Sample size rationale.**
- **H3–H5.** The paired standard deviation in the earlier study was about 5 points. With 90–95 pairs, a two
  one-sided test with margin ±2 at α = 0.05 has about 80% power when the true difference is within ±0.7 points, and
  about 60% at ±1.
- **H2.** About 85% power for a true difference of +1.5 points (standard deviation about 4.1).
- **H1.** Power near 1 for any effect above 30 points; the earlier estimate was 43.7.

**Stopping rule.**
- **Cap.** 12,000 new model calls, counted by a ledger. At the cap the run stops: hypotheses with complete data are
  tested and the others are reported as not tested.
- **No interim analysis.**

## Variables

**Manipulated variables.** The generation strategy (seven arms, above).
- For H1, the access condition: the full text of each full-text paper, or its abstract only.
- Matched settings: per-paper extraction at high reasoning effort (as the writers), and the writer chooses the
  clinical-synopsis terms (and, for the case table, the inheritance) instead of a fixed rule.

**Measured variables.**
- **Primary.** OMIM facts conveyed, computed per entry and averaged over entries: (facts conveyed in full + ½ facts
  conveyed in part) / facts judged. The facts are those of the entry's curator paragraphs about its cited papers, and
  credit goes only to the draft text that cites the paper.
- **Secondary.**
  - share of checkable claims judged supported by the cited paper (claim-level audit);
  - draft length;
  - coverage on facts the supplied text states and does not state;
  - completion and stops.

**Indices.** None beyond the above.

## Analysis plan

**Statistical models.**
- Paired differences, arm minus direct reading, in percentage points, mean over entries.
- 95% and 90% percentile bootstrap intervals over entries: 10,000 resamples, fixed seed 7.

**Inference criteria.** Fixed sequence H1 → H2 → H3 → H4 → H5, each at α = 0.05; a hypothesis is tested only if all
earlier ones were rejected.
- **H1:** lower bound of the 90% interval > 20.
- **H2:** lower bound of the 90% interval > 0.
- **H3–H5:** the 90% interval lies inside (−2, +2), i.e. two one-sided tests.
- **Margin.** It is fixed at 2 points: above the measurement's run-to-run noise (95% half-width about 1 point on 93
  entries) and below most of what improved reading can add (a ceiling of about 3.5 points). Margins of 1.5 and 3 are
  reported as estimates only.

**Data exclusion.** None after drafting. An entry whose reference cannot be built is replaced by the sampler before
any draft.

**Missing data.**
- **Pairwise completion:** an entry enters a comparison if both arms wrote a draft.
- **Robustness:**
  - Each rejected null is recomputed with a missing draft scored 0.
  - If the decision holds, it is reported as "confirmed"; otherwise "confirmed on completed entries only".
  - Also reported: the all-arms-complete rule, and a paper-level rule that excludes facts about papers either arm
    dropped.

**Exploratory analysis.** All secondary measures, the margins 1.5 and 3, and splits by creation era and by how
papers were readable are reported as estimates without claims.

## Other

The analysis code, the exclusion list and the hashes of every prompt and schema are fixed by the attached commit. Any
deviation from this plan will be reported in a deviations file with its reason.

**Files to attach** (from the tagged commit `confirmatory-protocol-v1`):
- `studies/confirmatory/PROTOCOL.md`
- `studies/confirmatory/excluded_mims.txt`
- `studies/confirmatory/prompt_hashes.tsv`
- `src/aiomim/confirm/analysis.py`
- the commit hash, written into the "Other" field
