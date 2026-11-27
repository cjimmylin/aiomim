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
