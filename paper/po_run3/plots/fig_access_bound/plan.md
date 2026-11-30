# fig_access_bound: plan (planner + stylist)

Full ICLR text width, drawn at 5.5 in x 2.45 in (close to 21:9), three panels in one row; panel footprints
(axes plus their label columns) about 1.3 : 1 : 1.3 (gridspec axes ratios 1.62 : 1.0 : 1.1, because (b) and (c)
carry wide row-label columns), panel letters (a) (b) (c) only (no titles, no caption text, no statistics in the image).
Update of run 2's figure (/home/user/aiomim/paper/po_run2/plots/fig_access_bound/plot.py): panel (a) gains the
fresh-entry group (registered H1); (b) and (c) unchanged in content.

## (a) Grouped vertical bars: OMIM facts conveyed by direct reading, unrepaired, mean over entries
- x: condition within group; y: % of fixed facts conveyed, 0-100, ticks 0/25/50/75/100.
- Every bar is direct reading in #0072B2; fill encodes what was readable:
  white fill + blue edge = abstract only / full text hidden; white + blue hatch = abstract + second-hand;
  solid blue = full text.
- Group 1 "Main set, 46 entries" (log Sec. 6.2, sentence "OMIM facts conveyed on the fixed fact lists" and
  "Repair parity" paragraph; same 46 entries, 136 paragraphs, 2,120 facts):
  - Abstract only 36.1
  - Abstract + second-hand 40.9
  - Full text before repair 79.8 (labelled "Full text"; unrepaired, so like for like)
- Group 2 "Fresh entries, 43 (registered H1)" (log Sec. 18, Hypotheses table, row H1: Mean b = hidden 29.6,
  Mean a = direct 81.5; every draft unrepaired):
  - Full text hidden 29.6
  - Full text 81.5
- Value label above each bar (one decimal, no % sign: the axis carries the unit).
- x tick labels are the two group names only ("Main set,\n46 entries"; "Fresh entries, 43\n(registered H1)"),
  groups separated by a gap. Per-bar condition names do not fit at 7 pt under five bars in about 1.3 in, so the
  fill is explained by a three-entry key in the headroom above the 0-100 axis (y limit 127, left spine drawn
  0-100): "Abstract only (full text hidden)", "Abstract + second-hand", "Full text". The hidden arm of Sec. 18
  reads abstracts only (log Sec. 18 completion table: "Direct reading, full text hidden (abstract only)").
- Paired differences (+43.7, +38.3 to +49.1, 45/0/1; +4.9, +2.8 to +7.1, 33/9/4; H1 +51.9, 90% CI +47.3 to
  +56.4, 43/0/0) go in the caption only.

## (b) Horizontal 100%-stacked bars, pooled over facts (log Sec. 2.10a "The facts, by availability")
6,239 facts of the 93 compared main entries; unjudged 0 in every row.
- Full text 1,639 = stated 1,246 / partly 253 / not stated 140  -> 76.0 / 15.4 / 8.5%
- Abstract only 4,221 = 1,099 / 883 / 2,239                       -> 26.0 / 20.9 / 53.0%
- Title only 379 = 27 / 62 / 290                                  -> 7.1 / 16.4 / 76.5%
- Rows top to bottom full text, abstract only, title only; fact count in the tick label ("Full text\n1,639 facts").
- Greys (availability only, never a strategy colour): stated #3B3B3B (white text), partly #9E9E9E,
  not stated white with #8C8C8C hatch. Integer % inside a segment only if the segment is at least 12% wide (9 and 7 omitted; counts in the caption).
- Legend (Stated, Partly stated, Not stated) above the bars, two columns, no frame. x 0-100 "% of fixed facts".

## (c) Dumbbell, one row per strategy, mean over entries (log Sec. 2.10a "Summary: mean over entries")
Stated column (n = 89 entries, filled marker) / Not stated column (n = 90 entries, hollow marker):
- Direct reading 94.4 / 6.9            #0072B2
- Agentic curator 93.6 / 6.3           #56B4E9
- Evidence graph 94.2 / 5.5            #009E73
- Case table first 91.0 / 5.9          #D55E00
- Recall, then verify 28.8 / 2.1       #E69F00
- Memory only (control) 23.3 / 8.2     #000000
- Thin joining line in the strategy colour; x 0-100 "% of fixed facts conveyed"; two-entry marker legend
  (filled = Stated, hollow = Not stated) in dark grey, lower right in the empty area.

## Style
White background; Liberation Sans/Arial; all text 7 pt at print size (panel letters 8 pt bold); thin light
grid (#E6E6E6) on the value axis of (a) and (c), none in (b); top/right spines removed; no 3-D, no shadows.
PNG (300 dpi) and PDF beside it.
