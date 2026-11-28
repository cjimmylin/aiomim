"""Study C, the confirmatory rerun (`studies/confirmatory/PROTOCOL.md`; design in docs/experiments-round3.md, C).

    python -m aiomim.confirm exclusions   studies/confirmatory/excluded_mims.txt, and its SHA-256
    python -m aiomim.confirm hashes       studies/confirmatory/prompt_hashes.tsv: every system prompt and schema
    python -m aiomim.confirm draw         evalsets/confirmatory100.tsv (refused unless the registered tag matches)
    python -m aiomim.confirm freeze       references, frozen fact lists, "stated" judgements, subsets;
                                          studies/confirmatory/frozen_hashes.tsv (refused unless the tag matches;
                                          only until the first run)
    python -m aiomim.confirm run          the seven arms of PROTOCOL section 4, audited without repair, scored
                                          (refused if src/aiomim/ or studies/confirmatory/ differs from the tag,
                                          unless started with --deviation "<reason>", which is logged; refused
                                          unless frozen_hashes.tsv is committed and matches the frozen records)
    python -m aiomim.confirm status       completion counts and the ledger (all that is read during the run)
    python -m aiomim.confirm analyse      PROTOCOL sections 6-8: results/confirmatory/confirmatory.{md,json}
    python -m aiomim.confirm fill-protocol  before the tag only: regenerate the exclusion list and the prompt hashes
                                          and write their values into PROTOCOL.md section 11

Modules: `exclusions`, `hashes`, `guard` (the working tree against the tag; the deviations log), `register`
(fill-protocol), `draw`, `runner` (freeze, run, status, collect) and `analysis` (the registered analysis: pure
functions of the collected data, and the report).

Layout (runs/ is not tracked; OMIM-derived files stay there; results/ holds numbers only):

    runs/confirmatory/draw.json                      the draw: rule, exclusion list hash, walk, every decision
    runs/confirmatory/entries.json                   the drawn entries (from evalsets/confirmatory100.tsv)
    runs/confirmatory/settings.json                  model, efforts, CLI versions seen, the cap
    runs/confirmatory/ledger.json                    every new model call, by arm and step, against the cap
    runs/confirmatory/progress.log                   one line per finished or failed step
    runs/confirmatory/<mim>/{seed,gold,papers,retrieval,source}.json   the reference
    runs/confirmatory/<mim>/gold_facts.json          the frozen fact lists and "stated" judgements (OMIM-derived)
    runs/confirmatory/<mim>/frozen.json              their keys and hashes, and the entry's subsets
    runs/confirmatory/<mim>/entry.<arm>.json|.md     the audited draft (no repair), or the record of a stop
    runs/confirmatory/<mim>/eval.<arm>.json          its scores (fact ids and statuses, no wording)
    runs/confirmatory/<mim>/failed.<arm>.json        why a step could not run (an error, not a stop), and in how
                                                     many run invocations; final ("not run") after 2
    runs/confirmatory/<mim>/failed.freeze.json       why the entry's reference or fact lists could not be built
    results/confirmatory/deviations.md               every deviation, one "## Deviation n" section each
    runs/confirmatory/<mim>/usage.json               calls, cache hits, price and time per arm and step
"""

from __future__ import annotations

# --------------------------------------------------------------------------- #
# Fixed by the protocol
# --------------------------------------------------------------------------- #

TAG = "confirmatory-protocol-v1"
STUDY_DIR = "studies/confirmatory"
PACKAGE_DIR = "src/aiomim/confirm"
CODE_DIR = "src/aiomim"
PROTOCOL_FILE = f"{STUDY_DIR}/PROTOCOL.md"
EXCLUDED_FILE = f"{STUDY_DIR}/excluded_mims.txt"
PROMPT_HASHES_FILE = f"{STUDY_DIR}/prompt_hashes.tsv"
FROZEN_HASHES_FILE = f"{STUDY_DIR}/frozen_hashes.tsv"
EVALSET_FILE = "evalsets/confirmatory100.tsv"
ROUND2_FILE = "evalsets/largeft8.tsv"       # its header holds the round-2 shortlist
RESULTS_DIR = "results/confirmatory"
DEVIATIONS_FILE = f"{RESULTS_DIR}/deviations.md"
# The draw, the freeze and the run refuse to start unless every file under these equals the tag (section 10) ...
GUARDED = (CODE_DIR, STUDY_DIR)
# ... except the one file under them that freeze writes after the tag. (The entry list the draw writes,
# evalsets/confirmatory100.tsv, lies outside the guarded paths.)
WRITTEN_AFTER_TAG = (FROZEN_HASHES_FILE,)
RUN = "confirmatory"
OWN_PREFIX = "confirmatory"                  # this study's own files are not scanned for exclusions

# The draw (section 2).
DRAW_SEED = 20261127
DRAW_N = 100
MIN_REFS, MAX_REFS, MIN_HPO, MIN_PARAGRAPHS = 2, 12, 5, 1

# The run (sections 4 and 9).
ORDER_SEED = 20261127                        # entries run in random.Random(ORDER_SEED).shuffle(sorted by number)
CALL_CAP = 12_000
BASELINE = "direct"
# Arm order within an entry (section 4).
ARMS = ("direct", "hidden", "recommended", "agent", "kg_matched", "cohort_matched", "closedbook")
RUN_ON = {"direct": "all", "hidden": "hidden_text", "recommended": "full_text", "agent": "all",
          "kg_matched": "all", "cohort_matched": "all", "closedbook": "all"}
LABELS = {
    "direct": "Direct reading", "hidden": "Direct reading, full text hidden (abstract only)",
    "recommended": "Checklist draft with completeness pass (recommended)", "agent": "Agentic curator",
    "kg_matched": "Evidence graph, matched", "cohort_matched": "Case table first, matched",
    "closedbook": "Memory only (control)",
}


def arms_for(info: dict) -> tuple[str, ...]:
    """The arms of section 4 that run on an entry, in run order, from its subsets."""
    return tuple(a for a in ARMS if RUN_ON[a] == "all" or bool(info.get(RUN_ON[a])))
