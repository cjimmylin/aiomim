# fig_audit_coverage — plan (run 3)

Reused from run 2 (/home/user/aiomim/paper/po_run2/plots/fig_audit_coverage), content unchanged: same 13 data
rows, same values, same marker coding, same group headings. Run 3 changes are presentational only: (a) the five
qualifier-deletion rules sit under an indented sub-heading "Qualifier deleted, by rule" so that negation reads as
one rule of the dropped-qualifier class (C5), not as a class of its own; (b) designed for the appendix print width
of 0.6 x 5.5 in = 3.3 in (run 2: 3.0 in, main text).

## Planner

Purpose (outline, Appendix N): which planted errors the claim-level audit flags, which it cannot see by design,
and the unaltered controls. Cleveland dot plot, one row per class (the qualifier class split by deletion rule),
rows grouped under headings by the outcome the design expects.

Visual channels
- y: one row per class / rule, grouped (top to bottom): errors the audit should catch (with the qualifier rules
  nested under a sub-heading); not visible to the audit by design; unaltered controls.
- x: share flagged by the audit, 0-100 %. An item counts as flagged when at least one planted claim was judged
  unsupported or contradicted (log 14.4 'Audit on planted errors', column 'Planted claim flagged'; 'C5 by deletion
  rule', column 'Planted claim flagged'; Sec. 11: "flagged all 60, each on a claim containing the altered value").
  Where no planted claim exists (omitted finding) and for the controls, the paragraph-level count is used (column
  'Paragraph flagged'; 'Control'). Wherever both are logged they are equal, so the axis reads "Flagged by the
  audit (%)".
- right-hand annotation: k/n exactly as logged (n = truth-known items; paragraphs for controls).
- marker: filled dark-grey circle = should be flagged; open square = not visible by design; open circle =
  unaltered control.
- No intervals (none logged).

Every data point (k / n, % = k/n):

| Row label | k | n | % | Source |
|---|---|---|---|---|
| Single value altered | 60 | 60 | 100 | Sec. 11 'Planted errors' ("The audit flagged all 60, each on a claim containing the altered value") |
| Citation swapped, other entry | 30 | 30 | 100 | Sec. 14.4 'Audit on planted errors', C1, Planted claim flagged 30/30 |
| Citation swapped, same entry | 26 | 26 | 100 | ibid., C2, 26/26 (truth known 26 of 30) |
| Sentence moved to other paper | 25 | 25 | 100 | ibid., C3 conflation, 25/25 (truth known 25 of 30) |
| (sub-heading) Qualifier deleted, by rule | - | - | - | ibid., C5 dropped qualifier (no dot drawn) |
| Negation | 8 | 8 | 100 | Sec. 14.4 'C5 by deletion rule', negation, Planted claim flagged 8/8 |
| Hedge | 2 | 8 | 25 | ibid., hedge 2/8 |
| Count | 1 | 4 | 25 | ibid., count 1/4 |
| Zygosity | 0 | 8 | 0 | ibid., zygosity 0/8 |
| "One family/patient" | 0 | 2 | 0 | ibid., single family or patient 0/2 |
| Irrelevant citation added | 0 | 30 | 0 | Sec. 14.4 'Audit on planted errors', C4 over-citation, Planted claim flagged 0/30 |
| Finding omitted | 0 | 30 | 0 | ibid., C6 omitted finding, Paragraph flagged 0/30 (planted claim n/a) |
| Single-value paragraphs (control) | 0 | 60 | 0 | Sec. 11 'Audit control' ("0 of 60 had at least one claim flagged") |
| Paragraphs of other classes (control) | 0 | 113 | 0 | Sec. 14.4 'Control' ("113 paragraphs, 0 flagged (0%)") |

Checks: C5 rules sum to 4+8+8+2+8 = 30 items and 1+2+8+0+0 = 11 flagged = C5 row 11/30 in the main table (the
11/30 total is not drawn; it is caption material, as in run 2). For every class with both columns, paragraph
flagged = planted claim flagged (C1 30, C2 26, C3 25, C4 0, C5 11; C5 rules 1, 2, 8, 0, 0).

Group headings (log wording): C4's and C6's expected outcome is a pass ("the claim takes the best cited paper's
verdict"; "the audit judges only what is written") -> "Not visible to the audit by design". The remaining classes
are planted errors the audit is meant to flag -> "Errors the audit should catch". Controls -> "Unaltered control".
Outcome-based headings from the outline ('Caught' / 'Rarely caught') are not used (as in run 2): they would split
the negation rule from the other four rules of its class; the outcome is read from the dots.

Not in the image (caption): 30 items per class, truth-known counts, rule sizes 2-8 and C5 total 11/30, 2 of 8
negation items count only under the widened claim-selection rule (log 14.4 'Pilot review', C5.5 and C5.18), swaps
are easy cases, not a sensitivity estimate, controls had passed the audit once, all items in evidence-graph drafts.

## Stylist

- Print width 3.3 in (0.6 x 5.5 in ICLR text width), designed 1:1 so pt sizes are final; saved width must stay
  at most 3.3 in after the tight crop. Height from 14 rows + 4 heading lines at ~9.5 pt pitch (the outline's 4:3
  would force a cramped pitch; as in run 2).
- Font: Liberation Sans (Arial metrics), sans-serif. Every text element 7 pt; group headings 7 pt bold; the
  qualifier sub-heading 7 pt regular (it is a row label, not a group).
- Colours: greys only (no strategy colour; the figure compares error classes, all planted in evidence-graph
  drafts). Markers 0.2 grey filled / open; row guide lines 0.85 grey, 0.5 pt; no other grid. Bottom spine only,
  0.6 pt.
- Left column: bold headings at the left edge, row labels indented, the five rule labels indented a second step
  under "Qualifier deleted, by rule". k/n column at right, aligned on the slash.
- x ticks 0, 25, 50, 75, 100; xlim -6..106 so markers at 0 and 100 are not clipped.
- No title, no legend (headings + marker shapes suffice), no caption text in the image.
- Save PNG (PO_OUT, dpi 300, bbox tight) and PDF beside it (fonttype 42).
