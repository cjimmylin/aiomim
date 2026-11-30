# Number and claim check: `latex/formatted_v1.tex`

Checked against `raw_materials/experimental_log.md` (the log), `raw_materials/notes.md` (later sections win) and
`studies/confirmatory/PROTOCOL.md` (the protocol). Findings are ordered from most to least serious. "Sec." means the
paper's section, "log" means a section of the experimental log.

---

## 1. The registered robustness condition is called "not a registered decision" (protocol wording broken)

**Where.**
- Table 1 (`tab:confirm`) caption: "Last column (robustness, not a registered decision): a draft lost to a stopped
  reply scored as zero."
- Appendix Table `tab:app_c_robust` caption: "These rows are not registered decisions." This covers every bottom row,
  including "H1/H2/H3 missing draft scored 0".
- Sec. 3.3 (Completion rules): "Counting a missing draft as zero is a sensitivity analysis throughout."

**What the protocol and log say.**
- Protocol section 6, "Robustness condition": "Each rejected null is recomputed over every entry of the hypothesis's
  set. Where one arm wrote a draft and the other's writer was stopped, the missing draft scores 0. … If the decision
  holds, the result is reported as 'confirmed'; if not, as 'confirmed on completed entries only'."
- Log 18, Robustness and sensitivity: "H2 | missing draft scored 0 | 51 | +1.8 | -1.9 to +4.5 | … | no". It also gives
  "H3 | missing draft scored 0 | 100 | -2.3 | … | no". These two rows are why log 18 reports "rejected; confirmed on
  completed entries only".
- Only the protocol section 7 analyses (complete for every arm, paper-level rule) are sensitivity analyses that carry
  no decision.

**Kind.** Protocol wording broken. The same table prints the registered label that the last column decides and also
says that column is not a decision.

**Fix.**
- Table 1 caption: replace the sentence with "Last column: a draft lost to a stopped writer scored as zero. For H1–H3
  this is the registered robustness condition, which decides between *confirmed* and *confirmed on completed entries
  only*. For H4 and H5 it is an estimate."
- `tab:app_c_robust` caption: replace "These rows are not registered decisions." with "The 'missing draft scored 0'
  rows of H1–H3 are the registered robustness condition (protocol section 6). The rows 'entries complete for every arm'
  and 'paper-level rule', and every H4 and H5 row, are sensitivity analyses or estimates, not registered decisions."
- Sec. 3.3: "Counting a missing draft as zero is a sensitivity analysis, except in Study C. There, for a rejected
  null, it is the registered robustness condition."

## 2. Non-inferiority on claims judged supported: "every arm but the matched table" (claim beyond the log)

**Where.** Sec. 4.1: "Claims judged supported meet a −1-point non-inferiority bound (secondary) for every arm but the
matched table (Appendix~\ref{app:confirm})."

**What the log says.** Log 18, Fidelity:
- "hidden | 95.1 | 97.2 | -2.2 | -3.5 to -0.8 | … | no"
- "cohort_matched | … | -1.9 | -2.7 to -1.1 | … | no"
- "closedbook | … | -50.1 | … | no"

Three arms fail the bound, not one. The paper's own Table `tab:app_c_secondary` also prints "no" for full text hidden
and for memory only.

**Kind.** Claim beyond the log. It also contradicts the paper's own appendix table.

**Fix.** "Claims judged supported meet the −1-point non-inferiority bound (secondary) for the checklist with
completeness pass, the agentic curator and the matched graph. They do not meet it for the matched table (−1.9; 90%
interval −2.7 to −1.1), the hidden-text arm or the memory-only control (Appendix~\ref{app:confirm})."

## 3. Stop sentence names the wrong arm: "the latter … dropped a paper on 3 … entries" (internal inconsistency)

**Where.** Sec. 4.6, Stopped replies: "On fresh entries (28 stops) the agentic curator lost 2 drafts and the
checklist with completeness pass 1, direct reading none; the latter, the matched graph and the matched table dropped a
paper on 3, 5 and 6 entries."

**What the log says.** Log 18, Completion and stops:
- "Direct reading | 100 | 100 | 0 (0) | 0"
- "Checklist draft with completeness pass (recommended) | 51 | 47 | 3 (3) | 1"
- "Evidence graph, matched | … | 5 (5)"
- "Case table first, matched | … | 6 (6)"

"The latter" refers back to direct reading, the last arm named, which dropped nothing. The 3 entries belong to the
checklist with completeness pass. For that arm the protocol (section 7) says "A stopped completeness check on one
paper leaves that paper unrevised. The draft is marked incomplete". So the paper is left unrevised, not dropped from
the draft.

**Kind.** Internal inconsistency: the sentence refers to the wrong arm, against Table `tab:app_c_secondary` and Table
`tab:app_experiments` ("combined arm 3").

**Fix.** "…direct reading none. A stopped completeness check left one paper unrevised on 3 entries of the checklist
with completeness pass, and stopped extraction calls dropped a paper on 5 entries of the matched graph and 6 of the
matched table."

## 4. Study L's lead and direct reading's text cap: the post hoc check is missing (claim beyond the log)

**Where.** Sec. 4.4: "We tested no mechanism, and direct reading and per-paper extraction cap each paper's text
differently (Appendix~\ref{app:settings})." Appendix B gives only the cap rule. No count of cut papers and no check
appear anywhere. The sentence leaves the cap as an unexamined alternative explanation of the +1.9 lead.

**What the log says.** Log, "Study L: direct reading's per-paper text cap (post hoc, stored scores only)":
- Cap rule: "In one prompt direct reading cuts each paper to max(20,000, 600,000 / papers) characters, i.e. 20,000
  for 30 or more papers; per-paper extraction reads up to 180,000."
- Tier A: "direct reading cut 31 of 1509 papers … in 22 of 40 entries; 8 of the cut papers have an in-scope curator
  paragraph, holding 169 of the 4,175 facts scored on direct reading's drafts."
- Tier B: 65 of 1,007 papers cut in 9 of 11 entries; 8 of the cut papers hold 131 of 1,605 facts.
- With "facts about papers direct reading cut also excluded":
  - evidence graph "+1.8 | +1.1 to +2.6 | 27/4/8";
  - case table first "+1.6 | +0.7 to +2.5 | 27/7/5";
  - agentic curator "-0.6 | -1.7 to +0.3 | 12/17/10".

The number of cut papers is now known. Excluding their facts leaves both leads above zero. I found no sentence that
says outright that the count is unknown, but the quoted sentence is now out of date.

**Kind.** Out of date against the log; the paper omits a logged check that bears on its claim. Closest listed kind:
claim beyond the log.

**Fix.**
- Sec. 4.4, replace the sentence with: "Direct reading cuts each paper to 20,000 characters when an entry has 30 or more
  papers, while per-paper extraction reads up to 180,000. In tier A it cut 31 of 1,509 papers in 22 entries; 8 of
  them have a scored paragraph (169 of 4,175 facts). With those facts also excluded (post hoc), the leads are +1.8
  (+1.1 to +2.6) and +1.6 (+0.7 to +2.5). We tested no other mechanism."
- Add "(j) excluding facts about papers direct reading cut in Study L" to the post hoc list in Sec. 3.4.
- Add a matching post hoc row, or a note on the Study L tier A row, in Table `tab:app_experiments`.

## 5. Direct reading's text cap is worded differently in three places (internal inconsistency)

**Where.**
- (a) Sec. 3.2: "Direct reading holds 600,000 characters per prompt and batches above". This omits the per-paper cut
  in one prompt.
- (b) Appendix B: "direct reading holds 600,000 characters per prompt; above that the papers are split into batches of
  that size and the partial drafts merged, and in one prompt each paper is cut to the larger of 20,000 characters and
  600,000 divided by the number of papers". This omits "only a paper longer than a whole batch is cut".
- (c) Appendix `app:large_new`: "Direct reading holds 600,000 characters in one prompt, cutting each paper to the
  larger of 20,000 characters and 600,000 divided by the number of papers; above that, papers are split into batches
  of that size and the partial drafts merged, and only a paper longer than a whole batch is cut." This is complete but
  worded and ordered differently.

**What the log says.** Log 14.1, "Caps that truncated the input": "Direct reading: one prompt holds 600,000
characters; above that the papers are split into batches of that size and the partial drafts merged, and only a paper
longer than a whole batch is cut; in one prompt each paper is cut to max(20,000, 600,000 / papers) characters."

**Kind.** Internal inconsistency in the wording of the cap.

**Fix.** Use one sentence, word for word, in (a), (b) and (c): "Direct reading holds 600,000 characters in one prompt;
above that the papers are split into batches of that size and the partial drafts merged, and only a paper longer than
a whole batch is cut; in one prompt each paper is cut to the larger of 20,000 characters and 600,000 divided by the
number of papers." In (a) this may replace "holds 600,000 characters per prompt and batches above".

## 6. H4 and the completion rule read as rule-dependent equivalence (protocol wording broken)

**Where.**
- Sec. 5, Lessons: "*The completion rule changes conclusions*: H2 is +3.7 on completed pairs but +1.8 with a lost
  draft scored as zero; H4 is −2.7 pairwise but −0.0 on the 94 entries complete for every arm."
- Conclusion: "Stops and the completion rule changed registered conclusions."
- Sec. 4.3, last sentence: "On these 93 entries and on fresh entries complete for every arm … the graph's difference
  is not distinguishable from zero, so H4 is not evidence that it conveys fewer facts in general."

**What the protocol, log and notes say.**
- Log 18: H4 "not rejected", −2.7 (90% −5.1 to −0.6).
- "entries complete for every arm" is a protocol section 7 sensitivity analysis that decides nothing.
- Notes, round 3: "Report that only as a sensitivity analysis, never as equivalence shown."

The H2 contrast is the registered robustness condition. The H4 contrast is an unregistered sensitivity analysis.
Putting the two side by side under "changes conclusions" suggests that another rule would have shown H4. No registered
conclusion was changed; the registered rules decided them.

**Kind.** Protocol wording broken: H4 must never read as equivalent, and the sensitivity rules are not registered
decisions.

**Fix.**
- Lessons: "*The completion rule decides conclusions*: H2 is +3.7 on completed pairs but +1.8 with the lost draft
  scored as zero (the registered robustness condition), so it is confirmed on completed entries only. H4 is −2.7 under
  the registered pairwise rule; on the 94 entries complete for every arm it is −0.0 (−0.9 to +0.8), a sensitivity
  analysis that is not a registered decision and does not show equivalence."
- Conclusion: "Stops and the registered completion rule decided which registered conclusions hold."
- Sec. 4.3: add "(a sensitivity analysis)" after "fresh entries complete for every arm". Also add "; under the
  registered scoring the matched graph conveyed fewer facts on fresh entries, because of stopped extraction calls"
  before "so H4…", or drop the "so H4…" clause.

## 7. Reproducibility statement: "Its gain holds on all entries only under that post hoc fallback" (wrong entry set; protocol wording)

**Where.** Reproducibility statement: "…keeping the unrevised draft when the revision is stopped; this is a project
decision, not a finding. Its gain holds on all entries only under that post hoc fallback (Section~\ref{sec:better})".

**What the log and protocol say.**
- The fallback is post hoc only in the held-out run. Log 15.1: "Added after the paper's first review round (not in the
  evaluation design…)".
- In Study C it is the registered behaviour of the arm. Protocol section 4, `recommended`: "a stopped revision keeps
  the checklist draft".
- Even with that fallback, H2 on all 51 fresh entries is "+1.8 | -1.9 to +4.5 | … | no" (log 18, robustness), because
  one checklist writer was stopped.

The sentence is right for the 41 held-out entries but reads as covering every evaluation.

**Kind.** Wrong entry set; protocol wording.

**Fix.** "In the held-out run its gain holds on all 41 entries only under that fallback (post hoc there; Section
\ref{sec:better}). In Study C, where the fallback is part of the registered arm, the gain is confirmed on completed
entries only (+3.7; +1.8, 90% interval −1.9 to +4.5, with the one stopped checklist writer scored as zero)."

## 8. Arithmetic: "Without partial credit every level falls by 6.4–6.7 points" (wrong number)

**Where.** Sec. 4.3: "Without partial credit every level falls by 6.4--6.7 points, with the order unchanged."

**What the log says.** Log 2.2, primary endpoint against "… fully (no partial credit)":
- graph 48.6 → 42.0 (−6.6);
- direct 49.1 → 42.4 (−6.7);
- agent 48.4 → 41.9 (−6.5);
- table 47.2 → 40.8 (−6.4);
- memory only 15.1 → 10.2 (−4.9);
- recall, then verify 14.6 → 10.1 (−4.5).

The order is indeed unchanged.

**Kind.** Wrong number: the range does not hold for every level.

**Fix.** "Without partial credit the reading strategies' levels fall by 6.4–6.7 points (memory only 4.9, recall then
verify 4.5), with the order unchanged."

## 9. STORM "not at all" (internal inconsistency)

**Where.** Sec. 5, limitation (xii): "Released systems ran at one setting each (PaperQA2 without its agent, STORM not
at all)".

**What the log says.** Log 14.3: "STORM | knowledge-storm 1.1.1 | … | 10 | 0 | 30 | no article produced". Also: "STORM:
completion 0 of 10. The model's safety filter stopped every chain-of-thought prompt of STORM's research stage (30 of 30
fresh requests; the 20 plain outline prompts were answered), so no article was produced". The appendix says the same:
"Entries completed / attempted … 0 / 10", "STORM completed 0 of 10 entries".

The phrase comes from an older notes section, but it reads as "STORM was not run". The rest of the paper says it was
attempted on 10 entries and produced no article.

**Kind.** Internal inconsistency.

**Fix.** "(PaperQA2 without its agent; STORM was attempted on 10 entries but produced no article, because the safety
filter stopped every chain-of-thought prompt of its research stage)".

## 10. Agentic curator's equivalence without its qualifier in the Discussion (dropped hedge)

**Where.** Sec. 5, Lessons: "the agentic curator is within ±2 points on the mean yet worse on 53 entries and better on
31."

**What the log says.** Log 18: H3 "rejected; confirmed on completed entries only". With the two stopped writers scored
as zero: "-2.3 | -4.6 to -0.4 | … | no". The abstract and introduction keep the qualifier; this sentence drops it.

**Kind.** Dropped hedge.

**Fix.** "the agentic curator is within ±2 points on the mean on completed entries (−0.6; −2.3 with its two stopped
writers scored as zero) yet worse on 53 entries and better on 31."

## 11. The abstract's headline scope for "no design conveyed more" (notes rule broken)

**Where.** Abstract: "There, no design conveyed more than reading all papers in one prompt. … A checklist with a
completeness pass added 3.7 points (confirmed on completed entries only)".

**What the notes and log say.** Notes, after the review of v2 of run 2: "Wherever the abstract, introduction or
conclusion says how the designs compare, say in the same sentence that this is for entries with 2–12 references read
in one prompt, and that at the main settings no design conveyed more than direct reading."

Log 18 shows that the `recommended` arm (+3.7) did convey more than direct reading. The next sentence of the abstract
therefore seems to contradict this one, unless "design" is defined to exclude the variants of direct reading.

**Kind.** Notes rule broken; the sentence also reads as internally inconsistent.

**Fix.** "There, on entries with 2–12 references read in one prompt, none of the other designs (tool-using agent,
evidence graph, case table) conveyed more than direct reading." The main-settings clause can stay with the main
comparison, but it should be in the same sentence wherever the main comparison is summarised.

## 12. Abstract: the hidden-full-text entry set (wrong entry set)

**Where.** Abstract: "On 100 entries with 2--12 references, hiding the same papers' full text lowered coverage from
79.8\% to 36.1\% (46 entries)."

**What the log says.**
- Log 6.2: "The entries used are the 49 with a paper read in full that an in-scope curator paragraph is about".
- Also log 6.2: "full text before the repair round 79.8% mean over entries (n = 46)"; "abstract only 36.1% mean over
  entries (n = 46)".

The experiment ran on 49 of the 100 entries and compares 46. "On 100 entries" names the wrong set. The level is a mean
over entries, which the abstract does not say.

**Kind.** Wrong entry set. Under the aggregation note, the level should also be labelled as a mean.

**Fix.** "On the 46 entries (of 100 with 2–12 references) that have a full-text paper a scored paragraph is about,
hiding the same papers' full text lowered mean coverage from 79.8% to 36.1%."

## 13. Rationale for the margin and the threshold is not in the log or the protocol (claim beyond the log)

**Where.** Sec. 3.4, Margin and threshold:
- "The protocol set the 2-point margin between two earlier measurements."
- "H1's 20-point threshold was fixed after the main set had shown +43.7, to test that access dominates rather than
  only that it helps."

**What the log and protocol say.** The protocol fixes Δ = 2 ("The margin Δ = 2 points is fixed") and the H1 threshold
without giving a reason. It points to `docs/experiments-round3.md`, which is not among the sources. The log gives the
two yardsticks (4.2: "95% half-width of 1.0 points … over 93 entries"; 15: "about 3.5 points, and about 5 with the
partly stated ones") but does not say the margin was chosen between them. The timing claim is consistent with the log:
43.7 appears in log 15 (20 November) and the protocol was registered on 28 November. The stated motive is not in the
log.

**Kind.** Claim beyond the log. It may be true in the design document, but it cannot be traced here.

**Fix.** Either cite the design document's rationale, or write: "The protocol fixed a 2-point margin. For scale, it
lies above the replicate-noise half-width (1.0 point over 93 entries; a yardstick, not a test) and below the
reading-better headroom (about 3.5–5 points)." For H1: "H1's 20-point threshold was fixed after the main set had shown
+43.7."

## 14. "No fact went unjudged in any run before the third round of experiments" (claim beyond the log)

**Where.** Appendix B (`app:settings`): "No fact went unjudged in any run before the third round of experiments."

**What the log says.**
- Log 18: every Study C arm has "Facts unjudged | 0". The sentence implies, without support, that facts went unjudged
  in the third round.
- Log 4.5: the main run's "gap and availability analyses: 2 stopped availability replies (one paragraph of 31 facts in
  one entry, one of 19 facts in another) … these facts were unjudged before the fix and stay unjudged."
- That conflicts with log 2.10a ("Facts without an availability judgement: 0") and log 3 ("Unjudged 0").

Flagged as outside the brief: this is an inconsistency inside the log. Someone should confirm whether those 50 facts
are in the 2.10a and 3 tables.

**Kind.** Claim beyond the log (the scope of "before the third round").

**Fix.** "No fact went unjudged in the facts-conveyed scoring of any run (Study C: 0 unjudged in every arm)." Settle
the 50 availability judgements of log 4.5 against log 2.10a before stating any count of unjudged availability
judgements.

## 15. "Held out" definition drops guide learning (notes rule broken)

**Where.** Sec. 3.3, Definitions: "*Held out*: the 2026 and Study C entries from all development, the reading-better
split from those prompts' design only."

**What the notes and log say.**
- Notes, after review of v1 of run 2: "the reading-better test split from the design of the reading-better prompts and
  from guide learning, but not from the development of the main strategies."
- Appendix K of the paper repeats this correctly.

**Kind.** Notes rule broken (minor). "Only" is too narrow.

**Fix.** "…the reading-better split from the design of those prompts and from guide learning, not from the development
of the main strategies."

## 16. Stopped revisions in the main text: the dependence sentence and the "better on more entries" hedge are missing (dropped hedge)

**Where.** Sec. 4.5: "counting such entries as zero puts both below direct reading on the mean (−3.5, −4.8; intervals
including zero)."

**What the log and notes say.**
- Log 15.1, zero rule: "D2 … -3.5 | -11.1 to +2.6 | 28/7/6"; "D4 … -4.8 | -13.2 to +1.9 | 28/11/2". Both arms are
  better on more entries than worse.
- Notes, run 2: "Say both, and say that the gain depends on keeping the draft when the revision is stopped."
- The appendix says both things; the main text says neither.

**Kind.** Dropped hedge / notes rule.

**Fix.** Append: "although each is better on more entries than worse (28/7/6 and 28/11/2); the gain depends on keeping
the unrevised draft when the revision is stopped."

## 17. Status labels disagree between Sec. 3.4 and Appendix Table A1 (internal inconsistency)

**Where.**
- Sec. 3.4 lists "planted errors" under *Exploratory*, and Sec. 4.6 says "The audit (…; exploratory)". Table
  `tab:app_experiments2` labels "Planted single values; unaltered re-audit" as "Secondary; re-audit post hoc".
- Table `tab:app_experiments` labels "conveyed-fact provenance" as post hoc, but the post hoc list (a)–(i) in Sec. 3.4
  does not include it.

**What the log and notes say.**
- Log 3.1 and the notes ("Added after the first review round … Where the conveyed facts came from") make provenance an
  analysis added later.
- Log 11 gives the single-value test as an earlier analysis on the main set.

**Kind.** Internal inconsistency.

**Fix.** Pick one status for the single-value planted test and use it in both places. Add "(j′) the provenance of
conveyed facts" to the post hoc list in Sec. 3.4.

## 18. Table A1, Study L tier B row: entry set and missing direct-reading loss (wrong entry set, minor)

**Where.** Table `tab:app_experiments`, Study L tier B:
- "11 entries with at least 5 papers readable in full and 300,000 supplied characters";
- "case table first: no draft 1; extraction incomplete on 10 (graph) and 9 (table) entries".

**What the log says.**
- Log 17, decisions: "273300 (290,519 supplied characters in round 2) is taken as one of the four round-2 entries…
  although later tier-B entries need 300,000."
- Log 17 completion: "B | Direct reading | 10 | 1 | 0 | … | 16 | 1". Direct reading lost 16 papers in one stopped
  batch.

**Kind.** Wrong entry set (minor).

**Fix.** Entry set: "…and at least 300,000 supplied characters (one entry, 290,519)". Dropout cell: add "direct reading:
16 papers dropped by one stopped batch on 1 entry".

---

## Checked and found correct

**Abstract, main text, figure captions, Tables 1–2, Ethics and Reproducibility statements.**
- About 690 numeric tokens were traced one by one to the log.
- Two are wrong: the "6.4–6.7" range of finding 8, as applied to every level. About 688 are correct in value. Findings
  2, 3, 6, 7, 10, 12 and 16 concern wording, scope or entry set, not the printed numbers.

**Recomputed and correct.**
- Every Δ against its pair of means in Tables 1 and 2. Only H2 (64.6 − 61.0 = 3.6 against +3.7) and the agentic
  curator (48.4 − 49.1 = −0.7 against −0.6) differ, both by rounding, as the captions say.
- Every better/worse/tied triple sums to its entry count. This includes 43/0/0, 32/6/12 = 50, 31/53/14 = 98, 38/38/24
  and 30/52/18 = 100, the Table 2 rows (= 93), the Study M rows (= 93) and the Study L rows (= 39).
- The interactions: 1.9 − (−0.6) = 2.5; 1.9 − (−1.9) = 3.8.
- Reading-better gains: 62.9 − 60.3 = 2.6; 63.4 − 60.1 = 3.3; D4 − D2 = 0.8.
- Shares: 1,246/1,639 = 76%; 1,099/4,221 = 26%; 245/501 = 49%; 2,223/6,498 = 34%; 96/515 = 19%.
- Counts: 1,837 + 283 = 2,120; the stated/partly/not-stated rows sum to 1,639, 4,221, 379 and 6,239; the missed-fact
  table sums to 1,837, 4,282, 379 and 6,498; 28 Study C stops = 3 + 8 + 4 + 6 + 6 + 1; the 7 excluded main entries.

**Appendix tables.**
- 603 table rows were compared with the log. 467 rows (3,877 numbers) match one log row exactly, by a scripted check.
- The other 136 rows (1,670 numbers) combine two log tables. These include the mean/pooled pairs, Table 2, the Study M,
  L and bridge tables, the 15.1 two-rule table and the released-systems tables. They were compared by eye.
- No numeric mismatch was found.
- Prose numbers in the appendices were spot-checked against the log and found correct. Examples: hidden-full-text
  retrieval, reconciliation, the guide's training figures, padding, the large entries, the audit stress test, the 2026
  entries and the ledgers.

**Cross-references.** All `\ref` targets resolve to the intended table, figure or section, and the compiled PDF
contains no "??". Table ranges run upwards.

**Specific points the brief asked for.**
- The registered vocabulary for H1–H5 is used correctly everywhere: confirmed; confirmed on completed entries only
  (twice); not shown; not tested.
- H4 is never called equivalent outright (but see finding 6).
- The STORM description in the appendix is consistent (but see finding 9).
