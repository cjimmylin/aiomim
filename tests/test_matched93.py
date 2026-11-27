"""Study M (docs/experiments-round3.md): the separated settings, the runner and the analysis.

Offline throughout: the scripted model and stubbed ontology services of test_ablation.py,
driven either directly (to capture every request) or as the backend of the real `llm.LLM`
(so that the disk cache, the cache-only rebuild and the call cap are the real ones).

1. Request equality. `kg`, `kg_matched`, `cohort` and `cohort_matched` (and the hybrids)
   send exactly the requests they sent before extraction effort and synopsis source became
   two settings: every call's stage, system prompt, user prompt and schema is hashed and
   compared with the hash recorded on the code before the change (commit cececa3), and so
   is the entry each returns. The two new cells per strategy send the extraction requests
   of the cell with their effort and the writer requests of the cell with their synopsis
   source, byte for byte.
2. The runner: a cache-only rebuild that misses raises and saves nothing; one that hits
   reproduces the draft; the cap stops a run cleanly, nothing past it is called, and a
   rerun continues with the cached calls free.
3. The analysis on synthetic data with known answers.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from test_ablation import PAPERS, SEED, ScriptedLLM, _digest, stub_services  # noqa: F401 (autouse fixture)

from aiomim import extract, matched93, synthesize
from aiomim.config import Settings
from aiomim.llm import LLM, LLMLimitReached, schema_for
from aiomim.strategies import STRATEGIES, CORE, cohort, cohort_matched, kg_matched, parse_strategies, run_strategy

# --------------------------------------------------------------------------- #
# 1. Request equality
# --------------------------------------------------------------------------- #

# Recorded on commit cececa3, before the settings were separated (the same scripted model and
# inputs): sha256 over (stage, system, prompt, schema) of every call in order, with both papers
# answering and with PMID 222's extraction failing; and sha256 of the returned entry (sorted
# JSON, `meta.generated` left out).
BEFORE = {
    "kg": ("ccea6955649aed87f39458671f7d3806a44d3fc27ebb96b2cf03c55e6a0f7637",
           "4a9db7ce8830f29a8a39533f5c89700966900f6c454352d6b01a30fa6cfd2376",
           "bd796a6f4c96125947709e87a69a516e612c618ff0c6b200b097003811677fe4"),
    "kg_matched": ("fa3805d9fb5da7e69acb1370f5ccdf56375e9178fa2c86e637775536eb24c320",
                   "a1ec33d6caac547777fad7aa0dda762f32cfb3fdb18d00f55f60ed28688292c5",
                   "61a6e37224a0a233d09223b9201d5d85a537a9e8133779259f7d8ceea8bf5766"),
    "cohort": ("76aecdfa6c6b41065fcee391919125ac03fb678ce23b84a86f831cc6217c3f94",
               "1c396ae214ebfb5f4e40402866935bdcb4e90ccc7719268f4893aa562bdd712d",
               "57ce92d5cd4b0657347dea224412afae66f69d8290884fba06d10c8dfb635acb"),
    "cohort_matched": ("f60514858b68a2c159b4ec74682d598de77a09f277d476865f140071f65994b9",
                       "abcc0f9fe2b819437dc0f7d97a7b06cd5dd8a9aa43e892bad8aa22ee4a6a5055",
                       "c78e85ce6f8f4e7f09b14c8dc69b9a8c5c0235e10afef9e6824136018e81b0fd"),
    "kg_hybrid": ("12f79e9f22f292e49f7062f9c857077302bf089661b20c0a51446f29106677b9",
                  "0ba136c964ddd60ba6514f655f5feb51831151311ab51ea0756e32167210febd",
                  "2c26976ac1854eeb31d21e6fbac53923b1dc434c8b7d504ba322a9f596ab93a4"),
    "cohort_hybrid": ("2d3449a969fa9e74bd78b2ae2dc94f0ea7cd344e1c7a2ac97c548c63ba9f843f",
                      "ee85bc00c12d6602776e032cb162f7b5151ea3e45ebcb8eb03531e76fcb89511",
                      "4bac7e3e52103702cca1f1cf59289eb713a15c63038a65204635579edba66377"),
}
FILES_BEFORE = {"kg": ["extractions.json", "kg.json", "kg_triples.tsv"],
                "kg_matched": ["extractions.kg_matched.json", "kg.kg_matched.json"],
                "cohort": ["cohort.json"], "cohort_matched": ["cohort.cohort_matched.json"],
                "kg_hybrid": ["extractions.kg_hybrid.json", "kg.kg_hybrid.json"],
                "cohort_hybrid": ["cohort.cohort_hybrid.json"]}


def _entry_digest(entry) -> str:
    d = entry.model_dump()
    d["meta"].pop("generated", None)
    return hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode()).hexdigest()


@pytest.mark.parametrize("strategy", sorted(BEFORE))
def test_existing_cells_send_the_requests_they_sent_before(strategy, tmp_path):
    requests, failing, entry_hash = BEFORE[strategy]
    llm = ScriptedLLM()
    entry = run_strategy(strategy, SEED, PAPERS, llm, tmp_path / "a")
    assert _digest(llm.calls) == requests
    assert _entry_digest(entry) == entry_hash
    assert sorted(p.name for p in (tmp_path / "a").iterdir()) == FILES_BEFORE[strategy]
    llm = ScriptedLLM(fail_pmids=["222"])
    run_strategy(strategy, SEED, PAPERS, llm, tmp_path / "b")
    assert _digest(llm.calls) == failing


def _calls(strategy, tmp_path):
    llm = ScriptedLLM()
    entry = run_strategy(strategy, SEED, PAPERS, llm, tmp_path / strategy)
    per_paper = [c for c in llm.calls if c["stage"] in ("extract", "extract_matched", "cases", "cases_matched")]
    writer = [c for c in llm.calls if c["stage"] == "synthesize"]
    return entry, per_paper, writer, llm.calls


@pytest.mark.parametrize("family", ["kg", "cohort"])
def test_new_cells_combine_the_two_settings_byte_for_byte(family, tmp_path):
    cells = matched93.FACTORIAL[family]
    got = {key: _calls(cell, tmp_path) for key, cell in cells.items()}
    for effort in ("medium", "high"):
        # The per-paper requests depend on the effort only.
        assert got[(effort, "rule")][1] == got[(effort, "writer")][1]
    for synopsis in ("rule", "writer"):
        # The writer's request depends on the synopsis source only (the scripted extraction
        # replies do not depend on the effort, so the evidence the writer sees is the same).
        assert got[("medium", synopsis)][2] == got[("high", synopsis)][2]
    medium, high = got[("medium", "rule")][1], got[("high", "rule")][1]
    assert {c["stage"] for c in medium} == {"extract" if family == "kg" else "cases"}
    assert {c["stage"] for c in high} == {"extract_matched" if family == "kg" else "cases_matched"}
    assert [(c["system"], c["prompt"], c["schema"]) for c in medium] == \
        [(c["system"], c["prompt"], c["schema"]) for c in high]
    rule_system = synthesize.KG_SYSTEM if family == "kg" else cohort.COHORT_SYSTEM
    writer_system = kg_matched.KG_MATCHED_SYSTEM if family == "kg" else cohort_matched.COHORT_MATCHED_SYSTEM
    assert got[("medium", "rule")][2][0]["system"] == rule_system
    assert got[("medium", "writer")][2][0]["system"] == writer_system
    # Every request of each cell is one of the requests of the main or the matched cell.
    old = {json.dumps(c, sort_keys=True) for key in (("medium", "rule"), ("high", "writer")) for c in got[key][3]}
    for key in (("high", "rule"), ("medium", "writer")):
        assert all(json.dumps(c, sort_keys=True) in old for c in got[key][3]), key


def test_new_cells_record_their_settings_and_keep_their_own_files(tmp_path):
    for cell, (effort, synopsis) in {"kg_effort": ("high", "rule"), "kg_synopsis": ("medium", "writer"),
                                     "cohort_effort": ("high", "rule"),
                                     "cohort_synopsis": ("medium", "writer")}.items():
        entry, *_ = _calls(cell, tmp_path)
        assert entry.meta["settings"] == {"extraction_effort": effort, "synopsis": synopsis}
        assert entry.meta["strategy"] == cell
        record = entry.meta["extraction" if cell.startswith("kg") else "cohort"]
        assert record["stage"] == ("extract" if cell == "kg_synopsis" else "cases" if cell == "cohort_synopsis"
                                   else "extract_matched" if cell == "kg_effort" else "cases_matched")
        names = sorted(p.name for p in (tmp_path / cell).iterdir())
        assert names and all(f".{cell}." in n for n in names), names
        assert ("synopsis" in entry.meta) == (synopsis == "writer")


def test_new_cells_are_registered_but_not_in_all():
    for cell in ("kg_effort", "kg_synopsis", "cohort_effort", "cohort_synopsis"):
        assert cell in STRATEGIES and cell not in CORE
        assert parse_strategies(cell) == (cell,)
    assert set(parse_strategies("all")) == set(CORE)
    with pytest.raises(ValueError):
        cohort.build(SEED, PAPERS, ScriptedLLM(), Path("."), effort="low")


# --------------------------------------------------------------------------- #
# The real LLM wrapper over a scripted backend
# --------------------------------------------------------------------------- #


class ScriptedBackend:
    """A `ClaudeCode` stand-in: answers by reply schema with the scripted model's replies; counts calls."""

    def __init__(self):
        self.scripted = ScriptedLLM()
        self.calls: list[dict] = []
        models = [extract.XExtraction, extract.XChoices, synthesize.XEntry, kg_matched.KMEntry, cohort.XCases,
                  cohort.CEntry, cohort_matched.CMEntry]
        self.by_schema = {json.dumps(schema_for(m), sort_keys=True): m for m in models}

    def complete(self, *, system, prompt, schema, model, effort, tools=(), workdir=None, timeout_s=None):
        cls = self.by_schema[json.dumps(schema, sort_keys=True)]
        self.calls.append({"effort": effort, "schema": cls.__name__})
        data = getattr(self.scripted, f"_{cls.__name__}")(prompt).model_dump()
        return data, {"model": model, "effort": effort, "input_tokens": 100, "output_tokens": 10,
                      "cost_usd": 0.01, "seconds": 0.0, "turns": 1, "safety_stops": 0}


@pytest.fixture
def home(tmp_path, monkeypatch):
    settings = Settings(home=tmp_path / "data", runs=tmp_path / "runs", claude_bin="false")
    monkeypatch.setattr(matched93, "get_settings", lambda: settings)
    return settings


class FakeEntry:
    """What the runner reads of an entry, without the network: seed, papers, folders, usage."""

    def __init__(self, settings: Settings, mim: str = "600000"):
        self.mim = mim
        self.dir = settings.runs / matched93.RUN / mim
        self.dir.mkdir(parents=True, exist_ok=True)
        self.source_dir = settings.runs / "source" / mim
        self.source_dir.mkdir(parents=True, exist_ok=True)
        self.seed, self.papers = SEED, PAPERS

    def save_usage(self, cell, step, block):
        path = self.dir / "usage.json"
        data = json.loads(path.read_text()) if path.exists() else {"arms": {}}
        data["arms"].setdefault(cell, {})[step] = block
        path.write_text(json.dumps(data))


@pytest.fixture
def no_audit(monkeypatch):
    """The replayed audit and repair are not the subject here: they change nothing."""
    import aiomim.verify as verify
    monkeypatch.setattr(verify, "verify_entry", lambda entry, papers, llm, only=None: {})
    monkeypatch.setattr(verify, "repair_entry", lambda entry, papers, llm: {})


def _main_run(settings, e, cell):
    """The main run's draft of `cell`, made through the real cache, stored as the source run keeps it."""
    llm = LLM(settings)
    llm.backend = ScriptedBackend()
    entry = run_strategy(cell, e.seed, e.papers, llm, e.source_dir)
    (e.source_dir / f"entry.{cell}.json").write_text(json.dumps(entry.model_dump()))
    return llm.backend


# --------------------------------------------------------------------------- #
# 2. The runner
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("cell", ["kg", "cohort"])
def test_rebuild_from_the_cache_reproduces_the_draft(cell, home, no_audit):
    e = FakeEntry(home)
    made = _main_run(home, e, cell)
    assert made.calls
    matched93.rebuild(e, cell)
    saved = json.loads((e.dir / f"entry.{cell}.json").read_text())
    stored = json.loads((e.source_dir / f"entry.{cell}.json").read_text())
    assert saved["sections"] == stored["sections"] and saved["clinical_synopsis"] == stored["clinical_synopsis"]
    assert saved["meta"]["rebuild"]["cache_misses"] == 0
    assert saved["meta"]["rebuild"]["calls"] == saved["meta"]["rebuild"]["cached"] == len(made.calls)


def test_a_cache_miss_in_a_rebuild_raises_and_saves_nothing(home, no_audit):
    e = FakeEntry(home)
    _main_run(home, e, "kg")
    import shutil
    shutil.rmtree(home.llm_cache)          # nothing cached: every request misses
    with pytest.raises(matched93.RebuildError, match="miss"):
        matched93.rebuild(e, "kg")
    assert not (e.dir / "entry.kg.json").exists()


def test_a_miss_swallowed_by_the_strategy_still_raises(home, no_audit, monkeypatch):
    """A per-paper extraction miss is caught inside `LLM.map` (the paper is dropped), so the
    strategy could finish; the count of misses still stops the rebuild."""
    e = FakeEntry(home)
    _main_run(home, e, "kg")
    import aiomim.strategies.kg as kg_strategy
    real = kg_strategy.synthesize_from_graph
    monkeypatch.setattr(kg_strategy, "synthesize_from_graph",
                        lambda seed, kg, llm: real(seed, kg, _Hit(llm)))
    # PMID 111's extraction: without it the normalisation request is unchanged (its phrases all
    # match exactly), so the swallowed miss is the only one.
    hits = [p for p in home.llm_cache.rglob("*.json") if '"relevance_reason": "first"' in p.read_text()]
    assert len(hits) == 1
    hits[0].unlink()
    with pytest.raises(matched93.RebuildError, match="1 cache miss"):
        matched93.rebuild(e, "kg")
    assert not (e.dir / "entry.kg.json").exists()


class _Hit:
    """An LLM whose writer always answers (from the scripted model), so only the swallowed miss remains."""

    def __init__(self, llm):
        self.inner, self.settings = llm, llm.settings

    def call(self, stage, system, prompt, output, **kw):
        if stage == "synthesize":
            return getattr(ScriptedLLM(), f"_{output.__name__}")(prompt)
        return self.inner.call(stage, system, prompt, output, **kw)


def test_a_rebuild_that_is_not_the_stored_draft_raises(home, no_audit):
    e = FakeEntry(home)
    _main_run(home, e, "kg")
    stored = json.loads((e.source_dir / "entry.kg.json").read_text())
    stored["sections"][0]["paragraphs"][0]["text"] += " (changed)"
    (e.source_dir / "entry.kg.json").write_text(json.dumps(stored))
    with pytest.raises(matched93.RebuildError, match="not the main run's draft"):
        matched93.rebuild(e, "kg")


def test_cell_backend_remembers_a_refused_call_even_if_it_was_swallowed(tmp_path):
    ledger = matched93.Ledger(tmp_path / "ledger.json", cap=1)
    backend = matched93.CellBackend(ScriptedBackend(), ledger, "kg_effort", "score")
    kw = dict(system="s", prompt="PMID 111.", schema=schema_for(extract.XExtraction), model="m", effort="high")
    backend.complete(**kw)
    try:
        backend.complete(**kw)
    except LLMLimitReached:
        pass                                   # e.g. `evaluate.eval_variants` catches every exception
    with pytest.raises(matched93.CapReached):
        backend.check()
    data = ledger.read()
    assert data["calls"] == 1 and data["by_cell"]["kg_effort"]["by_step"]["score"]["calls"] == 1
    assert issubclass(matched93.CapReached, LLMLimitReached)


def _setup_run(settings, mims):
    run_dir = settings.runs / matched93.RUN
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "entries.json").write_text(json.dumps({"entries": mims}))
    return run_dir


def test_the_cap_stops_the_run_cleanly_and_a_rerun_continues(home, monkeypatch):
    backend = ScriptedBackend()
    entries = {}

    def fake_entry(run_dir, mim):
        return entries.setdefault(mim, FakeEntry(home, mim))

    def fake_score(e, cell, run_dir, inner=None):
        (e.dir / f"eval.{cell}.json").write_text(json.dumps({"stub": True}))

    monkeypatch.setattr(matched93, "_entry", fake_entry)
    monkeypatch.setattr(matched93, "score", fake_score)
    run_dir = _setup_run(home, ["600000"])
    # kg_matched needs 4 calls (2 extractions, 1 normalisation, 1 writer); kg_effort then only
    # its writer (its extraction and normalisation are kg_matched's, from the cache).
    monkeypatch.setattr(matched93, "CALL_CAP", 3)
    out = matched93.run(cells=("kg_matched", "kg_effort"), inner=backend)
    assert out["stopped"] and "cap of 3" in out["stopped"]
    assert len(backend.calls) == 3 and matched93.Ledger(run_dir / matched93.LEDGER).used() == 3
    e = entries["600000"]
    assert not (e.dir / "entry.kg_matched.json").exists()          # the cut cell is not saved
    assert not (e.dir / "entry.kg_effort.json").exists()
    # A rerun at the cap makes no call at all.
    out = matched93.run(cells=("kg_matched", "kg_effort"), inner=backend)
    assert out["stopped"] and len(backend.calls) == 3
    # With room, the run continues: the three calls made are read from the cache.
    monkeypatch.setattr(matched93, "CALL_CAP", 10)
    out = matched93.run(cells=("kg_matched", "kg_effort"), inner=backend)
    assert out["stopped"] is None
    assert [c["schema"] for c in backend.calls] == ["XExtraction", "XExtraction", "XChoices", "KMEntry", "XEntry"]
    ledger = matched93.Ledger(run_dir / matched93.LEDGER).read()
    assert ledger["calls"] == 5 and ledger["by_cell"]["kg_matched"]["calls"] == 4
    assert ledger["by_cell"]["kg_effort"]["calls"] == 1
    for cell in ("kg_matched", "kg_effort"):
        assert (e.dir / f"entry.{cell}.json").exists() and (e.dir / f"eval.{cell}.json").exists()
    usage = json.loads((e.dir / "usage.json").read_text())["arms"]["kg_effort"]["generate"]
    assert usage["calls"] - usage["cached"] == 1
    # Finished: a further rerun calls nothing.
    matched93.run(cells=("kg_matched", "kg_effort"), inner=backend)
    assert len(backend.calls) == 5


def test_a_stopped_writer_leaves_a_no_draft_record_and_is_not_asked_again(home, monkeypatch):
    from aiomim.llm import LLMRefusal

    class Stopping(ScriptedBackend):
        def complete(self, **kw):
            if json.dumps(kw["schema"], sort_keys=True) == json.dumps(schema_for(synthesize.XEntry), sort_keys=True):
                self.calls.append({"schema": "XEntry", "effort": kw["effort"]})
                raise LLMRefusal("the model's safety filter stopped this reply")
            return super().complete(**kw)

    backend = Stopping()
    e = FakeEntry(home)
    monkeypatch.setattr(matched93, "_entry", lambda run_dir, mim: e)
    monkeypatch.setattr(matched93, "score", lambda e, cell, run_dir, inner=None:
                        (e.dir / f"eval.{cell}.json").write_text("{}"))
    _setup_run(home, ["600000"])
    matched93.run(cells=("kg_effort",), inner=backend)
    saved = json.loads((e.dir / "entry.kg_effort.json").read_text())
    assert saved["meta"]["stopped"]
    n = len(backend.calls)
    matched93.run(cells=("kg_effort",), inner=backend)
    assert len(backend.calls) == n


# --------------------------------------------------------------------------- #
# 3. The analysis, on synthetic data
# --------------------------------------------------------------------------- #


def _draft(facts=None, status="complete", dropped=(), fact_rows=None, **measures):
    m = {"facts": facts, "stated": measures.pop("stated", facts), "hpo_exact_f1": measures.pop("exact", 0.4),
         "hpo_hierarchical_f1": measures.pop("hier", 0.6), "hpo_semantic_f1": 0.5, "variant_recall": 0.8,
         "variant_precision": 0.9}
    return {"status": status, "measures": m, "facts": fact_rows or [], "dropped": list(dropped)}


NO_DRAFT = {"status": "no_draft", "reason": "stopped", "measures": {}, "facts": [], "dropped": []}


def _data(n=30, values=None):
    """`values[cell](i)` -> facts conveyed of entry i; every other measure fixed."""
    mims = [str(600000 + i) for i in range(n)]
    data = {"entries": mims, "cells": {c: {} for c in matched93.CELLS},
            "access": {m: ("no full text (abstracts only)" if i % 2 else "half or more full text")
                       for i, m in enumerate(mims)}}
    for cell in matched93.CELLS:
        for i, m in enumerate(mims):
            data["cells"][cell][m] = _draft(values[cell](i) if values and cell in values else 0.5)
    return data


def test_factorial_effects_have_the_known_values():
    # medium/rule .50, high/rule .52, medium/writer .50, high/writer .56 (+ an entry offset):
    # effort ((.52+.56) - (.50+.50))/2 = .04; synopsis ((.50+.56) - (.50+.52))/2 = .02;
    # interaction (.56-.52) - (.50-.50) = .04.
    off = lambda i: 0.01 * (i % 5)  # noqa: E731
    data = _data(values={"kg": lambda i: 0.50 + off(i), "kg_effort": lambda i: 0.52 + off(i),
                         "kg_synopsis": lambda i: 0.50 + off(i), "kg_matched": lambda i: 0.56 + off(i)})
    f = matched93.factorial(data, "kg", "facts")
    assert f["n"] == 30
    assert f["effects"]["effort"]["difference"] == pytest.approx(0.04)
    assert f["effects"]["synopsis"]["difference"] == pytest.approx(0.02)
    assert f["effects"]["interaction"]["difference"] == pytest.approx(0.04)
    assert f["effects"]["effort"]["ci95"] == pytest.approx([0.04, 0.04])
    assert f["effects"]["effort"]["better"] == 30 and f["effects"]["effort"]["sign_test_p"] < 0.001
    assert f["means"]["high_writer"] == pytest.approx(0.58)
    # No interaction when the effort adds the same with either synopsis source.
    data = _data(values={"kg": lambda i: 0.50, "kg_effort": lambda i: 0.53,
                         "kg_synopsis": lambda i: 0.49, "kg_matched": lambda i: 0.52})
    f = matched93.factorial(data, "kg", "facts")
    assert f["effects"]["interaction"]["difference"] == pytest.approx(0.0)
    assert f["effects"]["interaction"]["ties"] == 30
    assert f["effects"]["synopsis"]["difference"] == pytest.approx(-0.01)


def test_primary_uses_pairwise_completion_and_holm():
    data = _data(values={"kg_matched": lambda i: 0.53 if i % 3 else 0.49, "cohort_matched": lambda i: 0.47,
                         "direct": lambda i: 0.50})
    data["cells"]["direct"]["600000"] = NO_DRAFT                       # direct lost one entry
    data["cells"]["kg_matched"]["600001"] = NO_DRAFT                   # the graph another
    data["cells"]["cohort_matched"]["600002"] = _draft(0.47, status="incomplete", dropped=["111"])
    p = matched93.primary(data)
    kg, co = p["kg_matched"], p["cohort_matched"]
    assert kg["n"] == 28 and co["n"] == 29                              # each loses only its own pair's entries
    assert "600002" in co["entries"] and co["incomplete_included"]["cohort_matched"] == ["600002"]
    # kg: entries 2..29 except the multiples of 3 get +3, the multiples of 3 get -1.
    lows = [i for i in range(2, 30) if i % 3 == 0]
    assert kg["stats"]["worse"] == len(lows) and kg["stats"]["better"] == 28 - len(lows)
    assert kg["stats"]["difference"] == pytest.approx((0.03 * (28 - len(lows)) - 0.01 * len(lows)) / 28, abs=1e-4)
    assert co["stats"]["difference"] == pytest.approx(-0.03)
    # Holm over the two sign tests: the smaller p doubled, the larger kept at least as large.
    ps = sorted([(kg["stats"]["sign_test_p"], "kg"), (co["stats"]["sign_test_p"], "co")])
    small, large = ps[0], ps[1]
    adj = {"kg": kg["stats"]["sign_test_p_holm"], "co": co["stats"]["sign_test_p_holm"]}
    assert adj[small[1]] == pytest.approx(min(1, 2 * small[0]), abs=1e-4)
    assert adj[large[1]] == pytest.approx(max(min(1, 2 * small[0]), large[0]), abs=1e-4)


def test_sensitivity_rules():
    data = _data(values={"kg_matched": lambda i: 0.60, "direct": lambda i: 0.50})
    data["cells"]["kg_matched"]["600000"] = NO_DRAFT
    data["cells"]["kg"]["600003"] = _draft(0.5, status="incomplete", dropped=["9"])
    z = matched93.compare_pair(data, "kg_matched", "direct", rule="as_zero")
    assert z["n"] == 30 and z["missing_counted_as_zero"] == {"kg_matched": 1, "direct": 0}
    assert z["stats"]["difference"] == pytest.approx((29 * 0.10 - 0.50) / 30, abs=1e-4)
    a = matched93.compare_pair(data, "kg_matched", "direct", rule="all_arms")
    assert a["n"] == 28 and "600003" not in a["entries"]               # an incomplete cell elsewhere removes it


def test_paper_level_rule_excludes_facts_about_dropped_papers_from_both_arms():
    # Entry 0: four facts; two about paper 111 (which the graph dropped), two about 222.
    graph_facts = [["f1", "absent", ["111"]], ["f2", "absent", ["111"]],
                   ["f3", "present", ["222"]], ["f4", "partial", ["222"]]]
    direct_facts = [["f1", "present", ["111"]], ["f2", "present", ["111"]],
                    ["f3", "present", ["222"]], ["f4", "absent", ["222"]]]
    data = _data(n=6)
    for i, m in enumerate(data["entries"]):
        data["cells"]["kg_matched"][m] = _draft(0.375, status="incomplete" if i == 0 else "complete",
                                                dropped=["111"] if i == 0 else [], fact_rows=graph_facts)
        for cell in ("direct", "kg", "kg_effort", "kg_synopsis"):
            data["cells"][cell][m] = _draft(0.75, fact_rows=direct_facts)
    r = matched93.compare_pair(data, "kg_matched", "direct", rule="paper_level")
    # Entry 0: graph (1 + .5)/2 = .75, direct 1/2 = .5 -> +.25; the others keep all four facts:
    # graph (1 + .5)/4 = .375, direct 3/4 = .75 -> -.375.
    assert r["n"] == 6
    assert r["stats"]["difference"] == pytest.approx((0.25 - 5 * 0.375) / 6, abs=1e-4)   # rounded to 4 places
    assert r["exclusions"]["facts_excluded"] == 2 and r["exclusions"]["facts_total"] == 24
    assert r["exclusions"]["entries_with_exclusions"] == [data["entries"][0]]
    f = matched93.factorial(data, "kg", "facts", rule="paper_level")
    # The paper the matched cell dropped is excluded from all four cells of the 2 x 2 on entry 0.
    assert f["n"] == 6 and f["exclusions"] == {"facts_excluded": 2, "facts_total": 24, "share_excluded": 0.0833}
    assert f["means"]["medium_rule"] == pytest.approx((0.5 + 5 * 0.75) / 6, abs=1e-4)
    with pytest.raises(ValueError):
        matched93.compare_pair(data, "kg_matched", "direct", "hpo_exact_f1", rule="paper_level")


def test_bridge_splits_the_ablation_entries_from_the_others():
    data = _data(n=10, values={"kg_matched": lambda i: 0.60 if i < 4 else 0.52, "kg": lambda i: 0.50,
                               "direct": lambda i: 0.50})
    abl = data["entries"][:4]
    post = {"kg_matched": {m: 0.58 for m in abl}, "kg": {m: 0.55 for m in abl},
            "direct": {m: 0.55 for m in abl}, "cohort": {}, "cohort_matched": {}}
    b = matched93.bridge(data, abl, post)
    row = b["rows"]["kg_matched"]
    assert row["ablation_unrepaired"]["n"] == 4 and row["other_unrepaired"]["n"] == 6
    assert row["ablation_unrepaired"]["stats"]["difference"] == pytest.approx(0.10)
    assert row["other_unrepaired"]["stats"]["difference"] == pytest.approx(0.02)
    assert row["ablation_post_repair"]["stats"]["difference"] == pytest.approx(0.03)
    assert b["rows"]["cohort_matched"]["ablation_post_repair"]["n"] == 0


def test_secondary_measures_and_access_groups():
    data = _data(values={"kg_matched": lambda i: 0.55, "direct": lambda i: 0.50})
    for m in data["entries"]:
        data["cells"]["kg_matched"][m]["measures"]["stated"] = 0.80
        data["cells"]["direct"][m]["measures"]["stated"] = 0.70
    s = matched93.compare_pair(data, "kg_matched", "direct", "stated")
    assert s["stats"]["difference"] == pytest.approx(0.10)
    groups = matched93.by_access(data, "kg_matched", "direct")
    assert list(groups) == ["no full text (abstracts only)", "half or more full text"]
    assert all(g["n"] == 15 and g["stats"]["difference"] == pytest.approx(0.05) for g in groups.values())


def test_analysis_runs_end_to_end_and_renders(tmp_path):
    data = _data(values={"kg_matched": lambda i: 0.55})
    data["cells"]["cohort_effort"]["600005"] = NO_DRAFT
    data["cells"]["agent"]["600006"] = {"status": "not_run"}
    result = matched93.analyse(data, data["entries"][:10], None)
    assert result["completion"]["cohort_effort"]["counts"]["no_draft"] == 1
    assert result["completion"]["agent"]["counts"]["not_run"] == 1
    assert result["factorial"]["cohort"]["facts"]["n"] == 29
    md = matched93.report_markdown({"run": "t", "analysis": result, "incomplete_run": None,
                                    "cost": {"ledger": {"calls": 0, "cap": 6000},
                                             "cells": {c: {"entries": 0, "new_calls_generate": 0, "new_calls_score": 0,
                                                           "usd_new": 0.0, "usd_method_per_entry": None,
                                                           "wall_seconds": 0.0, "safety_stops": 0}
                                                       for c in matched93.CELLS}}})
    assert "## Primary: matched minus direct reading" in md and "## Bridge to the paper" in md
    assert md.count("| Effort |") == 6


def test_draft_record_reads_scores_as_the_main_comparison_does():
    ev = {"gold_text_frozen": {"n_judged": 3, "coverage": 0.5, "paragraphs": [
              {"pmids": ["111"], "content_level": "abstract", "facts": [
                  {"id": "a.1", "status": "present"}, {"id": "a.2", "status": "absent"},
                  {"id": "a.3", "status": "unjudged"}]},
              {"pmids": ["222"], "content_level": "fulltext", "facts": [{"id": "b.1", "status": "partial"}]}]},
          "synopsis": {"exact": {"f1": None, "recall": None, "n_predicted": 0, "n_gold": 5},
                       "hierarchical": {"f1": None, "recall": None}, "semantic": {"f1": None, "recall": None}},
          "variants": {"recall": 0.5, "n_generated": 4, "n_gold": 2, "n_matched": 1}}
    gold_facts = {"paragraphs": [{"availability": {"rows": [{"id": "a.1", "in_text": "yes"},
                                                            {"id": "a.2", "in_text": "no"},
                                                            {"id": "b.1", "in_text": "yes"}]}}]}
    entry = {"meta": {"extraction": {"papers_failed": ["222"]}}}
    rec = matched93.draft_record(ev, entry, gold_facts)
    assert rec["status"] == "incomplete" and rec["dropped"] == ["222"]
    assert rec["measures"]["facts"] == 0.5
    assert rec["measures"]["stated"] == pytest.approx(0.75)           # a.1 present, b.1 partial
    assert rec["measures"]["hpo_exact_f1"] == 0.0                     # nothing predicted, gold not empty
    assert rec["measures"]["variant_precision"] == 0.25
    assert [f[0] for f in rec["facts"]] == ["a.1", "a.2", "b.1"]
    stopped = matched93.draft_record({"stopped": "x"}, {"meta": {"stopped": "x"}}, gold_facts)
    assert stopped["status"] == "no_draft"
