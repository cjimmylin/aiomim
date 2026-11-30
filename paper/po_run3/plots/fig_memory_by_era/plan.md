# fig_memory_by_era: plan (planner + stylist)

Appendix D; printed at about 0.8 of text width (ICLR text width 5.5 in, so 4.4 x 3.3 in, 4:3).
Include with width=0.8\textwidth. Update of run 2's figure: adds the fresh entries of Study C.

## Channels
- Two vertically stacked panels, shared x axis.
- x: five creation-era bands (MIM-number range) at positions 0-4, then after a gap and a grey
  dotted vertical rule (dotted so it is not read as the fresh-entry dashes) a sixth position (5.7) "created 2026".
- y: percent, 0-100 (ylim 0-105 so 100.0 points are not clipped), ticks every 25.
- hue: strategy. Direct reading #0072B2, memory only #000000 (shared across all figures).
- line style / marker: main set = solid line, filled circles; fresh entries (Study C) = dashed
  line, filled squares; 2026 set = hollow diamonds, unconnected.
- Legend: line style only (main set / fresh entries), neutral grey handles, upper left of the
  top panel (clear of the separator rule); top-panel 'Direct reading' label above the lines at
  x = 2.6. Strategies are
  labelled directly in each panel. No error bars: Sec. 2.11, Sec. 10 headline table and the
  Sec. 18 band table give no per-arm interval (Sec. 18 gives CIs only for the difference).

## Data points (copied exactly)

Top panel, "OMIM facts conveyed (%), mean over entries"

Main set, log Sec. 2.11 table "Memory-only control and direct reading by creation era (entry
means)", column "Facts conveyed: memory / direct"; n per band from "Entries" = 18, 19, 20, 19, 17.
| band | memory only | direct reading |
|---|---|---|
| classic (1xxxxx-5xxxxx) | 14.5 | 34.9 |
| 600000-609999 | 24.1 | 53.9 |
| 610000-615999 | 17.5 | 51.2 |
| 616000-619999 | 12.6 | 51.4 |
| 620000 onward | 5.7 | 53.5 |

Fresh entries, log Sec. 18 "Memory-only control by creation-era band" (20 entries per band, 20 pairs).
| band | memory only | direct reading |
|---|---|---|
| classic (1xxxxx-5xxxxx) | 22.1 | 50.4 |
| 600000-609999 | 24.2 | 43.9 |
| 610000-615999 | 22.6 | 52.8 |
| 616000-619999 | 18.9 | 45.2 |
| 620000 onward | 2.4 | 58.0 |

2026 entries, log Sec. 10 headline table, row "OMIM per-paper facts conveyed (primary endpoint)",
20 of 30 entries compared: memory only 7.0, direct reading 52.2.

Bottom panel, "Causal gene F1 (%), main set and 2026 entries"
Main set, log Sec. 2.11 column "Gene F1: memory / direct":
memory only 88.9, 94.7, 100.0, 89.5, 41.2; direct reading 87.0, 100.0, 100.0, 100.0, 100.0.
2026 entries, log Sec. 10 row "Causal gene F1": memory only 30.0, direct reading 100.0.
(No fresh-entry gene F1 is drawn.)

Sec. 2.10 (pooled over facts, by access level) is context for the caption only; not drawn.

## Style
- White background; Liberation Sans / Arial / DejaVu Sans; body text 8 pt, tick labels and
  legend 7.5 pt (nothing below 7 pt at print size).
- Thin light-grey horizontal grid; top/right spines off; line width 1.1; marker ~4 pt.
- Horizontal dodge (not a data value): top panel main set -0.07, fresh +0.07 (memory 24.1 vs
  24.2 at 600000-609999 would coincide); bottom panel direct -0.07, memory +0.07 (both 100.0 at
  610000-615999).
- Tick labels: "classic\n1xxxxx–\n5xxxxx", "600000–\n609999", "610000–\n615999",
  "616000–\n619999", "620000\nonward", "created\n2026\nn = 20". n in the legend labels:
  "Main set (n = 17–20 per band)", "Fresh entries, Study C (n = 20 per band)".
- x label "Creation era of the entry (MIM-number range)". No caption text in the image.
- Output PNG (300 dpi) plus PDF alongside.
