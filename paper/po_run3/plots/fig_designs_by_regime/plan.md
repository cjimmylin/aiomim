# fig_designs_by_regime: plan

Type: plot (forest plot, four panels side by side, shared row labels drawn once at left).
Placement: main text, Sections 4.3-4.4, full text width. ICLR text width is 5.5 in
(latex/iclr2025_conference.sty line 49), so the figure is drawn at 5.5 in wide, 1:1; every font
size below is final. Target aspect 4:1 (height about 1.4-1.7 in incl. key).

## Channels

- y: strategy row (top to bottom): Agentic curator, Evidence graph, Case table first.
- x: difference from direct reading in OMIM facts conveyed, percentage points, mean over entries.
- hue: strategy (agent #56B4E9, graph #009E73, case table #D55E00), same in every panel.
- facet: panel (a)-(d), one column each.
- marker fill: filled circle = primary estimate; hollow circle (white face) = sensitivity
  "entries complete for every arm" (panel c only), offset slightly downward within its row.
- line weight: thin whisker = 95% CI (all panels); thick segment = 90% CI (panel c only,
  the registered decision interval; drawn for the primary and the sensitivity estimates).
- grey band: -2 to +2 in panel (c) only (the registered decision rule "90% interval inside (-2, +2)").
- vertical line at 0 in every panel.

## Data points (copied exactly from raw_materials/experimental_log.md)

(a) "2-12 refs, main" - log Sec. 2.3 table, row "OMIM per-paper facts conveyed (primary)",
93 compared entries (Sec. 2.3a), repaired drafts, bootstrap 95% CI:
| Row | Est. | 95% CI |
|---|---|---|
| Agentic curator | -0.6 | -1.3 to +0.0 |
| Evidence graph | -0.5 | -1.5 to +0.5 |
| Case table first | -1.9 | -3.1 to -0.8 |

(b) "2-12 refs, matched" - log Sec. 16 "Primary: matched minus direct reading", 93 entries,
unrepaired, 95% CI:
| Row | Est. | 95% CI |
|---|---|---|
| Agentic curator | (none: not in the matched comparison; the log gives no estimate or interval) | - |
| Evidence graph, matched | -0.1 | -1.1 to +0.8 |
| Case table, matched | -0.9 | -2.2 to +0.3 |
The agent row is left empty except for a grey italic note "not compared", centred at -2 on a
white box that interrupts the zero line.

(c) "Fresh, registered" - log Sec. 18 "Hypotheses" table, unrepaired:
| Row | Tag | Est. | 90% CI | 95% CI | Pairs |
|---|---|---|---|---|---|
| Agentic curator | H3 | -0.6 | -1.5 to +0.3 | -1.6 to +0.4 | 98 |
| Evidence graph, matched | H4 | -2.7 | -5.1 to -0.6 | -5.6 to -0.3 | 100 |
| Case table first, matched | H5 | -4.5 | -7.0 to -2.4 | -7.5 to -2.0 | 100 |
Sensitivity, log Sec. 18 "Robustness and sensitivity", rule "entries complete for every arm", 94 pairs:
| Row | Est. | 90% CI | 95% CI |
|---|---|---|---|
| H3 agent | -0.5 | -1.3 to +0.4 | -1.5 to +0.6 |
| H4 graph | -0.0 | -0.9 to +0.8 | -1.2 to +1.0 |
| H5 table | -2.0 | -3.3 to -0.8 | -3.6 to -0.6 |
(The 95% CI of the sensitivity rows is in the same log table; drawn as a thin whisker so the
line-weight encoding is the same for every point.)
Tags "H3", "H4", "H5" at the right end of each row of panel (c). No outcome words in the image.

(d) "30-75 refs" - log Sec. 17 "Primary: tier A, each design minus direct reading (pairwise,
paper-level)", 39 entries, unrepaired, 95% CI:
| Row | Est. | 95% CI |
|---|---|---|
| Agentic curator | -0.7 | -1.8 to +0.2 |
| Evidence graph | +1.9 | +1.1 to +2.8 |
| Case table first | +1.9 | +0.9 to +2.9 |

Not drawn: no replicate-noise band; interaction estimates (Sec. 17) go in the caption only.

## Style (stylist)

- White background, no grid, top/right/left spines off; bottom spine only, thin (0.6 pt).
- Sans-serif (Liberation Sans / Arial / DejaVu Sans); headers 7.5 pt, row labels, ticks, axis
  label and key 7 pt; nothing below 7 pt.
- Common scale: every panel spans -8 to +4 points with equal widths, so inches per point are
  identical across panels and the zero lines align. (Spanning only each panel's own data range
  would make panels (a), (b), (d) about 0.5 in wide, too narrow for a one-line 7.5 pt header;
  the shared -8 to +4 span is the range the data need overall.) Labelled ticks at -6, -3, 0,
  +3 (edge labels -8/+4 collided between neighbouring panels), minor ticks every point.
- One-line panel headers, left aligned: "(a) 2-12 refs, main", "(b) 2-12 refs, matched",
  "(c) Fresh, registered", "(d) 30-75 refs" (en dashes in the ranges).
- Zero line: 0.6 pt, #444444. Margin band in (c): #E6E6E6, behind everything.
- Whiskers: 95% CI 0.9 pt line, no caps; 90% CI 3.2 pt line (primary), 2.4 pt (sensitivity).
- Markers: primary filled circle 4 pt, white edge 0.5; sensitivity hollow circle 3.6 pt, white
  face, coloured edge 1.0. Sensitivity offset +0.30 row units downward.
- Shared x label below panels: "Difference from direct reading (points)".
- Compact one-row key below the axis label: filled circle "primary estimate", hollow circle
  "entries complete for every arm (c)", thin line "95% CI", thick line "90% CI (c)", grey patch
  "margin -2 to +2 (c)". Key handles in neutral grey so they do not suggest a strategy.
- No caption or figure number in the image. Saved PNG at 300 dpi and PDF beside it.
