# Third round of experiments: matched settings, many references, a confirmatory rerun

Design written on 27 November 2026. Nothing here has been run. Sizes and costs are estimates from the per-entry
figures in `paper/materials/experimental_log.md` (sections 2.12, 5, 9, 14.1, 15) and are rough (±30%).

| Gap the paper's reviewers named | Study |
|---|---|
| The matched-settings comparison covers 38 entries chosen with more full text, not the main comparison's 93 | M. Matched settings on all 93 entries |
| No comparable results on entries with many references: safety-filter stops left 0 of 4 large entries complete | L. Many references, with stop handling fixed in advance |
| The main strategies were developed on their evaluation entries; equivalence was never tested with a margin set in advance | C. Confirmatory rerun on fresh entries with a registered protocol |

## Rules common to all three

- One model for everything, as before (Claude Opus 5.5 through the Claude Code command line, replies cached). No
  other provider, no second model family, no human annotation.
- Primary measure as before: OMIM facts conveyed, `(present + ½ partial) / judged facts`, mean over entries, scored
  against fact lists fixed before any draft of that entry exists.
- **Unrepaired drafts.** The primary comparisons use drafts before the audit's repair round, for every arm. Repair
  moved coverage by 0.2 points in the hidden-full-text experiment (log 6.2), it is the largest cost, and it is applied
  to all arms alike or to none. Where the paper's earlier figures are post-repair, the comparison is reported both ways.
- **Stopped replies.** A reply stopped by the model's safety filter is recorded and never retried, reworded or
  obtained another way. Which units a stop removes is fixed below, per study, before any run.
- **Pairwise completion.** Each comparison uses the entries on which both of its arms wrote a draft (not only the
  entries every arm completed), so one arm's stops do not remove entries from the other comparisons. The earlier
  all-arms rule and "a missing draft counts as zero" are reported as sensitivity analyses.
- **Paired statistics as before.** Paired difference in points, 95% percentile bootstrap interval over entries
  (10,000 resamples, seed 7), better / worse / tied, exact two-sided sign test.
- **Fixed in advance.** Entries, arms, hypotheses, tests and the analysis code are fixed in this document and its code
  before any run. Anything that changes is listed under "Deviations" with the reason. Each study has a call cap
  (a ledger, as in round 2); a study that hits its cap reports what finished and makes no claim from the rest.
- Curator-written wording and the fact lists stay out of git and `results/`.

---

## M. Matched settings on all 93 entries

**Question.** On the main comparison's 93 entries, how much of the extract-then-write strategies' gap to direct
reading comes from settings rather than the representation, and which of the two settings is responsible?

**Why the earlier ablation could not answer it.** It ran on 38 entries selected for full text; on those entries the
evidence graph was already +1.0 at the main settings, so its +1.8 when matched was mostly an entry-set effect (log 5).
It also changed two things at once: extraction effort (medium to high) and who sets the synopsis terms (a rule or the
writer).

**Entries.** The main comparison's 93 entries (`evalsets/omim100.tsv`, the entries complete for every strategy in
run `omim100`). No new entries.

**Arms.** A 2 × 2 design for each extract-then-write strategy, plus direct reading:

| Arm | Extraction effort | Synopsis terms | Status |
|---|---|---|---|
| Direct reading | – | writer | rebuilt from the cache (main run's writer reply), scored unrepaired |
| Evidence graph, main | medium | rule | rebuilt from the cache, scored unrepaired |
| Evidence graph, effort only | high | rule | new writer call; high-effort extraction from the cache where `ablation40` ran it, new for the other 53 entries |
| Evidence graph, synopsis only | medium | writer | new writer call on the main run's cached extraction |
| Evidence graph, matched | high | writer | as `kg_matched`; cached for the 40 ablation entries, new for the other 53 |
| Case table first: the same four cells | | | as for the evidence graph (`cohort_matched` for the matched cell) |
| Agentic curator, main | – | writer | rebuilt from the cache and scored unrepaired; needed only as Study L's small-entry baseline |

The two new cells need one code change: the evidence-graph and case-table strategies take extraction effort and
synopsis source as two independent settings instead of the single `matched` switch. The prompts do not change.
Rebuilding a main-run draft runs the strategy with a cache-only model; a cache miss is an error, never a fresh call.

**Endpoint.** OMIM facts conveyed on unrepaired drafts, against the existing frozen fact lists (log 1.1).

**Hypotheses** (the matched comparison is what the reviewers asked for, so it is primary; the factorial effects
explain it):

- Primary, two comparisons, Holm-adjusted: evidence graph matched minus direct reading; case table matched minus
  direct reading. Two-sided.
- Secondary, per strategy:
  - the effect of extraction effort (high minus medium, averaged over the two synopsis settings);
  - the effect of the synopsis setting (writer minus rule, averaged over the two effort settings);
  - their interaction.

  On facts conveyed the synopsis effect is expected to be near zero: the synopsis cannot change which facts are
  extracted, though the writer's output schema differs. On the synopsis measures (HPO F1 exact and hierarchical) it is
  the main effect of interest.
- Secondary: the primary comparisons on the facts the supplied text states, and within the access groups used in log
  2.9, labelled observational.
- Bridge to the paper: the matched minus main difference on the 38 ablation entries, recomputed on unrepaired drafts,
  next to the same difference on the other 55. This shows whether the earlier +1.8 was an entry-set effect.

**Stops.** A stopped extraction call drops its paper (as before). A stopped writer call leaves no draft. The earlier
ablation lost 1–2 of 40 entries per high-effort arm, because high-effort extraction was stopped on papers that had
gone through at medium effort. Expect 3–6 of the 53 new entries to lose a paper or a draft in a high-effort cell.
Sensitivity analyses:
- a missing draft counted as zero;
- facts about papers any arm of the comparison dropped excluded from both arms (the paper-level rule of Study L).

**Power.** The paired difference from direct reading has a standard deviation of about 4.6–5.7 points (from the
intervals in log 2.3 and 5). With about 88 entries complete for a pair, the 95% interval's half-width is about 1.0–1.2
points. The smallest difference detected with 80% power is about 1.4–1.7 points.

**Size and cost (new calls, list price).**

| | Standard | Small |
|---|---|---|
| Cells | full 2 × 2 for both strategies | effort only and matched (no synopsis-only cell) |
| High-effort extraction | ~550 calls | ~550 calls |
| New writer calls | ~480 | ~290 |
| Scoring (fixed-fact marking and synopsis) | ~4,300 calls, ~850 drafts | ~2,900 calls, ~570 drafts |
| Total | ~5,300 calls, ~$300 | ~3,700 calls, ~$210 |
| Cap | 6,000 calls | 4,200 calls |

**Outputs.**
- `results/matched93/matched93.md` and `.json`.
- The 2 × 2 tables.
- The primary comparisons.
- The bridge table.
- Completion and stops per cell.

---

## L. Many references, with stop handling fixed in advance

**Question.** Does the order of the designs change when an entry cites many papers? Two kinds of "large" are kept
apart:
- **many papers, little text** (most references readable only as abstracts);
- **many papers and much text** (many references readable in full).

**What went wrong before, and why it needs no workaround.** Stops grew with the amount of text, not with the number
of references.
- Entries with 30–75 references and up to about 215,000 characters completed well: 10 of 12 were complete for every
  strategy (log 9).
- In the four entries with 375,000–1,000,000 characters (log 14.1):
  - direct reading's writer was stopped on 3;
  - the agentic curator was stopped on 2;
  - every evidence-graph and case-table draft lost papers to stopped extraction calls (37 and 25 papers).

The earlier rule also discarded a direct-reading draft when one of its batches was stopped, while the extract-then-write
strategies kept their drafts and only lost the stopped paper. The rules below remove that asymmetry and score only
what every compared arm actually read. They retry nothing and reword nothing.

**Stop rules (all strategies, fixed before any run).**
- R1. A stopped per-paper call drops that paper; the draft is written from the rest (unchanged).
- R2. A stopped direct-reading batch drops that batch's papers; the merge combines the remaining partial drafts. A
  stopped merge or a stopped single-prompt writer leaves no draft. This is new; it gives direct reading the rule R1
  already gives the other strategies.
- R3. Batch size stays at 600,000 characters, the method as specified. A secondary arm with 150,000-character batches
  runs in tier B only, labelled a variant of direct reading. Smaller units mean a stop removes fewer papers.

**Scoring rule (fixed before any run).** For each pair compared:
- an entry counts if both arms wrote a draft;
- facts about papers that either arm dropped are excluded from both arms;
- the share of facts excluded is reported for every pair and entry.

The earlier entry-level rule is a sensitivity analysis.

**Entries.** No entry in any existing evaluation set or run (297 MIM numbers, `evalsets/` and `runs/`).
- **Tier A, many papers (40 entries).** The main set's eligibility rules with 30–75 references, drawn at random:
  - not selected for full text;
  - stratified by creation era, with quota a stratum cannot fill handed to the others (`evalset.sample(...,
    fill_short=True, prefilter=True)`);
  - seed fixed in the study's protocol commit.

  The earlier walk found about 6% of candidates eligible at 30–150 references (3,417 walked for 200;
  `evalsets/largeft8.tsv`), and about half of those had 75 references or fewer, so the draw walks roughly
  1,000–1,500 candidates. Most will be classic entries.
- **Tier B, much text (12 entries).**
  - The four entries the round-2 rule selected but did not run: 603075, 222100, 273300, 312750.
  - Then the next eight from the same rule's shortlist in its rank order, with at least 5 references readable in full
    and at least 300,000 supplied characters. Where the shortlist runs out, the round-2 rule is applied to a new seeded
    sample.
  - The four entries already run in round 2 are not rerun; under the new rules their stored drafts are rescored where
    the stored outputs allow it, as a separate row.

**Arms.** Direct reading (R2), agentic curator, evidence graph and case table first at the main settings; in tier B,
also direct reading with 150,000-character batches. Generation and scoring only, unrepaired, as in round 2.

**Analysis (estimation, not confirmation).**
- Primary estimand: each design minus direct reading in tier A, under the scoring rule above, with intervals.
- The interaction with entry size: tier A's difference minus the same difference on the 93 small entries (unrepaired,
  from Study M). Interval by resampling both sets.
- Tier B: completion, papers and facts excluded per pair, and the paired differences, reported without a test. With 12
  entries the intervals are indicative only.
- Secondary: the same on facts the supplied text states, and split at tier A's median of supplied characters.

**Expected completion.**
- Tier A: like log 9, about 85–90% of entries with a draft from every arm.
- Tier B: about half the entries lose a direct-reading or agent draft at the writer.
  - Under R2, batched entries keep a draft.
  - Under the scoring rule, about 10–20% of the extract-then-write strategies' papers are excluded.

The number of tier-B entries usable for each pair is reported, not assumed.

**Power (tier A).** The paired standard deviation in the 30–75-reference tier was about 6 points (log 14.1, 11
entries). With about 35 usable entries, the half-width is about 2 points. The interaction's half-width with the 93
small entries is about 2.2 points. This is enough to see a change in order of 3 points or more, not a 1-point one.

**Size and cost (new calls, list price).**

| | Standard | Small |
|---|---|---|
| Tier A | 40 entries, ~7,600 calls, ~$430 | 24 entries, ~4,600 calls, ~$260 |
| Tier B | 12 entries, ~4,300 calls, ~$330 (with the 150,000-character arm) | 8 entries, ~2,700 calls, ~$210 (without it) |
| Total | ~11,900 calls, ~$760 | ~7,300 calls, ~$470 |
| Cap | 13,000 calls | 8,000 calls |

**Code.**
- R2 in `strategies/direct.py`'s batch path, recorded in `meta.direct_batching`.
- The pairwise paper-level scoring rule in `compare.py`, with the share of facts excluded.
- The tier-B batch size as a run setting.
- A draw script that writes the entry lists with their selection log, as `evalsets/largeft8.tsv` does.

**Outputs.** `results/manyrefs/manyrefs.md` and `.json`, with completion, exclusions, differences and the
interaction.

---

## C. Confirmatory rerun on fresh entries with a registered protocol

**Question.** On entries never used to develop or evaluate anything, do the paper's claims hold?
- Access to full text bounds agreement.
- No design differs from direct reading by more than a margin set now.
- The adopted default (checklist with completeness pass) conveys more than direct reading.

**Entries.**
- A fresh draw of 100 entries with the main set's eligibility rules (2–12 references, a mapped causal gene, at least 5
  phenotype annotations, at least one in-scope curator paragraph), 20 per creation-era band, excluding the 297 MIM
  numbers already used.
- The seed is written into the protocol commit before the draw, and the draw runs after that commit.
- About 3,700 eligible unused entries exist: 6,573 unused candidates, of which about half qualify, judging by the
  omim100 walk (99 of 192 walked, from 36% in the classic band to 80% in 610000–615999).
- About half the entries will have a paper readable in full with an in-scope paragraph (49 of 100 in omim100). These
  form the subset for hypotheses H1 and H2 below.

**Arms (fixed now).**

| Arm | On | Settings |
|---|---|---|
| Direct reading | all | as in the paper |
| Agentic curator | all | as in the paper |
| Evidence graph | all | matched: high-effort extraction, writer chooses synopsis terms |
| Case table first | all | matched |
| Memory only (control) | all | as in the paper |
| Checklist with completeness pass (`recommended`) | entries with a paper readable in full | as adopted, with its fallback (a stopped revision keeps the checklist draft) |
| Direct reading, full text hidden | entries with a full-text paper an in-scope paragraph is about | as in log 6.2, abstract only |

The extract-then-write strategies run at matched settings, the comparison the reviewers asked for. Study C therefore
confirms the matched comparison, not the main comparison's settings. This is decided now, whatever Study M finds.

**Scoring.**
- Fact lists and the "stated in the supplied text" judgements are made for every entry before any draft exists, and
  their hashes are committed.
- Every draft gets the claim-level audit without repair, for the fidelity measure.
- Primary endpoints use unrepaired drafts (rules above).

**Hypotheses, in a fixed testing order.** Each hypothesis is tested at α = 0.05 only if every earlier one was
rejected. The first failure ends confirmatory testing, and later hypotheses are reported as estimates. This keeps the
family-wise error rate at 0.05 without splitting α.

| Order | Hypothesis | Comparison | Test | Entries |
|---|---|---|---|---|
| H1 | Access: full text minus abstract only exceeds **20 points** | direct reading vs the same with full text hidden, both unrepaired | one-sided, lower 95% bound > 20 | full-text subset (~50) |
| H2 | Reading better: `recommended` minus direct reading > 0 | both unrepaired | one-sided, α = 0.05 | entries with a paper read in full (~55) |
| H3 | Agentic curator equivalent to direct reading within ±Δ | paired difference | TOST: 90% interval inside (−Δ, +Δ) | all, pairwise complete (~95) |
| H4 | Evidence graph (matched) equivalent within ±Δ | paired difference | TOST | all, pairwise complete (~92) |
| H5 | Case table (matched) equivalent within ±Δ | paired difference | TOST | all, pairwise complete (~90) |

Order follows expected power, so the strongest claims are tested first. The equivalence tests use the bootstrap
interval, with the t-based interval reported beside it.

**The margin, set now: Δ = 2 points of OMIM facts conveyed.**
- **Above the measurement's noise.** Repeating generation, audit and scoring moved the paired difference with a
  standard deviation of 5.0 points per entry. That is a 95% half-width of about 1.0 point on 93 entries (log 4.2).
  Re-judging alone moved it by under 1 point (log 4.1). A margin below about 1 point would ask for agreement the
  measurement cannot show.
- **Below the gains that matter.** The ceiling for any change to how papers are read is about 3.5 points, or 5 with
  partly stated facts (log 15). The adopted improvement adds 2.6–3.3 points. A margin of 2 points means "differs by
  less than most of what reading better can add". It is under 5% of the 43.7-point access effect.
- **Sensitivity.** Δ = 1.5 and Δ = 3 are reported as estimates only. No claim is made from them.

**H1's 20-point threshold.** It is a third of the hidden-text effect seen before, well above any strategy difference.
It is chosen so that H1 confirms that access dominates, not only that the effect is above zero.

**Sample size.**
- H3–H5: paired standard deviation about 5 points (log 2.3: 3.2 for the agent, 4.9 for the graph, 5.7 for the case
  table). Under TOST at α = 0.05 with 80% power:

  | True difference | Complete entries needed |
  |---|---|
  | 0 | 54 |
  | ±0.5 | 69 |
  | ±1.0 | 155 |

  A draw of 100 gives about 90–95 pairwise-complete entries per comparison, so power is about 80% or more if the
  true difference is within about ±0.7 points; at ±1 point it falls to about 60%.
- H2: standard deviation about 4.1 (log 15.1). With about 55 entries, power exceeds 95% for the earlier +3.1 and is
  about 85% for +1.5.
- H1: power is near 1 for any effect above 30 points.

**Completion and sensitivity.**
- Pairwise completion. Sensitivity analyses: a missing draft counted as zero; the all-arms rule; the paper-level rule
  of Study L.
- The confirmatory test uses the pairwise set. A hypothesis is reported as confirmed only if its conclusion also holds
  under "missing counts as zero". Otherwise it is reported as "confirmed on completed entries only".

**Secondary (estimates, labelled; no claims).**
- Claims judged supported for each arm minus direct reading, with the non-inferiority margin −1 point. For
  `recommended` this answers "no loss of fidelity" with a margin and an interval.
- Draft length beside every coverage difference.
- Facts the supplied text states and does not state.
- The memory-only control by creation era.
- Completion and stops per arm.
- Equivalence at the main settings is not tested: Study C fixes the matched settings.

**The registered protocol: what is fixed before the draw.** Order of operations:
1. Write `studies/confirmatory/PROTOCOL.md` from this section: entries rule, seed, arms, settings, hypotheses, order,
   margin, tests, sensitivity rules and stop rules.
2. Write the analysis code `src/aiomim/confirm/analysis.py`, test it on synthetic data with known answers (an
   equivalent arm, a non-equivalent arm, a lost entry), and commit it with the protocol. The model ID, effort settings,
   CLI version and SHA-256 of every system prompt and schema are recorded in the protocol.
3. Tag the commit (`confirmatory-protocol-v1`) and push it. Its timestamp is the registration. Registering the same
   files on OSF is stronger, but publishing outside the repository is your decision.
4. Draw the entries, build the reference, freeze the fact lists and "stated" judgements, and commit the entry list
   with the hashes of the fact lists, before any draft is generated.
5. Generate, audit (no repair) and score. Nothing is looked at between steps 4 and 6 except completion counts and the
   call ledger.
6. Run the committed analysis unchanged. Any deviation (a code fix, a cap reached, an entry that could not be built)
   goes into `results/confirmatory/deviations.md` with its reason. A deviation that touches a hypothesis's data is
   disclosed next to that hypothesis.

**Size and cost (new calls, list price).**

| | Standard | Small |
|---|---|---|
| Entries | 100 | 80 (16 per band) |
| Arms | all seven above | without the memory-only control; audit only on direct reading and `recommended` |
| Per entry | ~106 calls, ~$8.6 | ~90 calls, ~$7 |
| Total | ~10,600 calls, ~$860 | ~7,200 calls, ~$560 |
| Power for H4 at true difference ±0.5 | ~80% | ~70% |
| Cap | 12,000 calls | 8,000 calls |

**Outputs.**
- `results/confirmatory/confirmatory.md` and `.json`, with one line per hypothesis: estimate, interval, test, decision.
- The secondary tables and the deviations file.

---

## Order and budget

1. **M first.** It uses existing entries, it gives Study L its small-entry baseline, and its code (independent effort
   and synopsis settings) is needed by Study C's matched arms.
2. **L and C** can then run in parallel. C's protocol must be committed and tagged before its draw.

| | Standard | Small |
|---|---|---|
| M | ~5,300 calls, ~$300 | ~3,700 calls, ~$210 |
| L | ~11,900 calls, ~$760 | ~7,300 calls, ~$470 |
| C | ~10,600 calls, ~$860 | ~7,200 calls, ~$560 |
| All three | ~27,800 calls, ~$1,920 | ~18,200 calls, ~$1,240 |

For scale: every run so far used 45,291 calls (about $3,587 at list price; log 13).

## Decisions before any run

- Standard or small size, per study.
- The margin Δ = 2 points (recommended above), or another value. It must be fixed before Study C's draw.
- Rule R2 for direct reading's batches, and the tier-B variant with 150,000-character batches.
- Whether to register Study C's protocol outside the repository (OSF), in addition to the pushed tag.

## Decisions (27 November 2026, before any run)

- All three studies at the standard size, with the caps above (M 6,000 calls; L 13,000; C 12,000).
- Rule R2 adopted, and tier B includes the direct-reading variant with 150,000-character batches.
- The equivalence margin is fixed at Δ = 2 points of OMIM facts conveyed, with Δ = 1.5 and 3 reported as estimates
  only.
- Study C runs the evidence graph and the case table at matched settings, as designed.
- Study C's protocol is registered by the pushed git tag `confirmatory-protocol-v1` only. OSF registration was first
  approved, then withdrawn ("don't register OSF for now", 27 November 2026). The draw follows the tag. An OSF copy made
  after the draw would be a timestamped archive, not a preregistration. The text for the OSF form is kept in
  `studies/confirmatory/OSF_FORM.md`.

## Deviations and findings before the runs (27 November 2026)

- **Exclusion list.** "297 MIM numbers" in sections L and C was miscounted: the count included non-entry lines of
  `evalsets/largeft8.tsv`'s header. The entries in evalset data rows, run folders and the round-2 shortlist number 266.
  Study C's protocol computes the list from the files and records its hash.
- **Tier B has 11 entries, not 12.** The round-2 shortlist gave four. The new seeded sample (seed 31128; 200 eligible
  of 6,061 walked) gave three more with at least 5 references readable in full and at least 300,000 characters. No
  further sample was drawn, because tier B is descriptive. Every step is logged in `evalsets/manyrefs_b12.tsv`.
- **R2 recovers nothing on the four round-2 large entries.** A cache-only replay shows the following. For 155600 and
  168600, both of direct reading's batches had been stopped. 152700's draft is unchanged. 114500 was a stopped single
  prompt. The expectation "under R2, batched entries keep a draft" did not hold for them.
- **The 150,000-character variant** batches any entry over 150,000 characters, not only entries over 600,000. Below
  600,000 the main arm uses one prompt, so the variant differs from it there too, as intended.
- **Judge retries after a stop (a rule break found in existing code, fixed for every study).**
  - What happened: `facts.map_covering` re-asked a judge reply that had failed, with a note appended about covering
    every fact number. It did this for replies the safety filter had stopped too, which breaks the rule that a stopped
    reply is never retried with a changed prompt.
  - How often (corrected after the rescoring of 30 November, `docs/rescoring-2026-11.md`): 2 judge replies in
    all earlier experiments had been stopped, both availability judgements in the omim100 gap analyses. The
    reworded retry was sent for both, and both retries were stopped too, so no score ever came from one. The figure
    "46 of 12,244" given first was a miscount: it included stopped claim-audit replies and empty replies that no
    scoring step requests.
  - Since 27 November 2026 a stopped judge reply is not re-asked, and its facts stay unjudged.
  - Study M had no stopped judge reply before the fix. Study L's runner already blocked the retry.
  - The earlier experiments' scores are unchanged until they are rescored. Rescoring needs no new model call: the
    stopped replies are cached.

## Results: Study M — `results/matched93/matched93.md`

Run 27–28 November 2026. All 93 entries × 10 cells. 3,669 new calls (about $232 at list price), 2 stopped extraction
calls, no errors, no draft lost. Unrepaired drafts, OMIM facts conveyed, mean over entries.

- **Primary.** Neither matched design differs from direct reading (Holm-adjusted sign tests 1.000 and 0.771):

  | Matched design minus direct reading (93 entries) | Points | 95% interval |
  |---|---|---|
  | Evidence graph | −0.1 | −1.1 to +0.8 |
  | Case table | −0.9 | −2.2 to +0.3 |

  Both intervals lie inside ±2 points, but Study M did not register an equivalence test.
- **Effort, not synopsis.**
  - Raising extraction effort adds +0.6 points to the evidence graph (−0.3 to +1.5) and +1.1 to the case table (+0.3
    to +1.8).
  - Letting the writer choose synopsis terms changes facts conveyed by −0.2 and −0.1 points.
  - Higher effort lowers synopsis HPO F1 exact by about 1 point for both strategies.
- **The earlier matched result was an entry-set effect.**
  - Evidence graph, matched minus direct reading: +1.7 on the ablation's 38 entries (as before) but −1.3 (−2.6 to
    −0.3) on the other 55.
  - Case table, matched minus main: +2.3 on the 38 entries and +0.1 on the other 55. So the case table's settings
    step, too, is concentrated in the entries with more full text.
- **By access group (observational).** The matched case table falls behind direct reading as full text grows: +0.9
  with abstracts only, −2.5 under half full text, −4.4 (−7.8 to −1.4) at half or more. The matched evidence graph does
  not: +0.1, −0.5, −1.1.
- **Sensitivity.** The all-arms rule (90 entries), a missing draft counted as zero (none was missing) and the
  paper-level rule (0.4% and 0.9% of facts excluded) leave the primary results inside their intervals.

## Results: Study L — `results/manyrefs/manyrefs.md`

Run 27–29 November 2026, over four windows. Tier A: 40 entries × 4 arms. Tier B: 11 entries × 5 arms. The four round-2
entries were re-scored under R2. 8,973 new calls (about $569 at list price), 84 stopped calls (none retried), 1 error.
Unrepaired drafts, main settings, OMIM facts conveyed, pairwise with the paper-level rule.

- **Tier A (30–75 references, all read in one prompt).** The extract-then-write designs pull ahead:

  | Design minus direct reading (39 entries) | Points | 95% interval | Better/worse | Sign p |
  |---|---|---|---|---|
  | Evidence graph | +1.9 | +1.1 to +2.8 | 27/5 | <0.001 |
  | Case table | +1.9 | +0.9 to +2.9 | 27/7 | 0.001 |
  | Agentic curator | −0.7 | −1.8 to +0.2 | 12/18 | 0.362 |

  - On the facts the supplied text states, the evidence graph's lead is +4.2 (+2.2 to +6.3).
  - The lead is the same in both halves of tier A split at median supplied characters (61,781): +1.8 and +2.0 for
    the graph. So it follows the number of papers, not the amount of text.
  - Sensitivity: the entry-level rule (35 entries) gives the same figures. With a missing draft counted as zero
    (direct reading lost one entry) the leads are +3.2.
- **Interaction with entry size.** Tier A's difference minus the same difference on Study M's 93 small entries:
  - evidence graph +2.5 (+1.2 to +3.8);
  - case table +3.8 (+2.2 to +5.3);
  - agentic curator 0.0 (−1.3 to +1.1).

  The order of the designs changes with the number of references. Study L was designed for estimation, not
  confirmation.
- **Tier B (much text, 11 entries, descriptive).** The intervals are indicative only:

  | Arm minus direct reading | Points | 95% interval |
  |---|---|---|
  | Evidence graph | +3.5 | −0.7 to +8.0 |
  | Case table | +2.9 | −0.4 to +7.1 |
  | Agentic curator | −0.2 | −2.8 to +2.0 |
  | Direct reading with 150,000-character batches | +4.7 | +0.1 to +10.1 |

  - The 150,000-character variant's figure excludes 12.8% of facts, almost all from one entry. On 105400, a stopped
    batch dropped 93 papers.
  - Under R2 one tier-B direct-reading draft was kept with 16 papers dropped. Without R2 it would have had no draft.
- **The round-2 large entries.** Only one entry is comparable; R2 recovered no draft there (see the deviations above).

## Results: Study C (confirmatory) — `results/confirmatory/confirmatory.md`

The protocol was registered by commit `9c3ce2e` on the pushed branch (the tag was not pushed: see
`results/confirmatory/deviations.md`, the only deviation). The run took 28–29 November 2026. 100 fresh entries were
drawn, all frozen, and every arm reached a final result on every entry. 9,409 new calls (about $746 at list price) of
the 12,000 cap; 28 stopped calls, none retried. The analysis is the registered code, run unchanged on a finished run.

| # | Hypothesis | Difference | 90% interval | Result |
|---|---|---|---|---|
| H1 | Full text minus abstract only > 20 points (43 entries) | +51.9 | +47.3 to +56.4 | **Rejected; confirmed** (also with missing drafts as zero) |
| H2 | Checklist with completeness pass minus direct reading > 0 (51 entries) | +3.7 | +2.4 to +5.0 | **Rejected; confirmed on completed entries only** |
| H3 | Agentic curator within ±2 of direct reading (100 entries) | −0.6 | −1.5 to +0.3 | **Rejected (equivalent); confirmed on completed entries only** |
| H4 | Evidence graph, matched, within ±2 (100 entries) | −2.7 | −5.1 to −0.6 | **Not rejected**: equivalence not shown |
| H5 | Case table, matched, within ±2 (100 entries) | −4.5 | −7.0 to −2.4 | Not tested (fixed sequence); as an estimate, also outside the margin |

**Missing drafts scored as zero.** H1 stays confirmed. H2's lower bound falls below zero (+1.8, −1.9 to +4.5): one
checklist writer was stopped, leaving no draft. H3's interval leaves the margin (−2.3, −4.6 to −0.4): two agentic
curator writers were stopped.

**Why H4 failed.** The protocol counts a draft that lost papers to stopped extraction calls as scored (section 7). The
matched evidence graph lost one paper on each of 5 entries, which cost every fact about those papers. On the 94
entries complete for every arm, the graph is at −0.0 (−0.9 to +0.8), and under the paper-level rule at −0.4 (−1.5 to
+0.6). Both are inside the margin, but neither is the registered test. The registered answer is that equivalence of
the matched evidence graph with direct reading was not shown. The shortfall comes from facts lost to stopped
extraction calls, not from a worse reading of the papers it read.

**The case table, matched** (H5, an estimate) is behind direct reading even on the complete entries: −2.0 (−3.3 to
−0.8). The gap is largest on papers readable in full: −10.3 (−17.0 to −4.3). This is the same pattern as in Study M.

**Secondary estimates (no claims).**

| Arm minus direct reading | Claims judged supported (points) | 90% interval |
|---|---|---|
| Checklist with completeness pass | +0.4 | −0.3 to +1.1 |
| Agentic curator | +0.8 | +0.3 to +1.3 |
| Evidence graph, matched | +0.2 | −0.3 to +0.7 |
| Case table, matched | −1.9 | −2.7 to −1.1 |
| Abstract only (hidden full text) | −2.2 | −3.5 to −0.8 |

The first three meet the −1-point non-inferiority bound.

- **Draft length.** The checklist with completeness pass writes 41% more characters (12,337 against 8,732).
- **Memory-only control by creation band.** It conveys 19–24% of facts in the four older bands and 2.4% in the
  newest (620000 onward), while direct reading conveys 44–58% in every band.
