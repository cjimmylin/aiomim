"""Study L (docs/experiments-round3.md, section L): rule R2, the 150,000-character variant, the pairwise
paper-level scoring rule, the ledger's cap and the analysis.

Offline: a fake model backend behind the real `llm.LLM` (its cache in a temporary folder), and stubbed
ontology and nomenclature services, as in tests/test_large.py.
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sys
import threading
import types
from dataclasses import dataclass
from pathlib import Path

import pytest

from aiomim import synthesize
from aiomim.cache import stable_hash
from aiomim.config import Settings
from aiomim.llm import LLM, LLMRefusal, cache_key
from aiomim.models import Paper, Seed
from aiomim.strategies import direct
from aiomim.synthesize import DIRECT_TOTAL_CHARS, DEntry, DParagraph, DSection

SEED = Seed(mim="500001", prefix="#", title="LEBER OPTIC ATROPHY AND DYSTONIA", symbol="LDYT")


# --------------------------------------------------------------------------- #
# Stubs (as tests/test_large.py)
# --------------------------------------------------------------------------- #


class FakeHPO:
    terms = {"HP:0001332": "Dystonia", "HP:0000648": "Optic atrophy"}

    def exact(self, text):
        return next((i for i, label in self.terms.items() if label.lower() == text.lower()), None)

    def search(self, text, k=10):
        return []

    def label(self, hpo_id):
        return self.terms.get(hpo_id, "")

    def is_phenotype(self, hpo_id):
        return hpo_id in self.terms

    def category(self, hpo_id):
        return "Neurologic"


@dataclass
class _Gene:
    symbol: str
    omim_id: str
    location: str


def _install_stubs(setitem) -> None:
    hpo_module = types.ModuleType("aiomim.sources.hpo")
    hpo_module.get_hpo = lambda: FakeHPO()
    hgnc_module = types.ModuleType("aiomim.sources.hgnc")
    hgnc_module.normalize_symbol = lambda s: s.upper()
    hgnc_module.gene_info = lambda s: _Gene("MT-ND6", "516006", "mitochondria") if s.upper() == "MT-ND6" else None
    setitem(sys.modules, "aiomim.sources.hpo", hpo_module)
    setitem(sys.modules, "aiomim.sources.hgnc", hgnc_module)


@pytest.fixture
def stub_services(monkeypatch):
    _install_stubs(monkeypatch.setitem)


# --------------------------------------------------------------------------- #
# Papers (deterministic)
# --------------------------------------------------------------------------- #

_WORDS = ("patients family mutation heteroplasmic dystonia striatal lesions optic atrophy sequencing "
          "segregated affected members childhood onset controls transition nucleotide").split()


def make_paper(pmid: str, year: int, chars: int, author: str = "Smith") -> Paper:
    rng = random.Random(pmid)
    body = " ".join(rng.choice(_WORDS) for _ in range(chars // 7 + 10))[:chars]
    return Paper(pmid=pmid, title=f"Report {pmid}", authors=[f"{author} AB", "Jones CD", "Lee EF"], year=year,
                 journal="J Test", abstract="An abstract long enough to count as an abstract. " * 4,
                 fulltext=body if chars > 2000 else None)


def small_set() -> list[Paper]:
    return [make_paper("111", 1994, 30_000, "Jun"), make_paper("222", 1990, 1500, "Novotny"),
            make_paper("333", 2001, 45_000, "Gropman")]


def large_set(n: int = 40, seed: int = 7) -> list[Paper]:
    rng = random.Random(seed)
    papers = [make_paper(str(10_000 + i), 1980 + rng.randint(0, 40), rng.choice([1500, 30_000, 60_000, 90_000]),
                         author=f"Author{i}") for i in range(n)]
    papers.append(make_paper("99999", 1999, DIRECT_TOTAL_CHARS + 50_000, author="Huge"))  # longer than a batch
    return papers


# --------------------------------------------------------------------------- #
# A fake backend behind the real LLM wrapper
# --------------------------------------------------------------------------- #

_PMID = re.compile(r'<paper pmid="(\d+)"')
_PARTIAL = re.compile(r"^\[(P\d+)\] \(cites .*?\) (.*)$", re.M)


def _partial_entry(prompt: str) -> dict:
    pmids = _PMID.findall(prompt)
    P = DParagraph
    return DEntry(
        intro=P(text=f"A number sign (#) is used with this entry because LDYT is caused by mutation in MT-ND6 "
                     f"(batch starting {pmids[0]}).", pmids=pmids[:1]),
        sections=[
            DSection(name="description", paragraphs=[P(text="LDYT combines optic atrophy and dystonia.",
                                                       pmids=pmids[:1])]),
            DSection(name="clinical_features", paragraphs=[
                P(text=f"Report {p} described affected members.", pmids=[p]) for p in pmids]),
        ],
        relationships=[synthesize.DRelationship(gene_symbol="MT-ND6", inheritance=["MT"], pmids=pmids[:1])],
        allelic_variants=[synthesize.DAllelicVariant(
            gene_symbol="MT-ND6", name="MTND6, ALA72VAL", hgvs=["m.14459G>A"], phenotype="LDYT",
            paragraphs=[P(text=f"Report {pmids[-1]} found the 14459G-A transition.", pmids=[pmids[-1]])])],
        clinical_synopsis=[synthesize.DSynopsisItem(feature="dystonia", hpo_label="Dystonia", pmids=pmids[:2])],
    ).model_dump()


def _merge_plan(prompt: str) -> dict:
    ids = _PARTIAL.findall(prompt)
    intros = [pid for pid, text in ids if text.startswith("A number sign")]
    descriptions = [pid for pid, text in ids if text.startswith("LDYT combines")]
    clinical = [pid for pid, text in ids if text.startswith("Report") and "described" in text]
    variant_paras = [pid for pid, text in ids if "14459G-A" in text]
    vids = re.findall(r"^\[(V\d+)\]", prompt, re.M)
    M = direct.MParagraph
    return direct.MEntry(
        intro=M(sources=intros, text="A number sign (#) is used with this entry because LDYT is caused by "
                                     "mutation in MT-ND6."),
        sections=[direct.MSection(name="description", paragraphs=[M(sources=descriptions,
                                                                     text="LDYT combines optic atrophy and dystonia.")]),
                  direct.MSection(name="clinical_features", paragraphs=[M(sources=[pid], text="") for pid in clinical])],
        allelic_variants=[direct.MVariant(sources=vids, name="MTND6, ALA72VAL",
                                          paragraphs=[M(sources=variant_paras, text="")])],
    ).model_dump()


def _judge_reply(system: str, prompt: str) -> dict | None:
    """The scorer's prompts: the split, the marks and the availability verdicts (None for any other)."""
    from aiomim.facts import MARK_SYSTEM, SPLIT_SYSTEM
    from aiomim.gaps import GAPS_SYSTEM

    if system == SPLIT_SYSTEM:
        return {"facts": ["the proband had dystonia", "the variant was heteroplasmic", "onset was in childhood"]}
    if system not in (MARK_SYSTEM, GAPS_SYSTEM):
        return None
    listed = prompt.split("<facts>")[1].split("</facts>")[0]
    n = len(re.findall(r"^\d+\. ", listed, re.M))
    if system == MARK_SYSTEM:
        # fact 2 partial; the others present where the draft has a per-paper paragraph, else absent
        status = "present" if "described affected members" in prompt.split("<draft>")[1] else "absent"
        return {"marks": [{"n": i, "status": "partial" if i == 2 else status, "note": ""} for i in range(1, n + 1)]}
    text = prompt.split("<paper", 1)[1].split("\n", 1)[1] if "<paper" in prompt else ""
    quote = " ".join(text.split()[:6])
    return {"verdicts": [{"n": i, "in_text": "yes" if i == 1 else "no", "quote": quote if i == 1 else ""}
                         for i in range(1, n + 1)]}


class FakeBackend:
    """Stands in for `llm.ClaudeCode`: records each request's cache key and answers from a script.

    `stop(system, prompt)` True makes the reply one the safety filter stopped (`safety_stops` 1),
    which `LLM.call` caches and turns into `LLMRefusal`.
    """

    def __init__(self, stop=None):
        self.requests: list[str] = []
        self.systems: list[str] = []
        self.stop = stop or (lambda system, prompt: False)
        self.lock = threading.Lock()

    def complete(self, *, system, prompt, schema, model, effort, tools=(), workdir=None, timeout_s=None):
        with self.lock:
            self.requests.append(cache_key(model, effort, system, prompt, schema, tuple(tools)))
            self.systems.append(system)
        meta = {"model": model, "effort": effort, "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.01,
                "seconds": 0.0, "turns": 1, "safety_stops": 0}
        if self.stop(system, prompt):
            return {}, {**meta, "safety_stops": 1}
        if system == direct.MERGE_SYSTEM:
            return _merge_plan(prompt), meta
        judged = _judge_reply(system, prompt)
        if judged is not None:
            return judged, meta
        return _partial_entry(prompt), meta


def fake_llm(tmp_path: Path, backend: FakeBackend) -> LLM:
    settings = Settings(home=tmp_path / "home", runs=tmp_path / "runs", claude_bin="false", llm_concurrency=4)
    llm = LLM(settings)
    llm.backend = backend
    return llm


def request_digest(requests: list[str]) -> str:
    """Order-free digest of a list of request keys (batches are sent concurrently)."""
    return hashlib.sha256("\n".join(sorted(requests)).encode()).hexdigest()


def direct_requests(tmp_path: Path, papers: list[Paper], strategy: str = "direct") -> tuple[int, str]:
    from aiomim.strategies import run_strategy
    backend = FakeBackend()
    run_strategy(strategy, SEED, papers, fake_llm(tmp_path, backend), tmp_path)
    return len(backend.requests), request_digest(backend.requests)


def batch_of(papers: list[Paper], pmid: str, budget: int = direct.BATCH_CHARS) -> list[str]:
    for b in direct.plan_batches(papers, budget):
        if any(p.pmid == pmid for p in b):
            return [p.pmid for p in direct._ordered(b)]
    raise KeyError(pmid)


def stop_batch_with(pmid: str):
    """A stop rule: the direct writer's prompt for the batch holding `pmid` is stopped."""
    return lambda system, prompt: system == synthesize.DIRECT_SYSTEM and f'<paper pmid="{pmid}"' in prompt


# --------------------------------------------------------------------------- #
# 1. Requests are unchanged when nothing is stopped (digests taken before the R2 edit)
# --------------------------------------------------------------------------- #

# Recorded with strategies/direct.py as it was before rule R2 (same fake backend, same papers).
DIGESTS_BEFORE_R2 = {
    ("direct", "single"): (1, "38cbdb77fddbc95f0bf098cc59d8cb0cfb3cd5663248bdc0d1786cfcb6d5b343"),
    ("direct", "batched"): (7, "2b523891712be46619ffb4ae1d630ba49922be4dc5d9998b0c84d707739d2747"),
    ("direct_checklist", "single"): (1, "f5cd33e1af20c8fa58c4900780c2addd8a6a3c2d698b5c8a061d59fe790153f7"),
    ("direct_checklist", "batched"): (7, "b5a9f2f091af93134855144c5dfbc4efc56769b2526c16be88a47fd07973e1ff"),
}


@pytest.mark.parametrize("strategy,kind", sorted(DIGESTS_BEFORE_R2))
def test_requests_are_byte_identical_to_before_r2(tmp_path, stub_services, strategy, kind):
    papers = small_set() if kind == "single" else large_set()
    assert direct.needs_batching(papers) == (kind == "batched")
    assert direct_requests(tmp_path, papers, strategy) == DIGESTS_BEFORE_R2[(strategy, kind)]


# --------------------------------------------------------------------------- #
# 2. Rule R2
# --------------------------------------------------------------------------- #


def test_r2_a_stopped_batch_drops_its_papers_and_the_rest_are_merged(tmp_path, stub_services):
    papers = large_set()
    n_batches = len(direct.plan_batches(papers))
    victim = batch_of(papers, "10003")
    backend = FakeBackend(stop=stop_batch_with("10003"))
    llm = fake_llm(tmp_path, backend)
    entry = direct.run(SEED, papers, llm, tmp_path)
    b = entry.meta["direct_batching"]
    assert [x["pmids"] for x in b["stopped_batches"]] == [victim]
    assert b["papers_failed"] == victim and b["failed_batches"] == []
    assert len(b["batches"]) == n_batches
    # one request per batch and one merge; the merge saw only the other batches' partial entries
    assert len(backend.requests) == n_batches + 1 and backend.systems.count(direct.MERGE_SYSTEM) == 1
    assert not set(entry.cited_pmids()) & set(victim)
    assert set(entry.cited_pmids()) == {p.pmid for p in papers} - set(victim)
    assert b["merge"]["pmids_lost_in_merge"] == []
    # A stopped reply is cached as a stop: running again sends nothing (never retried).
    again = direct.run(SEED, papers, llm, tmp_path)
    assert len(backend.requests) == n_batches + 1
    assert again.meta["direct_batching"]["papers_failed"] == victim


def test_r2_with_one_batch_left_there_is_no_merge(tmp_path, stub_services):
    papers = [make_paper(str(20_000 + i), 1990 + i, 25_000) for i in range(26)]    # two batches
    assert len(direct.plan_batches(papers)) == 2
    backend = FakeBackend(stop=stop_batch_with("20000"))
    entry = direct.run(SEED, papers, fake_llm(tmp_path, backend), tmp_path)
    assert direct.MERGE_SYSTEM not in backend.systems
    assert entry.meta["direct_batching"]["papers_failed"] == batch_of(papers, "20000")
    assert entry.meta["direct_batching"]["merge"] == {}


def test_r2_a_stopped_merge_leaves_no_draft(tmp_path, stub_services):
    backend = FakeBackend(stop=lambda system, prompt: system == direct.MERGE_SYSTEM)
    llm = fake_llm(tmp_path, backend)
    with pytest.raises(LLMRefusal, match="merge"):
        direct.run(SEED, large_set(), llm, tmp_path)
    assert backend.systems.count(direct.MERGE_SYSTEM) == 1          # not retried, not concatenated instead
    with pytest.raises(LLMRefusal):
        direct.run(SEED, large_set(), llm, tmp_path)
    assert backend.systems.count(direct.MERGE_SYSTEM) == 1


def test_r2_every_batch_stopped_or_a_stopped_single_prompt_leaves_no_draft(tmp_path, stub_services):
    every = FakeBackend(stop=lambda system, prompt: system == synthesize.DIRECT_SYSTEM)
    with pytest.raises(LLMRefusal, match="all .* batches stopped"):
        direct.run(SEED, large_set(), fake_llm(tmp_path / "a", every), tmp_path)
    single = FakeBackend(stop=lambda system, prompt: True)
    with pytest.raises(LLMRefusal):
        direct.run(SEED, small_set(), fake_llm(tmp_path / "b", single), tmp_path)
    assert len(single.requests) == 1


def test_r2_a_batch_that_failed_without_a_stop_still_leaves_no_draft(tmp_path, stub_services):
    class Broken(FakeBackend):
        def complete(self, **kw):
            if kw["system"] == synthesize.DIRECT_SYSTEM and '<paper pmid="10003"' in kw["prompt"]:
                raise ValueError("model replied without structured output")
            return super().complete(**kw)
    with pytest.raises(LLMRefusal, match="failed"):
        direct.run(SEED, large_set(), fake_llm(tmp_path, Broken()), tmp_path)


def test_the_usage_limit_in_the_merge_propagates(tmp_path, stub_services):
    from aiomim.llm import LLMLimitReached

    class Limit(FakeBackend):
        def complete(self, **kw):
            if kw["system"] == direct.MERGE_SYSTEM:
                raise LLMLimitReached("usage limit reached")
            return super().complete(**kw)
    with pytest.raises(LLMLimitReached):
        direct.run(SEED, large_set(), fake_llm(tmp_path, Limit()), tmp_path)


def test_completion_status_reads_an_r2_draft_as_incomplete(tmp_path, stub_services):
    from aiomim.compare import completion_status
    papers = large_set()
    entry = direct.run(SEED, papers, fake_llm(tmp_path, FakeBackend(stop=stop_batch_with("10003"))), tmp_path)
    d = tmp_path / "run" / "500001"
    d.mkdir(parents=True)
    (d / "entry.direct.json").write_text(entry.model_dump_json())
    (d / "eval.direct.json").write_text(json.dumps({"mim": "500001"}))
    row = completion_status(tmp_path / "run")["direct"]["500001"]
    assert row["status"] == "incomplete" and row["papers_failed"] == batch_of(papers, "10003")


# --------------------------------------------------------------------------- #
# 3. The 150,000-character variant
# --------------------------------------------------------------------------- #


def test_b150_reads_an_entry_that_fits_one_unit_exactly_as_direct_reading(tmp_path, stub_services):
    assert direct_requests(tmp_path / "a", small_set(), "direct_b150") == direct_requests(tmp_path / "b", small_set())


def test_b150_batches_above_150000_characters_with_the_same_prompts(tmp_path, stub_services):
    from aiomim.strategies import direct_b150, run_strategy
    papers = [make_paper(str(30_000 + i), 1990 + i, 40_000) for i in range(10)]   # about 400,000 characters
    assert not direct.needs_batching(papers)                                       # direct: one prompt
    backend = FakeBackend()
    entry = run_strategy("direct_b150", SEED, papers, fake_llm(tmp_path, backend), tmp_path)
    b = entry.meta["direct_batching"]
    assert b["used"] and b["batch_chars"] == 150_000 and b["threshold_chars"] == 150_000
    assert len(b["batches"]) == len(direct.plan_batches(papers, 150_000)) >= 3
    assert all(x["chars"] <= 150_000 for x in b["batches"])
    assert set(backend.systems) == {synthesize.DIRECT_SYSTEM, direct.MERGE_SYSTEM}
    assert entry.meta["strategy"] == "direct_b150"
    assert entry.meta["direct_variant"] == {"of": "direct", "batch_chars": 150_000, "threshold_chars": 150_000}
    assert direct_b150.BATCH_CHARS == 150_000
    # each batch request is direct reading's batch prompt for those papers, under direct reading's system prompt
    from aiomim.llm import schema_for
    settings = fake_llm(tmp_path / "k", FakeBackend()).settings
    for x in b["batches"]:
        batch = [p for p in papers if p.pmid in x["pmids"]]
        prompt = direct.batch_prompt(SEED, batch, "", 150_000)[0]
        key = cache_key(settings.model_for("synthesize"), settings.effort_for("synthesize"), synthesize.DIRECT_SYSTEM,
                        prompt, schema_for(DEntry))
        assert key in backend.requests
    # R2 applies to the variant too
    stopped = FakeBackend(stop=stop_batch_with("30000"))
    e2 = run_strategy("direct_b150", SEED, papers, fake_llm(tmp_path / "s", stopped), tmp_path)
    assert e2.meta["direct_batching"]["papers_failed"] == batch_of(papers, "30000", 150_000)


def test_b150_is_registered_and_not_in_all():
    from aiomim.strategies import CORE, STRATEGIES, parse_strategies
    assert "direct_b150" in STRATEGIES and "direct_b150" not in CORE
    assert "direct_b150" not in parse_strategies("all")


# --------------------------------------------------------------------------- #
# 4. The pairwise paper-level scoring rule
# --------------------------------------------------------------------------- #

from aiomim import pairwise  # noqa: E402


def rec(facts, dropped=(), status=None):
    return {"status": status or ("incomplete" if dropped else "complete"), "facts": [list(f) for f in facts],
            "dropped": list(dropped)}


FACTS_A = [("f1", "present", ["1"]), ("f2", "partial", ["1"]), ("f3", "absent", ["2"]), ("f4", "present", ["2", "3"])]
FACTS_B = [("f1", "present", ["1"]), ("f2", "present", ["1"]), ("f3", "present", ["2"]), ("f4", "absent", ["2", "3"])]


def test_pair_value_excludes_facts_about_papers_either_arm_dropped():
    v = pairwise.pair_value(rec(FACTS_A, dropped=["3"]), rec(FACTS_B))
    # f4's paragraph cites paper 3, dropped by arm a: out of both arms
    assert v["a"] == pytest.approx((1 + 0.5 + 0) / 3) and v["b"] == pytest.approx(1.0)
    assert (v["facts_total"], v["facts_excluded"], v["share_excluded"]) == (4, 1, 0.25)
    assert v["papers_excluded"] == ["3"] and v["n_facts_a"] == v["n_facts_b"] == 3
    # with nothing dropped, each arm's plain facts conveyed
    v0 = pairwise.pair_value(rec(FACTS_A), rec(FACTS_B))
    assert v0["a"] == pytest.approx(2.5 / 4) and v0["b"] == pytest.approx(3 / 4) and v0["facts_excluded"] == 0


def test_pair_value_needs_both_drafts_and_keep_restricts_facts():
    none = {"status": "no_draft", "facts": [], "dropped": []}
    assert pairwise.pair_value(rec(FACTS_A), none) is None
    assert pairwise.pair_value(None, rec(FACTS_B)) is None
    v = pairwise.pair_value(rec(FACTS_A), rec(FACTS_B), keep={"f1", "f3"})
    assert v["a"] == pytest.approx(0.5) and v["b"] == pytest.approx(1.0) and v["facts_total"] == 2


def test_missing_draft_as_zero():
    none = {"status": "no_draft", "facts": [], "dropped": []}
    v = pairwise.pair_value_as_zero(rec(FACTS_A, dropped=["3"]), none)
    assert v["b"] == 0.0 and v["zero"] == "b" and v["a"] == pytest.approx(1.5 / 3)
    assert pairwise.pair_value_as_zero(none, none) is None


def test_compare_pair_over_entries_and_the_pooled_share():
    a = {"1": rec(FACTS_A, dropped=["3"]), "2": rec(FACTS_A), "3": {"status": "no_draft", "facts": [], "dropped": []}}
    b = {"1": rec(FACTS_B), "2": rec(FACTS_B), "3": rec(FACTS_B)}
    res = pairwise.compare_pair(a, b)
    assert res["entries"] == ["1", "2"] and res["left_out"] == {"3": "no draft: a"}
    assert (res["facts_total"], res["facts_excluded"]) == (8, 1) and res["share_excluded"] == 0.125
    assert res["entries_with_exclusions"] == ["1"] and res["papers_excluded"] == 1
    z = pairwise.compare_pair(a, b, as_zero=True)
    assert z["entries"] == ["1", "2", "3"] and z["per_entry"]["3"]["a"] == 0.0


def test_all_complete_is_the_entry_level_rule():
    by_arm = {"x": {"1": rec(FACTS_A), "2": rec(FACTS_A, dropped=["1"])}, "y": {"1": rec(FACTS_B), "2": rec(FACTS_B)}}
    assert pairwise.all_complete(by_arm, ("x", "y"), ["1", "2"]) == ["1"]


def test_draft_record_from_stored_files():
    eval_ = {"gold_text_frozen": {"paragraphs": [
        {"pmids": ["1"], "facts": [{"id": "k.1", "status": "present"}, {"id": "k.2", "status": "unjudged"}]}]}}
    entry = {"meta": {"direct_batching": {"used": True, "papers_failed": ["9"]}}}
    r = pairwise.draft_record(eval_, entry)
    assert r["status"] == "incomplete" and r["dropped"] == ["9"] and r["facts"] == [["k.1", "present", ["1"]]]
    assert r["n_unjudged"] == 1
    assert pairwise.draft_record({"stopped": "x"}, {"meta": {}})["status"] == "no_draft"
    assert pairwise.draft_record(None, None)["status"] == "no_draft"
    gf = {"paragraphs": [{"availability": {"rows": [{"id": "k.1", "in_text": "yes"}, {"id": "k.2", "in_text": "no"}]}}]}
    assert pairwise.stated_ids(gf) == {"k.1"}


def test_paired_stats_and_difference_of_means_known_answers():
    st = pairwise.paired_stats([(0.6, 0.5)] * 6)
    assert st["difference"] == pytest.approx(0.1) and st["ci95"] == [pytest.approx(0.1), pytest.approx(0.1)]
    assert (st["better"], st["worse"], st["ties"]) == (6, 0, 0) and st["sign_test_p"] == pytest.approx(0.0312, abs=1e-4)
    assert pairwise.paired_stats([(0.5, 0.5)] * 3)["ci95"] is None        # below 5 entries: no interval
    d = pairwise.difference_of_means([1.0, 2, 3, 4, 5], [0.0, 1, 2, 3, 4])
    assert d["estimate"] == pytest.approx(1.0) and d["ci95"][0] < 1.0 < d["ci95"][1]
    shift = pairwise.difference_of_means([0.3] * 8, [0.1] * 9)
    assert shift["estimate"] == pytest.approx(0.2) and shift["ci95"] == [pytest.approx(0.2), pytest.approx(0.2)]
    assert pairwise.difference_of_means([1.0, 2.0], [0.0] * 10)["ci95"] is None


# --------------------------------------------------------------------------- #
# 5. The ledger and its cap; no retry after a stopped judge reply
# --------------------------------------------------------------------------- #

from aiomim import manyrefs  # noqa: E402


def test_the_cap_refuses_the_call_over_it(tmp_path):
    ledger = manyrefs.Ledger(tmp_path / "ledger.json", cap=2)
    backend = manyrefs.LedgerBackend(FakeBackend(), ledger, "A/direct", "generate")
    kw = dict(system="s", prompt='<paper pmid="1">', schema={}, model="m", effort="high")
    backend.complete(**kw)
    backend.complete(**kw)
    with pytest.raises(manyrefs.CapReached):
        backend.complete(**kw)
    data = ledger.read()
    assert data["calls"] == 2 and data["cap"] == 2 and data["by_cell"]["A/direct"]["by_step"]["generate"]["calls"] == 2
    with pytest.raises(manyrefs.CapReached):
        backend.check()
    assert issubclass(manyrefs.CapReached, __import__("aiomim.llm", fromlist=["LLMLimitReached"]).LLMLimitReached)


def test_a_reworded_retry_of_a_stopped_judge_reply_is_not_sent(tmp_path):
    from aiomim.facts import MARK_SYSTEM, RETRY_NOTE, XMarks
    backend = FakeBackend(stop=lambda system, prompt: "STOPME" in prompt)
    settings = Settings(home=tmp_path / "home", runs=tmp_path / "runs", claude_bin="false")
    llm = manyrefs.StudyLLM(settings)
    llm.backend = backend
    base = "<reference>\nSTOPME\n</reference>\n\n<facts>\n1. a\n</facts>\n\n<draft>\nx\n</draft>"
    with pytest.raises(LLMRefusal):
        llm.call("judge", MARK_SYSTEM, base, XMarks)
    with pytest.raises(LLMRefusal, match="not asked again"):
        llm.call("judge", MARK_SYSTEM, base + RETRY_NOTE.format(n=1), XMarks)
    assert len(backend.requests) == 1 and llm.blocked_retries == 1
    ok = base.replace("STOPME", "fine")
    llm.call("judge", MARK_SYSTEM, ok, XMarks)
    llm.call("judge", MARK_SYSTEM, ok + RETRY_NOTE.format(n=1), XMarks)    # an ordinary retry is sent
    assert len(backend.requests) == 3


# --------------------------------------------------------------------------- #
# 6. One entry end to end: freeze, generate (R2, cap), score, collect
# --------------------------------------------------------------------------- #


@pytest.fixture
def study(tmp_path, monkeypatch, stub_services):
    """A study folder under a temporary data home, with one synthetic entry whose papers need 4 batches."""
    from aiomim.config import get_settings
    from aiomim.models import GoldAllelicVariant, GoldEntry, GoldGene, GoldParagraph

    monkeypatch.setenv("AIOMIM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AIOMIM_RUNS", str(tmp_path / "runs"))
    get_settings.cache_clear()
    papers = [make_paper(str(40_000 + i), 1990 + i, 60_000) for i in range(36)]     # about 2.2M characters
    paragraphs = [GoldParagraph(text=f"Curators' summary of report {p.pmid} number {i}.", pmids=[p.pmid], mims=["500001"])
                  for i, p in enumerate(papers[::5])]
    gold = GoldEntry(mim="500001", prefix="#", title=SEED.title, cited_pmids=[p.pmid for p in papers],
                     genes=[GoldGene(symbol="MT-ND6")],
                     allelic_variants=[GoldAllelicVariant(omim_id="516006.0001", gene_symbol="MT-ND6",
                                                          paragraphs=paragraphs)])
    run_dir = tmp_path / "runs" / "manyrefs"
    d = run_dir / "500001"
    d.mkdir(parents=True)
    (d / "seed.json").write_text(SEED.model_dump_json())
    (d / "gold.json").write_text(gold.model_dump_json())
    (d / "papers.json").write_text(json.dumps([{"pmid": p.pmid, "content_level": p.content_level,
                                                "n_chars": len(p.source_text())} for p in papers]))
    monkeypatch.setattr(manyrefs.Entry, "papers", property(lambda self: papers))
    for name in ("eval_genes", "eval_inheritance", "eval_references"):
        monkeypatch.setattr(f"aiomim.evaluate.{name}", lambda *a, **k: {})
    monkeypatch.setattr("aiomim.evaluate.eval_synopsis", lambda entry, gold: {"exact": {"f1": 0.5}})
    monkeypatch.setattr("aiomim.evaluate.eval_variants", lambda entry, gold, llm=None: {"recall": 0.0})
    yield run_dir, papers, paragraphs
    get_settings.cache_clear()


def test_freeze_comes_first_and_is_final(study):
    run_dir, papers, paragraphs = study
    e = manyrefs.Entry(run_dir, "500001")
    with pytest.raises(RuntimeError, match="not frozen"):
        manyrefs.generate(e, "direct", "B", inner=FakeBackend())
    backend = FakeBackend()
    rec = manyrefs.freeze(run_dir, "500001", "B", inner=backend)
    assert rec["n_facts"] == 3 * len(paragraphs) and rec["split_stopped"] == 0
    assert len(backend.requests) == 2 * len(paragraphs)              # one split and one availability call each
    gf = json.loads((run_dir / "500001" / "gold_facts.json").read_text())
    assert all(p["availability"]["rows"] for p in gf["paragraphs"])
    assert pairwise.stated_ids(gf)                                   # fact 1 of each list, its quote verified
    assert manyrefs.freeze(run_dir, "500001", "B", inner=backend) == rec and len(backend.requests) == 2 * len(paragraphs)
    ledger = manyrefs.Ledger(run_dir / manyrefs.LEDGER).read()
    assert ledger["calls"] == 2 * len(paragraphs) and ledger["by_cell"]["B/setup"]["calls"] == ledger["calls"]


def test_generate_and_score_an_r2_draft_then_collect(study):
    run_dir, papers, paragraphs = study
    manyrefs.freeze(run_dir, "500001", "B", inner=FakeBackend())
    e = manyrefs.Entry(run_dir, "500001")
    victim = batch_of(papers, "40000")
    gen = FakeBackend(stop=stop_batch_with("40000"))
    manyrefs.generate(e, "direct", "B", inner=gen)
    manyrefs.score(e, "direct", "B", inner=gen)
    manyrefs.generate(e, "direct_b150", "B", inner=FakeBackend())
    manyrefs.score(e, "direct_b150", "B", inner=FakeBackend())
    r = manyrefs.arm_record(run_dir / "500001", "direct")
    assert r["status"] == "incomplete" and r["dropped"] == victim and r["stopped_batches"] == [1]
    assert r["facts"] and all(len(f) == 3 for f in r["facts"])
    usage = json.loads((run_dir / "500001" / "usage.json").read_text())["arms"]
    assert usage["direct"]["generate"]["new_calls"] == len(direct.plan_batches(papers)) + 1
    # pairwise against the variant: the facts about the dropped batch's papers are out of both
    b150 = manyrefs.arm_record(run_dir / "500001", "direct_b150")
    v = pairwise.pair_value(r, b150)
    dropped_paras = [p for p in paragraphs if set(p.pmids) & set(victim)]
    assert v["facts_excluded"] == 3 * len(dropped_paras) and v["papers_excluded"] == sorted(victim)
    # the run's files read back for the analysis, with no fact wording
    (run_dir / "entries.json").write_text(json.dumps({"tiers": {"B": ["500001"]}}))
    data = manyrefs.collect(run_dir)
    assert "fact" not in json.dumps(data["records"]).replace('"facts"', "")
    assert data["info"]["500001"]["supplied_chars"] == sum(len(p.source_text()) for p in papers)


def test_the_cap_stops_a_step_and_nothing_is_saved(study, monkeypatch):
    run_dir, papers, _ = study
    manyrefs.freeze(run_dir, "500001", "B", inner=FakeBackend())
    used = manyrefs.Ledger(run_dir / manyrefs.LEDGER).used()
    monkeypatch.setattr(manyrefs, "CALL_CAP", used + 2)
    e = manyrefs.Entry(run_dir, "500001")
    with pytest.raises(manyrefs.CapReached):
        manyrefs.generate(e, "direct", "B", inner=FakeBackend())
    assert not (run_dir / "500001" / "entry.direct.json").exists()
    assert manyrefs.Ledger(run_dir / manyrefs.LEDGER).used() == used + 2
    with pytest.raises(manyrefs.CapReached):
        manyrefs.run_entry(run_dir, "500001", "B", arms=["direct"], inner=FakeBackend())


def test_the_a1_rerun_may_call_only_for_the_merge(study):
    run_dir, papers, _ = study
    manyrefs.freeze(run_dir, "500001", "A1", inner=FakeBackend())
    e = manyrefs.Entry(run_dir, "500001")
    with pytest.raises(RuntimeError, match="missed the cache"):
        manyrefs.generate(e, "direct", "A1", inner=FakeBackend())      # batch replies not cached: refused
    assert not (run_dir / "500001" / "entry.direct.json").exists()
    # with the batches in the cache (one of them a cached stop), only the merge is new
    from aiomim.config import get_settings
    warm = LLM(get_settings())
    warm.backend = FakeBackend(stop=stop_batch_with("40000"))
    batches = direct.plan_batches(papers)
    warm.map("synthesize", synthesize.DIRECT_SYSTEM, [direct.batch_prompt(SEED, b, "")[0] for b in batches], DEntry)
    backend = FakeBackend()
    manyrefs.generate(e, "direct", "A1", inner=backend)
    assert backend.systems == [direct.MERGE_SYSTEM]
    entry = json.loads((run_dir / "500001" / "entry.direct.json").read_text())
    assert entry["meta"]["direct_batching"]["papers_failed"] == batch_of(papers, "40000")


# --------------------------------------------------------------------------- #
# 7. The analysis on synthetic data with known answers
# --------------------------------------------------------------------------- #


def _facts(n_present: int, n: int, pmid_of=lambda i: str(i % 4)) -> list[list]:
    return [[f"x.{i}", "present" if i < n_present else "absent", [pmid_of(i)]] for i in range(n)]


def synthetic(n_a: int = 12, shift: dict | None = None) -> dict:
    """Tier A entries where design d conveys `shift[d]` facts more than direct reading (of 20), except where noted."""
    shift = shift or {"agent": 0, "kg": 2, "cohort": -2}
    tiers = {"A": [str(100000 + i) for i in range(n_a)], "B": ["200001", "200002"], "A1": ["300001"]}
    records = {a: {} for a in manyrefs.ARMS}
    info, stated = {}, {}
    for i, m in enumerate(tiers["A"]):
        base = 8 + (i % 3)
        records["direct"][m] = rec(_facts(base, 20))
        for d, s in shift.items():
            records[d][m] = rec(_facts(base + s, 20))
        info[m] = {"tier": "A", "built": True, "supplied_chars": 100_000 + 1000 * i}
        stated[m] = [f"x.{j}" for j in range(10)]
    # entry 0: kg dropped paper "1" (facts 1, 5, 9, 13, 17 out of both arms); entry 1: cohort wrote no draft
    m0, m1 = tiers["A"][0], tiers["A"][1]
    records["kg"][m0] = rec(_facts(8 + 2, 20), dropped=["1"])
    records["cohort"][m1] = {"status": "no_draft", "facts": [], "dropped": []}
    for t in ("B", "A1"):
        for m in tiers[t]:
            info[m] = {"tier": t, "built": True, "supplied_chars": 500_000}
            for a in manyrefs.TIER_ARMS[t]:
                records[a][m] = rec(_facts(10, 20))
    records["direct_b150"]["200001"] = rec(_facts(12, 20), dropped=["2"])
    return {"tiers": tiers, "records": records, "info": info, "stated": stated, "usage": {}}


def test_analysis_known_answers():
    data = synthetic()
    an = manyrefs.analyse(data)
    kg = an["primary"]["kg"]
    # 2 of 20 facts more on every entry; on entry 0 the facts about kg's dropped paper are out of both arms:
    # 7/15 against 6/15
    assert kg["n"] == 12 and kg["stats"]["difference"] == pytest.approx((11 * 0.1 + 1 / 15) / 12, abs=1e-4)
    m0 = data["tiers"]["A"][0]
    assert kg["per_entry"][m0]["a"] == pytest.approx(7 / 15, abs=1e-4) and kg["per_entry"][m0]["b"] == pytest.approx(0.4)
    assert kg["per_entry"][m0]["facts_excluded"] == 5 and kg["per_entry"][m0]["facts_total"] == 20
    assert kg["share_excluded"] == pytest.approx(5 / 240, abs=1e-4)
    co = an["primary"]["cohort"]
    assert co["n"] == 11 and co["stats"]["difference"] == pytest.approx(-0.1) and co["stats"]["worse"] == 11
    assert an["primary"]["agent"]["stats"]["ties"] == 12 and an["primary"]["agent"]["stats"]["sign_test_p"] is None
    assert an["completion"]["A"]["cohort"]["counts"]["no_draft"] == 1
    assert an["completion"]["A"]["kg"]["papers_dropped"] == {m0: 1}
    # sensitivity: the entry-level rule leaves out entries 0 and 1; a missing draft as zero brings entry 1 back
    assert an["sensitivity"]["all_arms_entries"] == data["tiers"]["A"][2:]
    z = an["sensitivity"]["as_zero"]["cohort"]
    assert z["n"] == 12 and z["per_entry"][data["tiers"]["A"][1]]["a"] == 0.0
    # secondary: stated facts are x.0-x.9; median split of supplied characters
    assert an["secondary"]["stated"]["kg"]["n"] == 12
    assert an["secondary"]["median_supplied_chars"] == pytest.approx(105_500)
    assert len(an["secondary"]["lower_half"]["kg"]["entries"]) == 6
    # tier B: descriptive, no sign test; the variant dropped paper "2" on one entry
    tb = an["tier_b"]["direct_b150-direct"]
    assert tb["n"] == 2 and "sign_test_p" not in tb["stats"] and tb["per_entry"]["200001"]["facts_excluded"] == 5
    assert an["a1"]["kg"]["n"] == 1
    assert an["interaction"]["kg"]["small"] is None


def test_interaction_resamples_both_sets(tmp_path):
    data = synthetic()
    small = {"entries": [str(500000 + i) for i in range(9)], "records": {c: {} for c in manyrefs.SMALL_CELLS},
             "source": "synthetic"}
    for i, m in enumerate(small["entries"]):
        small["records"]["direct"][m] = {"status": "complete", "dropped": [], "facts": None, "value": 0.40 + 0.01 * i}
        small["records"]["kg"][m] = {"status": "complete", "dropped": [], "facts": None, "value": 0.45 + 0.01 * i}
        small["records"]["agent"][m] = {"status": "complete", "dropped": [], "facts": None, "value": 0.40 + 0.01 * i}
        small["records"]["cohort"][m] = {"status": "no_draft", "dropped": [], "facts": None, "value": None}
    # one small entry where kg dropped a paper: the marks are needed and used
    m = small["entries"][0]
    small["records"]["kg"][m] = {"status": "incomplete", "dropped": ["1"], "facts": _facts(10, 20), "value": 0.5}
    small["records"]["direct"][m] = {"status": "complete", "dropped": [], "facts": _facts(8, 20), "value": 0.4}
    x = manyrefs.interaction(data, small, "kg")
    # tier A: +0.10 on every entry; small: +0.05 on 8 entries and, on the paper-level rule (facts 1, 5, 9, 13, 17
    # out of both), 7/15 - 6/15 on the other
    small_mean = (8 * 0.05 + (7 / 15 - 6 / 15)) / 9
    assert x["small_n"] == 9 and x["small_mean"] == pytest.approx(small_mean, abs=1e-4)
    tier_a_mean = (11 * 0.1 + 1 / 15) / 12          # as in test_analysis_known_answers
    assert x["tier_a_mean"] == pytest.approx(tier_a_mean, abs=1e-4)
    assert x["difference"]["estimate"] == pytest.approx(tier_a_mean - small_mean, abs=1e-4)
    lo, hi = x["difference"]["ci95"]
    assert lo <= x["difference"]["estimate"] <= hi
    assert manyrefs.interaction(data, small, "cohort")["small_n"] == 0


def test_small_entry_data_reads_study_m_files(tmp_path):
    from aiomim.pairwise import coverage
    # 1. Study M's result file
    res = {"entries": ["600001", "600002"], "incomplete_run": None, "per_entry": {
        c: {"600001": {"status": "complete", "measures": {"facts": 0.5}, "dropped": []},
            "600002": {"status": "no_draft", "measures": {}, "dropped": []}} for c in manyrefs.SMALL_CELLS}}
    (tmp_path / "results" / "matched93").mkdir(parents=True)
    (tmp_path / "results" / "matched93" / "matched93.json").write_text(json.dumps(res))
    small = manyrefs.small_entry_data(tmp_path)
    assert small["source"] == manyrefs.SMALL_RESULTS and small["records"]["kg"]["600001"]["value"] == 0.5
    assert manyrefs.small_diffs(small, "kg") == {"diffs": {"600001": 0.0}, "left_out": {"600002": "no draft"}}
    # 2. Before the result file exists: the run folder's per-entry files
    (tmp_path / "results" / "matched93" / "matched93.json").unlink()
    d = tmp_path / "runs" / "matched93"
    (d / "600001").mkdir(parents=True)
    (d / "entries.json").write_text(json.dumps({"entries": ["600001"]}))
    for cell, k in (("direct", 2), ("kg", 3)):
        ev = {"gold_text_frozen": {"paragraphs": [{"pmids": ["1"], "facts": [
            {"id": f"a.{i}", "status": "present" if i < k else "absent"} for i in range(4)]}]}}
        (d / "600001" / f"eval.{cell}.json").write_text(json.dumps(ev))
        (d / "600001" / f"entry.{cell}.json").write_text(json.dumps({"meta": {}}))
    small = manyrefs.small_entry_data(tmp_path)
    assert small["source"].startswith("runs/matched93")
    out = manyrefs.small_diffs(small, "kg")
    assert out["diffs"]["600001"] == pytest.approx(0.25)
    assert coverage(small["records"]["kg"]["600001"]["facts"])[0] == pytest.approx(0.75)
    assert manyrefs.small_entry_data(tmp_path / "nothing") is None


def test_report_renders_from_synthetic_data():
    data = synthetic()
    result = {"generated": "now", "tiers": data["tiers"], "analysis": manyrefs.analyse(data),
              "cost": manyrefs.cost(data, {"calls": 0, "cap": 13000}), "deviations": []}
    md = manyrefs.report_markdown(result)
    assert "Primary: tier A" in md and "Evidence graph − Direct reading" in md and "+10.0" in md


# --------------------------------------------------------------------------- #
# 8. The draws' helpers
# --------------------------------------------------------------------------- #

from aiomim import manyrefs_draw as draw  # noqa: E402


def test_ranked_accept_decides_in_rank_order_only_when_certain():
    truth = {"1": (9, 400_000), "2": (8, 100_000), "3": (7, 350_000), "4": (6, 500_000), "5": (4, 900_000)}
    bounds = {"1": 12, "2": 8, "3": 11, "4": 6, "5": 9}
    seen = []

    def resolve(m):
        seen.append(m)
        n, c = truth[m]
        return {"n_fulltext": n, "source_chars": c}

    accepted, decisions, resolved = draw.ranked_accept(bounds, resolve, 2, draw.b_accept)
    # rank order by resolved count: 1 (9), 2 (8), 3 (7), 4 (6), 5 (4); 2 fails on characters
    assert accepted == ["1", "3"]
    assert [d["mim"] for d in decisions] == ["1", "2", "3"] and decisions[1]["accepted"] is False
    # resolved in bound order (1, 3, 5, 2) until 3's place was certain: 4's bound (6) cannot pass 3's 7
    assert seen == ["1", "3", "5", "2"]
    acc_all, _, _ = draw.ranked_accept(bounds, resolve, 10, draw.b_accept)
    assert acc_all == ["1", "3", "4"]                 # 5 has only 4 readable in full


def test_shortlist_and_used_entries(tmp_path):
    lines = (Path(__file__).resolve().parents[1] / "evalsets" / "largeft8.tsv").read_text().splitlines()
    short = draw.shortlist(lines)
    assert [s["mim"] for s in short if s["selected"] and not s["run"]] == list(draw.B_FIRST)
    assert short[8]["source_chars"] is None and short[0]["source_chars"] == 998176
    (tmp_path / "evalsets").mkdir()
    (tmp_path / "evalsets" / "x.tsv").write_text("# head\n#   123456 40 3 2 - no no\nmim\tt\n111111\ta\n")
    (tmp_path / "evalsets" / "manyrefs_a40.tsv").write_text("mim\n222222\n")
    (tmp_path / "runs" / "r" / "333333").mkdir(parents=True)
    (tmp_path / "runs" / "manyrefs" / "444444").mkdir(parents=True)
    u = draw.used_mims(tmp_path)
    assert u["mims"] == ["111111", "123456", "333333"] and u["shortlist_only"] == 1 and u["run_folders_only"] == 1
    assert draw.b_accept({"n_fulltext": 5, "source_chars": 300_000}) == ""
    assert draw.b_accept({"n_fulltext": 4, "source_chars": 900_000}) and draw.b_accept({"n_fulltext": 9, "source_chars": 299_999})


def test_projection_counts_the_methods_calls():
    s = {"n_papers": 86, "chars": 427_455, "paragraphs": 3}
    assert manyrefs._method_calls("direct", s) == 1                      # one prompt up to 600,000 characters
    assert manyrefs._method_calls("direct_b150", s) == 3 + 1             # three batches and a merge
    assert manyrefs._method_calls("direct", {**s, "chars": 998_176}) == 2 + 1
    assert manyrefs._method_calls("kg", s) == 86 + 1 and manyrefs._method_calls("agent", s) == 1
    assert manyrefs._method_usd("direct_b150", s, manyrefs.ROUND2_RATES) > manyrefs._method_usd("direct", s, manyrefs.ROUND2_RATES)


def test_tier_b_is_provisional_until_its_file_exists(tmp_path):
    root, run_dir = tmp_path, tmp_path / "runs" / "manyrefs"
    (root / "evalsets").mkdir()
    (root / "evalsets" / "manyrefs_a40.tsv").write_text("# x\nmim\tstratum\n101200\tc\n")
    rec = manyrefs.write_entries(root, run_dir)
    assert rec["tiers"]["B"] == list(draw.B_FIRST) and rec["provisional"] == ["B"]
    (root / "evalsets" / "manyrefs_b12.tsv").write_text("mim\n" + "\n".join([*draw.B_FIRST, "607485"]) + "\n")
    rec = manyrefs.write_entries(root, run_dir)
    assert rec["tiers"]["B"][-1] == "607485" and rec["provisional"] == []
    (root / "evalsets" / "manyrefs_b12.tsv").write_text("mim\n607485\n" + "\n".join(draw.B_FIRST) + "\n")
    with pytest.raises(RuntimeError, match="does not begin"):
        manyrefs.write_entries(root, run_dir)


def test_a_stopped_availability_judgement_is_final_and_not_asked_again(study):
    from aiomim.gaps import GAPS_SYSTEM
    run_dir, papers, paragraphs = study
    target = paragraphs[0].text
    backend = FakeBackend(stop=lambda system, prompt: system == GAPS_SYSTEM and target in prompt)
    rec = manyrefs.freeze(run_dir, "500001", "B", inner=backend)
    assert rec["availability_stopped"] == 1
    # the split and the availability call of every paragraph, and no reworded retry of the stopped one
    assert len(backend.requests) == 2 * len(paragraphs)
    gf = json.loads((run_dir / "500001" / "gold_facts.json").read_text())
    first = next(p for p in gf["paragraphs"] if p["text"] == target)
    assert {r["in_text"] for r in first["availability"]["rows"]} == {"unjudged"}
    usage = json.loads((run_dir / "500001" / "usage.json").read_text())["arms"]["_setup"]["freeze"]
    # map_covering no longer attempts the reworded retry after a stop, so the runner's guard has nothing to block
    assert usage["blocked_retries"] == 0 and usage["safety_stops"] == 1
