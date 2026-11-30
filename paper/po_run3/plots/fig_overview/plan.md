# fig_overview: plan (planner + stylist)

Type: diagram, drawn in matplotlib (patches, lines, text). Full text width 5.5 in; height set by the content
(about 5.5 x 3.9 in; the outline's 21:9 would be 2.36 in tall and cannot hold the required elements at 7 pt).
Starts from run 2's plot.py (/home/user/aiomim/paper/po_run2/plots/fig_overview/plot.py) and keeps its layout.

Sources: idea.md "Core idea" and "Formal setup"; experimental_log.md Sec. 1.1 (task and data), 1.3 (strategies,
guards), 1.4 (audit and scoring), 5 and 16 (matched settings), 15 (reading-better arms, no repair),
17 (Study L), 18 and the "Third round" preface (Study C; all round-3 drafts unrepaired).

## Column A: "Input (same for all)"
- Box "Entry e = (h, R)".
- Sub-box "Header h": number, title, alternative titles (log 1.1 "Input to every strategy").
- Sub-box "Cited papers R": three page icons labelled "d1 full text", "d2 abstract", vertical ellipsis,
  "dn title" (icon body lines show how much is readable); below: "access level a(d), set by open access".
- Grey padlock with grey label "causal gene withheld" (log 1.1).

## Column B: "Strategy (the only variable)" (no strategy count anywhere)
- Group "Read and write":
  - pill "Direct reading (baseline)" #0072B2
    - dashed add-ons: "+ Second-hand evidence", "+ Learned curation guide" (log 1.3)
    - solid sub-box "reading better": checklist #8C8C8C, completeness pass #3D6F98, three-draft merge #555555,
      checklist + completeness pass #003A5E (log 15, arms D1-D4)
  - pill "Agentic curator" #56B4E9
- Group "Extract, then write":
  - pill "Evidence graph" #009E73
  - pill "Case table first" #D55E00, dashed add-on "+ Reconciled case database"
  - a thin bracket on the right of the two pills leading to a small tag "main settings / matched settings"
    (matched = high-effort extraction, writer chooses synopsis terms; log 5, 16; the definition goes in the caption)
- Group "Memory first": pill "Recall, then verify" #E69F00
- Group "Control": pill "Memory only (no papers)" #000000
- Bracket fan-out from the input; bracket fan-in to the audit, labelled "D" (the draft).

## Column C, top: "One audit"
1. paragraph -> atomic claims c, cited papers R(c)
2. -> verdict per cited paper, with a supporting quote that must occur in the paper (idea.md "One audit")
   supported / partly / unsupported / contradicted (log 1.4)
3. -> best verdict over R(c)
4. -> one repair round for flagged claims
   (none in Studies M, L, C, the reading-better arms or memory only) (log 1.3 "Audited, not repaired";
   log 15 "No repair round for any arm"; log "Third round" preface "All drafts are unrepaired")

## Column C, bottom: "One scoring" (arrow down from the audit)
- Grey box "Curator paragraph g": "curator-written per-paper text: OMIM allelic-variant descriptions in ClinVar".
- Arrow "split once, without sight of any draft" -> box "fixed fact list Phi(g)" with tag
  "stated / partly / not stated in the supplied text" (kept from run 2).
- -> each fact in the draft text citing the paper: present / partly / absent / contradicted
- -> OMIM facts conveyed (primary) = (present + 0.5 x partly) / facts judged (log 1.4)
- rule; "secondary: HPO disease annotations, allelic variants, causal gene, inheritance".

## Bottom band (new left part, guards on the right)
- Left box "Entry sets", aligned under columns A-B, four chips (counts only) in a 2 x 2 grid:
  - "Main: 100 entries" / "2–12 refs" (log 1.1)
  - "Study M: same 93 entries" / "matched settings, 2 × 2" (log 16)
  - "Study L: 40 entries, 30–75 refs" / "+ 11 descriptive entries" (log 17, tier A 40, tier B 11 descriptive)
  - "Study C: 100 fresh entries" / "registered H1–H5" (log 18)
- Right box "Guards for every strategy", aligned under column C (log 1.3):
  ontology IDs only from ontology-search candidates; gene symbols normalised (HGNC); recalled cross-reference
  numbers removed; every paragraph cites a supplied paper.

## Style (stylist)
- White background, Liberation Sans; body 7 pt, headers 7.5 pt bold; nothing below 7 pt at 5.5 in
  (no subscripts: "d1", "dn" are written at full size; no fraction glyphs).
- Strategy colours exactly as the orchestrator's palette (pill edge + dot); reading-better arms as in run 2.
- Greys only for structure, access levels, the withheld gene, add-ons, tags and chips.
- Arrows drawn as patches; arrow glyph in text set in DejaVu Sans (Liberation's is tiny).
- No results, statistics, n-lists beyond the chip counts, or caption text inside the image.
- Saved at exactly 5.5 in wide (pad 0), PNG at 300 dpi and a PDF beside it.
