# fig_reading_better: plan

Type: plot (three panels, shared row labels), full text width, about 21:9. Figure canvas 6.05 x 2.85 in; with the row labels and keys the saved image is 6.93 x 3.30 in, so it prints at about 100% at 7 in and no text falls below 7 pt.
Source: RUN/raw_materials/experimental_log.md, sections 15, 15.1 and 18 only. All arms unrepaired;
baseline = direct reading before repair.

## Rows (top to bottom; labels drawn once, left of panel a)
| y | Label | Colour | Marker |
|---|---|---|---|
| 0 | Checklist (38) | #8C8C8C | circle |
| 1 | Completeness pass (38) | #3D6F98 | circle |
| 2 | Three-draft merge (38) | #555555 | circle |
| 3 | Checklist + completeness (35) | #003A5E | circle |
| 4.6 (small gap) | Checklist + completeness, fresh (50) | #003A5E | square |

Direct reading (the reference) = #0072B2: the zero line in (a) and (b), and the hollow baseline markers in (c).

## Panel (a) All facts, arm minus direct reading (points), 95% CI as thin line
Filled marker (y - 0.15) = entries every compared arm completed:
- Checklist +1.6 [+0.5, +2.7]  (log 15, "All facts", D1)
- Completeness +2.6 [+1.7, +3.6]  (log 15, "All facts", D2)
- Merge +3.1 [+2.1, +4.2]  (log 15, "All facts", D3)
- Combined +3.3 [+2.0, +4.7]  (log 15, "D4: All facts", D4 - baseline, 35 entries)
- Fresh +3.7, 95% [+2.2, +5.3], 90% [+2.4, +5.0] as thick segment  (log 18, Hypotheses table, H2, 50 pairs)
Hollow marker (y + 0.15) = a lost entry counted as zero:
- Checklist +1.7 [+0.7, +2.8]  (log 15.1, All facts, "A missing draft counted as zero", 41 entries)
- Completeness -3.5 [-11.1, +2.6]  (same table)
- Merge +3.0 [+2.1, +4.1]  (same table)
- Combined -4.8 [-13.2, +1.9]  (same table)
- Fresh +1.8, 95% [-2.7, +4.8], 90% [-1.9, +4.5] as thick segment  (log 18, Robustness, H2 "missing draft scored 0", 51 pairs)
x from -14 to +7, vertical line at 0.

## Panel (b) Facts the supplied text states (filled, y - 0.15) / does not state (hollow, y + 0.15), 95% CI
- Checklist +1.4 [+0.0, +2.7] / -0.3 [-1.9, +1.3]  (log 15, 38 / 36 entries)
- Completeness +3.4 [+2.1, +4.8] / -0.1 [-1.3, +0.7]  (log 15)
- Merge +2.9 [+1.7, +4.2] / +1.5 [+0.4, +2.7]  (log 15)
- Combined +4.6 [+2.6, +6.6] / +0.2 [-1.2, +1.8]  (log 15 D4, 35 / 33 entries)
- Fresh +4.4 [+2.4, +6.7] / +2.0 [-0.2, +4.9]  (log 18 "Coverage restricted", recommended - direct, 50 / 47 pairs)
x from -2.5 to +7.5, vertical line at 0.

## Panel (c) Dumbbell, characters per entry (thousands); hollow = baseline direct, filled = arm
- Checklist 10,802 -> 11,837  (log 15 "Size, variants, calls and price")
- Completeness 10,802 -> 14,412  (same)
- Merge 10,802 -> 14,245  (same)
- Combined 10,826 -> 14,963  (log 15 "D4: size, variants, calls and price")
- Fresh 8,732 -> 12,337  (log 18 "Draft length beside each comparison", H2)
x from 8 to 16 (thousand characters).

## Style (stylist)
- White background, no top/right spines, light vertical grid (#E6E6E6, 0.4 pt), no 3-D, no chart junk.
- DejaVu Sans; tick labels and row labels 7.5 pt, panel titles 8 pt, keys 7 pt (never below 7 pt at 7.0 in).
- Arm colours as in the rows table; same colours across all three panels.
- CIs: 95% thin line (0.9 pt), 90% thick segment (3 pt) on the fresh row of (a) only.
- Filled vs hollow meaning differs by panel, so a small key sits above each panel (dark grey neutral markers); panel (a)'s key also explains the thick 90% CI segment.
- Panel titles: '(a) All facts', '(b) Stated vs not stated', '(c) Draft length'; x labels 'Arm − direct reading (points)' for (a) and (b), 'Characters per entry (k)' for (c). Row labels in black.
- Panel (c) connector: light grey line between baseline (hollow, #0072B2 edge) and arm (filled, arm colour).
- No caption or figure number in the image. Outputs: PNG (PO_OUT, 300 dpi) and PDF beside it.
