"""Study C (studies/confirmatory/PROTOCOL.md): the analysis on synthetic data with known answers, the draw guard, the
exclusion list, `evalset.sample` unchanged without `exclude`, the call cap, and one fake entry end to end
(freeze -> run -> analyse) through the real `llm.LLM` over a scripted backend.

Offline: no model call, no network (the ontology and nomenclature services are the stubs of test_ablation.py).
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import subprocess
import threading
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from test_ablation import A_TEXT, PAPERS, SEED, ScriptedLLM, stub_services  # noqa: F401 (autouse fixture)

from aiomim import confirm
from aiomim.confirm import analysis, draw, exclusions, hashes, runner
from aiomim.llm import schema_for


# --------------------------------------------------------------------------- #
# 1. Statistics
# --------------------------------------------------------------------------- #


def test_t_quantiles_have_the_tabulated_values():
    for p, df, want in ((0.95, 1, 6.313752), (0.975, 1, 12.706205), (0.95, 10, 1.812461), (0.975, 10, 2.228139),
                        (0.975, 30, 2.042272), (0.95, 99, 1.660391), (0.975, 1000, 1.962339)):
        assert analysis.t_quantile(p, df) == pytest.approx(want, abs=2e-6)


def test_bootstrap_matches_compare_and_reads_both_intervals_from_one_resample_set():
    from aiomim.compare import _bootstrap_ci

    rng = random.Random(3)
    diffs = [rng.gauss(0.01, 0.05) for _ in range(40)]
    b = analysis.bootstrap(diffs)
    assert tuple(b["ci95"]) == _bootstrap_ci(diffs, random.Random(7))
    assert b["ci95"][0] < b["ci90"][0] < b["ci90"][1] < b["ci95"][1]
    assert analysis.bootstrap(diffs[:4]) is None
    st = analysis.paired([(d + 0.5, 0.5) for d in diffs])
    m, s = sum(diffs) / 40, (sum((d - sum(diffs) / 40) ** 2 for d in diffs) / 39) ** 0.5
    h = analysis.t_quantile(0.95, 39) * s / 40 ** 0.5
    assert st["t_ci90"] == pytest.approx([m - h, m + h])
    assert st["better"] + st["worse"] + st["ties"] == 40 and st["sign_test_p"] is not None


# --------------------------------------------------------------------------- #
# 2. The analysis on synthetic data with known answers
# --------------------------------------------------------------------------- #

N_HALF = 50     # facts per paragraph group: 50 about paper "1" (readable in full), 50 about paper "2" (abstract)


def rec(h: int, o: int, status: str = "complete", dropped=(), chars: int = 1000, claims: int = 10,
        supported: int = 9) -> dict:
    """A draft record conveying `h` of the 50 facts about paper 1 and `o` of the 50 about paper 2."""
    facts = [[f"h.{i}", "present" if i < h else "absent", ["1"], "fulltext"] for i in range(N_HALF)]
    facts += [[f"o.{i}", "present" if i < o else "absent", ["2"], "abstract"] for i in range(N_HALF)]
    return {"status": status, "facts": facts, "dropped": list(dropped), "chars": chars, "claims": claims,
            "supported": supported, "stops": {}, "n_unjudged": 0}


NO_DRAFT = {"status": "no_draft", "facts": [], "dropped": [], "chars": 0, "claims": 0, "supported": 0, "stops": {}}


def synthetic(n: int = 40, n_text: int = 30, h1_gap=lambda i: 15 + i % 2, kg_shift: int = 5) -> dict:
    """n entries; the first n_text have paper 1 readable in full (full-text and hidden-text entries).

    direct: h = 40 + i%3, o = 20 + i%4. hidden: h lowered by h1_gap(i). recommended: o + 2 + i%3 (+2 to +4 points).
    agent: o ± 1 (alternating; equivalent). kg_matched: o + kg_shift (not equivalent at 5). cohort_matched: as direct.
    """
    mims = [str(600000 + i) for i in range(n)]
    data = {"entries": mims, "run_order": list(mims), "info": {}, "avail": {}, "records": {a: {} for a in confirm.ARMS}}
    for i, m in enumerate(mims):
        text = i < n_text
        data["info"][m] = {"stratum": ["classic (1xxxxx-5xxxxx)", "600000-609999"][i % 2], "frozen": True,
                           "full_text": text, "hidden_text": text, "hidden_pmids": ["1"] if text else []}
        data["avail"][m] = {"yes": [f"h.{j}" for j in range(25)], "no": [f"o.{j}" for j in range(25, 50)]}
        h, o = 40 + i % 3, 20 + i % 4
        R = data["records"]
        R["direct"][m] = rec(h, o)
        if text:
            R["hidden"][m] = rec(h - h1_gap(i), o)
            R["recommended"][m] = rec(h, o + 2 + i % 3)
        R["agent"][m] = rec(h, o + (1 if i % 2 else -1))
        R["kg_matched"][m] = rec(h, o + kg_shift)
        R["cohort_matched"][m] = rec(h, o)
        R["closedbook"][m] = rec(5, 5, claims=4, supported=1)
    data["ledger"] = {"calls": 100, "cap": 12000}
    return data


def hyp(result: dict, hid: str) -> dict:
    return next(h for h in result["hypotheses"] if h["id"] == hid)


def test_known_answers_equivalent_and_non_equivalent_arms_and_the_sequence_stop():
    r = analysis.analyse(synthetic())
    h1, h2, h3, h4, h5 = (hyp(r, f"H{k}") for k in range(1, 6))
    # H1: direct minus hidden on the facts about the hidden paper: (15 or 16)/50 per entry, 30 hidden-text entries
    assert h1["main"]["n"] == 30 and h1["n_entry_set"] == 30
    assert h1["main"]["stats"]["difference"] == pytest.approx(sum((15 + i % 2) / 50 for i in range(30)) / 30)
    assert h1["result"] == "rejected" and h1["robustness"]["label"] == "confirmed"
    # H2: recommended minus direct, +2 to +4 points over all facts, on the 30 full-text entries
    assert h2["main"]["n"] == 30 and h2["main"]["stats"]["difference"] == pytest.approx(
        sum((2 + i % 3) / 100 for i in range(30)) / 30)
    assert h2["result"] == "rejected"
    # H3: the agent within ±1 point: equivalent within (-2, +2), on all 40 entries
    assert h3["main"]["n"] == 40 and abs(h3["main"]["stats"]["difference"]) < 1e-12
    assert h3["result"] == "rejected" and h3["robustness"]["label"] == "confirmed"
    assert h3["margins_estimate"] == {"1.5": True, "3": True}
    # H4: the graph 5 points above: not equivalent; the sequence stops there
    assert h4["main"]["stats"]["difference"] == pytest.approx(0.05)
    assert h4["tested"] and h4["result"] == "not rejected" and "robustness" not in h4
    assert h4["margins_estimate"] == {"1.5": False, "3": False}
    # H5 would meet its rule (identical to direct reading) but is not tested: only an estimate
    assert not h5["tested"] and h5["result"] == "not tested" and h5["decision_rule_met"]
    assert "earlier hypothesis" in h5["why"]
    # reported beside every test
    for h in (h1, h2, h3, h4, h5):
        st = h["main"]["stats"]
        assert st["t_ci90"] and st["t_ci95"] and "sign_test_p" in st and st["ci95"] and st["ci90"]
        assert set(h["sensitivity"]) == {"as_zero", "all_arms", "paper_level"}
    assert h5["main"]["stats"]["ties"] == 40 and h5["main"]["stats"]["sign_test_p"] is None   # all tied: no test
    assert h2["main"]["stats"]["better"] == 30 and h4["main"]["stats"]["sign_test_p"] == pytest.approx(2 * 0.5 ** 40)


def test_a_failed_first_hypothesis_leaves_every_later_one_untested():
    r = analysis.analyse(synthetic(h1_gap=lambda i: 8))          # 16 points: below the threshold of 20
    assert hyp(r, "H1")["tested"] and hyp(r, "H1")["result"] == "not rejected"
    for k in range(2, 6):
        h = hyp(r, f"H{k}")
        assert not h["tested"] and h["result"] == "not tested" and h["main"]["stats"] is not None
    assert hyp(r, "H2")["decision_rule_met"]                     # an estimate that would have met its rule


def test_h1_is_decided_by_the_lower_bound_not_by_the_mean():
    # every entry 1 or 21 facts apart (2 or 42 points): the mean is 22 points, the 90% lower bound below 20
    r = analysis.analyse(synthetic(h1_gap=lambda i: 21 if i % 2 else 1))
    h1 = hyp(r, "H1")
    assert h1["main"]["stats"]["difference"] == pytest.approx(0.22)
    assert h1["main"]["stats"]["ci90"][0] < 0.20 < h1["main"]["stats"]["ci90"][1]
    assert h1["result"] == "not rejected" and not hyp(r, "H2")["tested"]
    # 11 facts apart everywhere (22 points, no spread): the lower bound clears 20
    assert hyp(analysis.analyse(synthetic(h1_gap=lambda i: 11)), "H1")["result"] == "rejected"
    # 9 apart (18 points): not rejected although the effect is far above zero
    assert hyp(analysis.analyse(synthetic(h1_gap=lambda i: 9)), "H1")["result"] == "not rejected"


def test_a_lost_entry_changes_the_robustness_label():
    data = synthetic()
    for m in ("600001", "600003"):                               # the agent's writer stopped on two entries
        data["records"]["agent"][m] = dict(NO_DRAFT)
    r = analysis.analyse(data)
    h3 = hyp(r, "H3")
    assert h3["main"]["n"] == 38 and h3["result"] == "rejected"   # pairwise completion: still equivalent
    rb = h3["robustness"]
    assert rb["n"] == 40 and rb["missing_scored_zero"] == {"agent": 2, "direct": 0}
    assert not rb["decision_holds"] and rb["label"] == "confirmed on completed entries only"
    assert h3["sensitivity"]["as_zero"]["n"] == 40 and not h3["sensitivity"]["as_zero"]["decision_rule_met"]
    # the two entries are not complete for every arm: the all-arms rule leaves them out
    assert h3["sensitivity"]["all_arms"]["n"] == 38
    assert hyp(analysis.analyse(synthetic()), "H3")["robustness"]["label"] == "confirmed"


def test_each_comparison_uses_the_entries_where_both_of_its_arms_are_final():
    data = synthetic()
    # 600005 (hidden-text): the agent was not reached (cap); 600035 (not full text): the graph failed in two runs
    data["records"]["agent"]["600005"] = {"status": "not_run", "facts": [], "dropped": []}
    data["records"]["kg_matched"]["600035"] = {"status": "not_run_final", "facts": [], "dropped": []}
    data["records"]["closedbook"]["600000"] = {"status": "failed", "facts": [], "dropped": []}   # failed once
    r = analysis.analyse(data)
    h1, h2, h3, h4, h5 = (hyp(r, f"H{k}") for k in range(1, 6))
    # the agent's and the graph's gaps leave only the comparisons that use those arms
    assert (h1["n_entry_set"], h1["n_drawn_in_set"], h1["main"]["n"]) == (30, 30, 30)
    assert h1["left_out"] == {"not_reached": [], "arm_not_run_after_two_failures": []}
    assert h2["main"]["n"] == 30 and h2["result"] == "rejected"
    assert h3["tested"] and (h3["n_entry_set"], h3["main"]["n"]) == (39, 39) and h3["result"] == "rejected"
    assert h3["left_out"] == {"not_reached": ["600005"], "arm_not_run_after_two_failures": []}
    assert h4["tested"] and h4["n_entry_set"] == 39 and h4["result"] == "not rejected"   # the sequence reaches H4
    assert h4["left_out"] == {"not_reached": [], "arm_not_run_after_two_failures": ["600035"]}
    assert h5["n_entry_set"] == 40
    # the secondary measures follow the same pairwise rule
    sec = r["secondary"]
    assert sec["fidelity"]["agent"]["n"] == 39 and sec["fidelity"]["recommended"]["n"] == 30
    assert sec["fidelity"]["closedbook"]["n"] == 39 and sec["fidelity"]["closedbook"]["left_out"]["not_reached"] == [
        "600000"]
    assert sec["restricted"]["kg_matched-direct"]["stated"]["n"] == 39
    assert sec["restricted"]["direct-hidden"]["fulltext"]["n"] == 30
    assert sec["memory_by_era"]["classic (1xxxxx-5xxxxx)"]["closedbook_minus_direct"]["n"] == 19
    assert r["every_arm_final"] == {"all": 37, "full_text": 28, "hidden_text": 28}
    assert r["completion"]["kg_matched"]["not_run_after_two_failures"] == ["600035"]
    md = analysis.markdown(analysis._rounded(r))
    assert "| H3 | 1 | 0 |" in md and "| H4 | 0 | 1 |" in md


def test_fewer_than_five_pairs_give_no_interval_and_no_rejection():
    r = analysis.analyse(synthetic(n=4, n_text=4))
    h1 = hyp(r, "H1")
    assert h1["main"]["n"] == 4 and h1["main"]["stats"]["ci90"] is None and h1["main"]["stats"]["difference"] > 0.2
    assert h1["result"] == "not rejected" and not hyp(r, "H2")["tested"]


def test_the_recommended_arms_stopped_check_drops_its_paper_under_the_paper_level_rule():
    data = synthetic()
    # as runner.arm_record reads a recommended draft whose check of paper 1 was stopped (meta.recommended.papers_failed)
    data["records"]["recommended"]["600000"] = rec(46, 25, status="incomplete", dropped=["1"])
    h2 = hyp(analysis.analyse(data), "H2")
    pl = h2["sensitivity"]["paper_level"]
    assert pl["exclusions"]["facts_excluded"] == 50 and pl["exclusions"]["entries_with_exclusions"] == ["600000"]
    assert pl["exclusions"]["papers_excluded"] == 1
    assert h2["main"]["incomplete_included"]["recommended"] == ["600000"]


def test_paper_level_and_secondary_measures():
    data = synthetic()
    data["records"]["kg_matched"]["600000"] = rec(40, 25, status="incomplete", dropped=["2"])
    r = analysis.analyse(data)
    pl = hyp(r, "H4")["sensitivity"]["paper_level"]
    assert pl["exclusions"]["facts_excluded"] == 50 and pl["exclusions"]["entries_with_exclusions"] == ["600000"]
    assert hyp(r, "H4")["main"]["incomplete_included"]["kg_matched"] == ["600000"]
    assert hyp(r, "H4")["sensitivity"]["all_arms"]["n"] == 39
    sec = r["secondary"]
    # restricted: the graph's shift is on paper 2 (abstract, 'not stated' facts 25-49 hold part of it)
    assert sec["restricted"]["kg_matched-direct"]["fulltext"]["stats"]["difference"] == pytest.approx(0)
    assert sec["restricted"]["recommended-direct"]["stated"]["stats"]["difference"] == pytest.approx(0)
    assert sec["restricted"]["direct-hidden"]["fulltext"]["n"] == 30
    # fidelity: the control's 1/4 against direct reading's 9/10
    fid = sec["fidelity"]["closedbook"]
    assert fid["n"] == 40 and fid["stats"]["difference"] == pytest.approx(0.25 - 0.9) and not fid["non_inferior_estimate"]
    assert sec["fidelity"]["agent"]["non_inferior_estimate"]
    era = sec["memory_by_era"]
    assert era["classic (1xxxxx-5xxxxx)"]["entries"] == 20 and era["classic (1xxxxx-5xxxxx)"]["closedbook_mean"] == 0.1
    comp = r["completion"]
    assert comp["hidden"]["entries"] == 30 and comp["kg_matched"]["counts"]["incomplete"] == 1
    assert comp["kg_matched"]["papers_dropped"] == 1
    md = analysis.markdown(analysis._rounded(r))
    assert "| H1 |" in md and "confirmed" in md


# --------------------------------------------------------------------------- #
# 3. The draw guard
# --------------------------------------------------------------------------- #


def _git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=root,
                          check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "studies" / "confirmatory").mkdir(parents=True)
    (root / "src" / "aiomim" / "confirm").mkdir(parents=True)
    (root / "evalsets").mkdir()
    (root / "src" / "aiomim" / "confirm" / "analysis.py").write_text("# analysis\n")
    (root / "src" / "aiomim" / "evalset.py").write_text("# the sampler\n")
    (root / ".gitignore").write_text("__pycache__/\n*.py[cod]\nscratch_*.py\n")
    (root / "studies" / "confirmatory" / "excluded_mims.txt").write_text("100100\n600001\n")
    sha = hashlib.sha256(b"100100\n600001\n").hexdigest()
    (root / "studies" / "confirmatory" / "PROTOCOL.md").write_text(
        f"# Protocol\n\n| Artefact | Value |\n|---|---|\n| SHA-256 of `excluded_mims.txt` | {sha} |\n")
    (root / "README.md").write_text("x\n")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "protocol")
    monkeypatch.setenv("AIOMIM_RUNS", str(tmp_path / "runs"))
    from aiomim.config import get_settings
    get_settings.cache_clear()
    yield root
    get_settings.cache_clear()


def fake_sampler(**kw):
    assert kw == {"n": 100, "seed": 20261127, "min_refs": 2, "max_refs": 12, "min_hpo": 5, "min_paragraphs": 1,
                  "exclude": frozenset({"100100", "600001"})}
    for mim in ("100200", "600300"):
        yield {"mim": mim, "stratum": "x", "n_refs": 3, "n_hpo": 6, "n_omim_paragraphs": 2, "genes": "G",
               "inheritance": "AR", "title": "T"}


def test_the_draw_is_refused_without_the_tag(repo):
    with pytest.raises(draw.DrawRefused, match="tag confirmatory-protocol-v1 is missing"):
        draw.draw(repo, sampler=fake_sampler)
    assert not (repo / confirm.EVALSET_FILE).exists()


def test_the_draw_is_refused_when_the_guarded_paths_differ_from_the_tag(repo):
    _git(repo, "tag", confirm.TAG)
    assert draw.check_registered(repo)["commit"] == _git(repo, "rev-parse", "HEAD").strip()
    (repo / "README.md").write_text("changed outside the guarded paths\n")       # not guarded: allowed
    draw.check_registered(repo)
    analysis_py = repo / "src" / "aiomim" / "confirm" / "analysis.py"
    analysis_py.write_text("# changed\n")
    with pytest.raises(draw.DrawRefused, match="analysis.py"):
        draw.draw(repo, sampler=fake_sampler)
    analysis_py.write_text("# analysis\n")
    (repo / "studies" / "confirmatory" / "notes.md").write_text("untracked\n")
    with pytest.raises(draw.DrawRefused, match="notes.md"):
        draw.check_registered(repo)
    (repo / "studies" / "confirmatory" / "notes.md").unlink()
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-q", "-m", "later commit outside the guarded paths")
    draw.check_registered(repo)                                    # the working tree still equals the tag there
    (repo / "studies" / "confirmatory" / "excluded_mims.txt").unlink()
    with pytest.raises(draw.DrawRefused, match="excluded_mims.txt"):
        draw.check_registered(repo)
    _git(repo, "checkout", "--", "studies/confirmatory/excluded_mims.txt")
    record = draw.draw(repo, sampler=fake_sampler)
    assert [r["mim"] for r in record["selected"]] == ["100200", "600300"]
    tsv = (repo / confirm.EVALSET_FILE).read_text()
    assert runner.tsv_mims(repo / confirm.EVALSET_FILE) == ["100200", "600300"]
    assert f"tag {confirm.TAG} at commit" in tsv and "Excluded: 2 MIM numbers" in tsv
    with pytest.raises(draw.DrawRefused, match="made once"):
        draw.draw(repo, sampler=fake_sampler)


def test_the_guard_covers_all_of_src_aiomim_and_allows_only_the_files_written_after_the_tag(repo):
    from aiomim.confirm import guard

    _git(repo, "tag", confirm.TAG)
    code = repo / "src" / "aiomim"
    (code / "evalset.py").write_text("# the sampler, changed\n")                     # outside confirm/: refused
    with pytest.raises(guard.Refused, match="evalset.py"):
        draw.check_registered(repo)
    _git(repo, "checkout", "--", "src/aiomim/evalset.py")
    (code / "new_module.py").write_text("x = 1\n")                                   # untracked .py: refused
    with pytest.raises(guard.Refused, match="new_module.py"):
        guard.check(repo)
    (code / "new_module.py").unlink()
    (code / "scratch_ignored.py").write_text("x = 1\n")                              # ignored, but a .py: refused
    with pytest.raises(guard.Refused, match="scratch_ignored.py"):
        guard.check(repo)
    (code / "scratch_ignored.py").unlink()
    (code / "__pycache__").mkdir()
    (code / "__pycache__" / "evalset.cpython-313.pyc").write_bytes(b"\0")             # bytecode: never counts
    (code / "confirm" / "__pycache__").mkdir()
    (code / "confirm" / "__pycache__" / "x.py").write_text("")                      # even a .py inside it
    # written after the tag: the entry list and frozen_hashes.tsv, untracked and then committed
    (repo / confirm.FROZEN_HASHES_FILE).write_text("# hashes\n")
    (repo / confirm.EVALSET_FILE).write_text("mim\n")
    d = guard.check(repo)
    assert d["differ"] == [] and d["allowed"] == [confirm.FROZEN_HASHES_FILE]
    _git(repo, "add", confirm.FROZEN_HASHES_FILE, confirm.EVALSET_FILE)
    _git(repo, "commit", "-q", "-m", "entry list and frozen hashes")
    assert guard.check(repo)["allowed"] == [confirm.FROZEN_HASHES_FILE]
    (repo / "studies" / "confirmatory" / "PROTOCOL.md").unlink()                     # a deletion: refused
    with pytest.raises(guard.Refused, match="PROTOCOL.md"):
        guard.check(repo)


def test_the_draw_needs_the_exclusion_hash_recorded_in_the_protocol(repo):
    protocol = repo / "studies" / "confirmatory" / "PROTOCOL.md"
    protocol.write_text("# Protocol\n\n| SHA-256 of `excluded_mims.txt` | (to fill) |\n")
    _git(repo, "commit", "-q", "-am", "no hash")
    _git(repo, "tag", confirm.TAG)
    with pytest.raises(draw.DrawRefused, match="records no SHA-256"):
        draw.draw(repo, sampler=fake_sampler)
    assert draw.registered_exclusion_hash("| SHA-256 of `excluded_mims.txt` | " + "a" * 64 + " |") == "a" * 64


# --------------------------------------------------------------------------- #
# 4. The exclusion list
# --------------------------------------------------------------------------- #


def test_the_exclusion_list_covers_rows_the_round2_shortlist_and_run_folders(tmp_path):
    root = tmp_path
    (root / "evalsets").mkdir()
    (root / "evalsets" / "a.tsv").write_text("# header mentions 999999 in a comment\nmim\tstratum\n612345\tx\n"
                                              "100001\ty\n")
    (root / "evalsets" / "largeft8.tsv").write_text("# Shortlist (resolved entries, rank order): ...\n"
                                                     "#   155600 119 54 33 998176 yes yes\n"
                                                     "#   607485 54 20 9 - no no\nmim\tstratum\n155600\tx\n")
    (root / "evalsets" / "confirmatory100.tsv").write_text("mim\n700001\n")                 # this study's own
    for p in ("runs/omim100/300148", "runs/external/paperqa/621068", "runs/confirmatory/700002", "runs/x/notamim"):
        (root / p).mkdir(parents=True)
    r = exclusions.write(root)
    text = (root / confirm.EXCLUDED_FILE).read_text()
    assert text.splitlines() == ["100001", "155600", "300148", "607485", "612345", "621068"]
    assert r["n"] == 6 and r["sha256"] == hashlib.sha256(text.encode()).hexdigest()
    assert (r["evalset_rows"], r["shortlist_only"], r["run_folders_only"]) == (3, 1, 2)
    assert exclusions.read(root) == text.splitlines()
    assert exclusions.write(root)["sha256"] == r["sha256"]                                  # rerun: same list
    (root / confirm.EXCLUDED_FILE).write_text("612345\n100001\n")
    with pytest.raises(ValueError, match="sorted"):
        exclusions.read(root)


# --------------------------------------------------------------------------- #
# 5. evalset.sample is unchanged without `exclude`
# --------------------------------------------------------------------------- #


def _sample_mims():
    out = []
    for base, n in ((100000, 80), (600000, 70), (610000, 60), (616000, 60), (620000, 50)):
        out += [str(base + 37 * i + 11) for i in range(n)]
    return sorted(out)


def _fake_gold(mim):
    h = int(hashlib.sha256(mim.encode()).hexdigest(), 16)
    if h % 17 == 0:
        raise RuntimeError("broken record")
    genes = [NS(symbol=f"G{h % 999}")] if (h >> 24) % 9 else []
    return NS(mim=mim, title=f"T{mim}", entry_type="phenotype" if (h >> 32) % 11 else "gene", genes=genes,
              cited_pmids=[str(i) for i in range(1 + h % 14)], hpo_annotations=[NS(aspect="P")] * ((h >> 8) % 12),
              scoped_paragraphs=[object()] * ((h >> 16) % 4), inheritance=["AR"])


# Recorded with src/aiomim/evalset.py before the `exclude` parameter was added (same synthetic pool and records).
BEFORE_EXCLUDE = [
    ({"n": 20, "seed": 20261127},
     ["102527", "102268", "100492", "101491", "602157", "601935", "600566", "600270", "611565", "611528", "611417",
      "610936", "617935", "616899", "617454", "616307", "620973", "621343", "620677", "620862"]),
    ({"n": 23, "seed": 13, "min_refs": 3, "max_refs": 9},
     ["100381", "101454", "101195", "101713", "101676", "601010", "602120", "601750", "600603", "601602", "610011",
      "611713", "610862", "612009", "612157", "616973", "617713", "617454", "617824", "621750", "621343", "621491",
      "621121"]),
    ({"n": 30, "seed": 5, "fill_short": True},
     ["102675", "102897", "102564", "102527", "101491", "102268", "601750", "601602", "602157", "600751", "601306",
      "600714", "610011", "611417", "611565", "612009", "610603", "611528", "616270", "617972", "617935", "616159",
      "616307", "617713", "620603", "620196", "620159", "620862", "620011", "620677"]),
]


@pytest.fixture
def synthetic_pool(monkeypatch):
    """`evalset.candidates` and `gold.build_gold` replaced (a stand-in `aiomim.gold` module for the test only, since
    the real one would import the stubbed nomenclature service)."""
    import sys
    import types

    from aiomim import evalset
    fake_gold_module = types.ModuleType("aiomim.gold")
    fake_gold_module.build_gold = _fake_gold
    monkeypatch.setitem(sys.modules, "aiomim.gold", fake_gold_module)
    monkeypatch.setattr(evalset, "candidates", _sample_mims)
    return evalset


@pytest.mark.parametrize("kw,expected", BEFORE_EXCLUDE)
def test_sample_without_exclude_is_the_draw_it_was(synthetic_pool, kw, expected):
    evalset = synthetic_pool
    assert [r["mim"] for r in evalset.sample(**kw)] == expected
    assert [r["mim"] for r in evalset.sample(**kw, exclude=())] == expected
    assert [r["mim"] for r in evalset.sample(**kw, exclude=frozenset())] == expected


def test_exclude_draws_over_the_pool_minus_the_list(synthetic_pool, monkeypatch):
    evalset = synthetic_pool
    gone = {"102527", "601935", "616899", "999999"}
    got = [r["mim"] for r in evalset.sample(n=20, seed=20261127, exclude=gone)]
    assert not set(got) & gone
    # the same as narrowing the candidates before the call (what Study L's draw did)
    monkeypatch.setattr(evalset, "candidates", lambda: [m for m in _sample_mims() if m not in gone])
    assert [r["mim"] for r in evalset.sample(n=20, seed=20261127)] == got


# --------------------------------------------------------------------------- #
# 6. The cap
# --------------------------------------------------------------------------- #


def test_the_ledger_refuses_the_call_over_the_cap(tmp_path):
    ledger = runner.Ledger(tmp_path / "ledger.json", cap=2)
    backend = runner.LedgerBackend(FakeBackend(), ledger, "direct", "generate")
    kw = dict(system="s", prompt="p", schema=schema_for(__import__("aiomim.facts", fromlist=["XSplit"]).XSplit),
              model="m", effort="medium")
    backend.complete(**kw)
    backend.complete(**kw)
    with pytest.raises(runner.CapReached):
        backend.complete(**kw)
    with pytest.raises(runner.CapReached):
        backend.check()
    data = ledger.read()
    assert data["calls"] == 2 and data["cap"] == 2 and data["by_cell"]["direct"]["by_step"]["generate"]["calls"] == 2
    assert runner.Ledger(tmp_path / "other.json").cap == confirm.CALL_CAP == 12_000


# --------------------------------------------------------------------------- #
# 7. One fake entry end to end
# --------------------------------------------------------------------------- #


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class FakeBackend:
    """A `ClaudeCode` stand-in answering every call of Study C by its reply schema; records each request."""

    def __init__(self, stop=None):
        from aiomim import extract, synthesize
        from aiomim.auditstress import XOmissions
        from aiomim.evaluate import XPairs
        from aiomim.facts import XMarks, XSplit
        from aiomim.gaps import XGapVerdicts
        from aiomim.strategies import cohort, cohort_matched, kg_matched
        from aiomim.strategies.agent import AEntry
        from aiomim.verify import XAudit, XClaimSets

        self.scripted = ScriptedLLM()
        models = [extract.XExtraction, extract.XChoices, synthesize.DEntry, kg_matched.KMEntry, cohort.XCases,
                  cohort_matched.CMEntry, AEntry, XOmissions, XClaimSets, XAudit, XSplit, XMarks, XGapVerdicts, XPairs]
        self.by_schema = {json.dumps(schema_for(m), sort_keys=True): m for m in models}
        self.requests: list[dict] = []
        self.stop = stop or (lambda system, prompt: False)
        self.lock = threading.Lock()

    def complete(self, *, system, prompt, schema, model, effort, tools=(), workdir=None, timeout_s=None):
        cls = self.by_schema[json.dumps(schema, sort_keys=True)]
        with self.lock:
            self.requests.append({"system": _sha(system), "schema": _sha(json.dumps(schema)), "effort": effort,
                                  "model": model, "cls": cls.__name__, "tools": ",".join(tools) or "-"})
        meta = {"model": model, "effort": effort, "input_tokens": 100, "output_tokens": 10, "cost_usd": 0.01,
                "seconds": 0.0, "turns": 1, "safety_stops": 0}
        if self.stop(system, prompt):
            return {}, {**meta, "safety_stops": 1}
        own = getattr(self, f"_{cls.__name__}", None)
        data = own(prompt) if own else getattr(self.scripted, f"_{cls.__name__}")(prompt).model_dump()
        return data, meta

    @staticmethod
    def _XSplit(prompt):
        return {"facts": ["the sibs had dystonia", "the variant was homozygous", "onset was in childhood"]}

    @staticmethod
    def _XMarks(prompt):
        n = len(re.findall(r"^\d+\. ", prompt.split("<facts>")[1].split("</facts>")[0], re.M))
        return {"marks": [{"n": i, "status": ("present", "partial", "absent")[(i - 1) % 3], "note": ""}
                          for i in range(1, n + 1)]}

    @staticmethod
    def _XGapVerdicts(prompt):
        n = len(re.findall(r"^\d+\. ", prompt.split("<facts>")[1].split("</facts>")[0], re.M))
        text = prompt.split("<paper", 1)[1].split("\n", 1)[1]
        quote = " ".join(text.split()[:6])
        return {"verdicts": [{"n": i, "in_text": "yes" if i == 1 else "no", "quote": quote if i == 1 else ""}
                             for i in range(1, n + 1)]}

    @staticmethod
    def _XClaimSets(prompt):
        ids = re.findall(r'<paragraph id="([^"]+)">', prompt)
        return {"paragraphs": [{"paragraph_id": i, "claims": [{"text": f"claim of {i}", "pmids": []}]} for i in ids]}

    @staticmethod
    def _XAudit(prompt):
        ids = re.findall(r"^\[([^\]]+#\d+)\]", prompt, re.M)
        return {"verdicts": [{"claim_id": c, "verdict": "partially_supported", "evidence_quote": "", "explanation": ""}
                             for c in ids]}

    @staticmethod
    def _XOmissions(prompt):
        if "PMID 222" in prompt:
            return {"omissions": [{"finding": "Spasticity of the legs at age 12 years.",
                                   "quote": "Spasticity of the legs was noted at age 12 years."}]}
        return {"omissions": []}

    @staticmethod
    def _XPairs(prompt):
        return {"pairs": []}

    @staticmethod
    def _AEntry(prompt):
        P = lambda text, pmids, quotes: {"text": text, "pmids": pmids, "quotes": quotes}  # noqa: E731
        return {"intro": P("A number sign (#) is used with this entry because DYTOA is caused by homozygous "
                           "mutation in the GENEX gene.", ["111"], ["three affected sibs had childhood-onset"]),
                "sections": [{"name": "clinical_features", "paragraphs": [
                    P("Smith and Jones (2005) described a girl with dystonia and seizures.", ["222"],
                      ["A 9-year-old girl presented with dystonia and seizures."])]}],
                "relationships": [{"gene_symbol": "GENEX", "inheritance": ["AR"], "pmids": ["111"]}],
                "allelic_variants": [],
                "clinical_synopsis": [{"feature": "dystonia", "hpo_label": "Dystonia", "pmids": ["111"]}],
                "papers_read": ["111", "222"], "process_note": "read both"}


PARAGRAPHS = ("Kaya et al. (2001) described three Turkish sibs with childhood-onset generalized dystonia; curators' "
              "summary of report 111.",
              "Smith and Jones (2005) reported a girl with dystonia, seizures and a homozygous R34W mutation; curators' "
              "summary of report 222.")


@pytest.fixture
def study(tmp_path, monkeypatch):
    """A repository root with one drawn entry (600000: paper 111 abstract only, paper 222 readable in full, one
    curator paragraph about each), its reference already built, under a temporary data home and runs folder."""
    from aiomim.config import get_settings
    from aiomim.models import GoldAllelicVariant, GoldEntry, GoldGene, GoldParagraph
    from aiomim.pipeline import _paper_record

    monkeypatch.setenv("AIOMIM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("AIOMIM_RUNS", str(tmp_path / "runs"))
    get_settings.cache_clear()
    root = tmp_path / "repo"
    (root / "evalsets").mkdir(parents=True)
    (root / confirm.EVALSET_FILE).write_text("# drawn\nmim\tstratum\n600000\t600000-609999\n")
    monkeypatch.setattr(hashes, "cli_version", lambda: "2.1.332 (Claude Code)")
    hashes.write(root, version="2.1.332 (Claude Code)")
    gold = GoldEntry(mim="600000", prefix="#", title=SEED.title, cited_pmids=["111", "222"],
                     genes=[GoldGene(symbol="GENEX")],
                     allelic_variants=[GoldAllelicVariant(omim_id="612345.0001", gene_symbol="GENEX", paragraphs=[
                         GoldParagraph(text=PARAGRAPHS[0], pmids=["111"], mims=["600000"]),
                         GoldParagraph(text=PARAGRAPHS[1], pmids=["222"], mims=["600000"])])])
    d = tmp_path / "runs" / confirm.RUN / "600000"
    d.mkdir(parents=True)
    (d.parent / "draw.json").write_text(json.dumps({"selected": [{"mim": "600000"}]}))   # the draw's record
    (d / "gold.json").write_text(gold.model_dump_json())
    (d / "seed.json").write_text(SEED.model_dump_json())
    (d / "papers.json").write_text(json.dumps([_paper_record(p) for p in PAPERS]))
    monkeypatch.setattr(runner.Entry, "papers", property(lambda self: PAPERS))
    for name in ("eval_genes", "eval_inheritance", "eval_references"):
        monkeypatch.setattr(f"aiomim.evaluate.{name}", lambda *a, **k: {})
    monkeypatch.setattr("aiomim.evaluate.eval_synopsis", lambda entry, gold: {"exact": {"f1": 0.5}})
    # registered: the repository's study files committed and tagged (the code lives elsewhere in this test)
    (root / "studies" / "confirmatory" / "PROTOCOL.md").write_text("# Protocol\n")
    (root / ".gitignore").write_text("__pycache__/\n")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "protocol")
    _git(root, "tag", confirm.TAG)
    yield root, d
    get_settings.cache_clear()


def freeze_and_commit(root: Path, inner=None) -> dict:
    """freeze, then commit frozen_hashes.tsv, as section 10 requires before the run."""
    out = runner.freeze(root, inner=inner)
    _git(root, "add", confirm.FROZEN_HASHES_FILE)
    _git(root, "commit", "-q", "--allow-empty", "-m", "frozen hashes")
    return out


def test_one_fake_entry_freeze_run_analyse(study):
    root, d = study
    backend = FakeBackend()
    fr = freeze_and_commit(root, inner=backend)
    assert fr["not_frozen"] == [] and not fr["failed"]
    frozen = json.loads((d / "frozen.json").read_text())
    assert frozen["subsets"]["full_text"] and frozen["subsets"]["hidden_text"]
    assert frozen["subsets"]["hidden_pmids"] == ["222"] and frozen["n_facts"] == 6 and frozen["n_facts_about_hidden"] == 3
    tsv = (root / confirm.FROZEN_HASHES_FILE).read_text()
    assert "600000\t600000-609999\t2\t1\tyes\tyes\t2\t2\t6\t3" in tsv
    for text in PARAGRAPHS:
        assert text not in tsv and "dystonia" not in tsv                     # hashes only, never wording
    n_freeze = len(backend.requests)
    assert n_freeze == 4                                                       # two splits, two judgements

    out = runner.run(root, inner=backend)
    assert out["stopped"] is None and not out["failures"]
    assert out["results"]["600000"] == {a: "done" for a in confirm.ARMS}
    for arm in confirm.ARMS:
        assert (d / f"entry.{arm}.json").exists() and (d / f"eval.{arm}.json").exists()
        entry = json.loads((d / f"entry.{arm}.json").read_text())
        assert entry["meta"]["repair"] == "not run (no repair for any arm)"
        assert entry["meta"]["audit"] and entry["meta"]["strategy"] == arm
    hidden = json.loads((d / "entry.hidden.json").read_text())
    assert hidden["meta"]["papers_by_content_level"] == {"abstract": 2}
    rec = json.loads((d / "entry.recommended.json").read_text())["meta"]["recommended"]
    assert rec["route"] == "checklist draft with the completeness pass" and rec["revision"]["called"]
    # every request is one the registered table lists: the same system prompt, schema, model and effort
    table = hashes.rows()
    listed = {(r["system_sha256"], r["schema_sha256"], r["effort"], r["model"], r["tools"]) for r in table}
    sent = {(q["system"], q["schema"], q["effort"], q["model"], q["tools"]) for q in backend.requests}
    assert sent <= listed, sent - listed
    used_units = {r["unit"] for r in table
                  if (r["system_sha256"], r["schema_sha256"], r["effort"], r["model"], r["tools"]) in sent}
    assert set(confirm.ARMS) | {"fact split", "availability", "marking", "claim audit"} <= used_units
    # the ledger counted every new call
    ledger = runner.Ledger(d.parent / runner.LEDGER).read()
    assert ledger["calls"] == len(backend.requests) and ledger["by_cell"]["setup"]["calls"] == n_freeze
    assert set(ledger["by_cell"]) == {"setup", *confirm.ARMS}
    # resumable: a second run sends nothing
    n = len(backend.requests)
    runner.run(root, inner=backend)
    assert len(backend.requests) == n
    st = runner.status(root)
    assert all(st["arms"][a] == {"complete": 1} for a in confirm.ARMS)

    result = analysis.report(root)
    md = (root / confirm.RESULTS_DIR / "confirmatory.md").read_text()
    js = (root / confirm.RESULTS_DIR / "confirmatory.json").read_text()
    for text in (*PARAGRAPHS, "the sibs had dystonia", "onset was in childhood", A_TEXT[:40]):
        assert text not in md and text not in js
    assert result["subsets"] == {"all": 1, "full_text": 1, "hidden_text": 1}
    h1 = hyp(result, "H1")
    assert h1["main"]["n"] == 1 and h1["main"]["stats"]["ci90"] is None and h1["result"] == "not rejected"
    assert all(not hyp(result, f"H{k}")["tested"] for k in range(2, 6))
    assert result["completion"]["recommended"]["counts"]["complete"] == 1
    assert result["cli"] == {"registered": "2.1.332 (Claude Code)", "seen": ["2.1.332 (Claude Code)"], "same": True}
    assert result["deviations"] == [] and result["missing_entries"] == [] and result["every_arm_final"]["all"] == 1
    assert not (root / confirm.DEVIATIONS_FILE).exists()
    with pytest.raises(RuntimeError, match="generation has started"):
        runner.freeze(root, inner=backend)


def test_a_stopped_writer_leaves_no_draft_and_is_never_asked_again(study):
    from aiomim.strategies.closedbook import CLOSEDBOOK_SYSTEM

    root, d = study
    backend = FakeBackend(stop=lambda system, prompt: system == CLOSEDBOOK_SYSTEM)
    freeze_and_commit(root, inner=backend)
    runner.run(root, inner=backend)
    entry = json.loads((d / "entry.closedbook.json").read_text())
    assert "safety filter" in entry["meta"]["stopped"] and entry["meta"]["audit"] == "not run (no draft)"
    assert runner.arm_record(d, "closedbook")["status"] == "no_draft"
    n = sum(1 for q in backend.requests if q["system"] == _sha(CLOSEDBOOK_SYSTEM))
    assert n == 1
    (d / "entry.closedbook.json").unlink()
    (d / "eval.closedbook.json").unlink()
    runner.run(root, inner=backend)                               # regenerated: the stop is read from the cache
    assert sum(1 for q in backend.requests if q["system"] == _sha(CLOSEDBOOK_SYSTEM)) == 1
    assert runner.arm_record(d, "closedbook")["status"] == "no_draft"


def test_the_cap_stops_the_run_cleanly_and_a_rerun_continues(study, monkeypatch):
    root, d = study
    backend = FakeBackend()
    freeze_and_commit(root, inner=backend)
    used = runner.Ledger(d.parent / runner.LEDGER).used()
    # direct reading: writer, synopsis normalisation, claim decomposition, one paper's audit; its scoring is cut
    monkeypatch.setattr(runner, "CALL_CAP", used + 4)
    out = runner.run(root, inner=backend)
    assert out["stopped"] and "cap of" in out["stopped"]
    assert runner.Ledger(d.parent / runner.LEDGER).used() == used + 4 == len(backend.requests)
    assert (d / "entry.direct.json").exists() and not (d / "eval.direct.json").exists()   # scoring was cut
    assert not (d / "entry.hidden.json").exists()
    # at the cap a rerun makes no call
    out = runner.run(root, inner=backend)
    assert out["stopped"] and "already reached" in out["stopped"] and len(backend.requests) == used + 4
    # with room the run continues; the calls already made come from the cache
    monkeypatch.setattr(runner, "CALL_CAP", 10_000)
    out = runner.run(root, inner=backend)
    assert out["stopped"] is None and all((d / f"eval.{a}.json").exists() for a in confirm.ARMS)
    # no interim analysis below the cap with an unfinished run
    (d / "eval.closedbook.json").unlink()
    with pytest.raises(RuntimeError, match="no interim analysis"):
        analysis.report(root)


def test_the_run_refuses_changed_prompts_and_unfrozen_entries(study, monkeypatch):
    from aiomim.confirm import guard

    root, d = study
    with pytest.raises(RuntimeError, match="run freeze first"):
        runner.run(root, inner=FakeBackend())
    freeze_and_commit(root, inner=FakeBackend())
    rows = (root / confirm.PROMPT_HASHES_FILE).read_text().replace("\tsynthesize.DIRECT_SYSTEM\t", "\tX\t", 1)
    (root / confirm.PROMPT_HASHES_FILE).write_text(rows)
    with pytest.raises(guard.Refused, match="prompt_hashes.tsv"):           # the file differs from the tag
        runner.run(root, inner=FakeBackend())
    with pytest.raises(RuntimeError, match="prompts or schemas differ"):    # a deviation does not excuse the prompts
        runner.run(root, inner=FakeBackend(), deviation="testing")
    # frozen_hashes.tsv is written after the tag: allowed, but it must be committed and match the frozen records
    _git(root, "checkout", "--", confirm.PROMPT_HASHES_FILE)
    hashes_file = root / confirm.FROZEN_HASHES_FILE
    good = hashes_file.read_text()
    hashes_file.write_text(good + "#\n")
    with pytest.raises(guard.Refused, match="uncommitted changes"):           # changed in the working tree
        runner.run(root, inner=FakeBackend())
    _git(root, "add", confirm.FROZEN_HASHES_FILE)
    with pytest.raises(guard.Refused, match="uncommitted changes"):           # staged, not committed
        runner.run(root, inner=FakeBackend(), deviation="a deviation does not excuse it either")
    _git(root, "commit", "-q", "-m", "tampered")
    with pytest.raises(RuntimeError, match="does not match"):                  # committed, but not the records
        runner.run(root, inner=FakeBackend())
    assert not (root / confirm.DEVIATIONS_FILE).exists()                      # a refused run logs no deviation
    hashes_file.write_text(good)
    _git(root, "commit", "-q", "-am", "restored")
    out = runner.run(root, inner=FakeBackend())
    assert out["stopped"] is None and (d / "eval.closedbook.json").exists()


def test_the_run_needs_frozen_hashes_committed_and_freeze_is_guarded(study):
    from aiomim.confirm import guard

    root, d = study
    protocol = root / "studies" / "confirmatory" / "PROTOCOL.md"
    protocol.write_text("# Protocol, edited after the tag\n")
    with pytest.raises(guard.Refused, match="PROTOCOL.md"):                    # freeze: the same guard
        runner.freeze(root, inner=FakeBackend())
    assert not (d / "frozen.json").exists()
    _git(root, "checkout", "--", "studies/confirmatory/PROTOCOL.md")
    runner.freeze(root, inner=FakeBackend())                                   # frozen_hashes.tsv written, untracked
    runner.freeze(root, inner=FakeBackend())                                   # its own file does not stop a refreeze
    with pytest.raises(guard.Refused, match="is not committed"):
        runner.run(root, inner=FakeBackend())
    assert not (d / "entry.direct.json").exists()


def test_the_run_is_refused_without_the_tag_or_with_a_changed_tree_unless_a_deviation_is_logged(study):
    from aiomim.confirm import guard

    root, d = study
    backend = FakeBackend()
    freeze_and_commit(root, inner=backend)
    (root / "src" / "aiomim").mkdir(parents=True)
    (root / "src" / "aiomim" / "transport_fix.py").write_text("RETRY = 3\n")       # an untracked .py under src/aiomim
    with pytest.raises(guard.Refused, match="transport_fix.py"):
        runner.run(root, inner=backend)
    assert not (d / "entry.direct.json").exists() and not (root / confirm.DEVIATIONS_FILE).exists()
    out = runner.run(root, inner=backend, deviation="a transport fix", command="python -m aiomim.confirm run")
    assert out["stopped"] is None and (d / "eval.closedbook.json").exists()
    log = (root / confirm.DEVIATIONS_FILE).read_text()
    assert "## Deviation 1: run started with --deviation (" in log and "Reason: a transport fix" in log
    assert "git diff --stat confirmatory-protocol-v1 -- src/aiomim studies/confirmatory" in log
    assert "src/aiomim/transport_fix.py" in log
    result = analysis.report(root)
    assert [x["heading"].split(" (")[0] for x in result["deviations"]] == ["Deviation 1: run started with --deviation"]
    md = (root / confirm.RESULTS_DIR / "confirmatory.md").read_text()
    assert "## Deviations" in md and "Deviation 1: run started with --deviation" in md
    _git(root, "tag", "-d", confirm.TAG)
    with pytest.raises(guard.Refused, match="tag confirmatory-protocol-v1 is missing"):
        runner.run(root, inner=backend, deviation="no tag")


def test_a_step_that_fails_in_two_runs_counts_as_not_run(study, monkeypatch):
    root, d = study
    backend = FakeBackend()
    freeze_and_commit(root, inner=backend)
    real, tries = runner.score, []

    def flaky(e, arm, inner=None):
        if arm == "agent":
            tries.append(arm)
            raise ValueError("a transient scoring error")
        return real(e, arm, inner)

    monkeypatch.setattr(runner, "score", flaky)
    runner.run(root, inner=backend)
    failed = json.loads((d / "failed.agent.json").read_text())
    assert failed["attempts"] == {"score": 1} and not failed["final"] and len(tries) == 1
    assert runner.status(root)["arms"]["agent"] == {"failed once": 1}
    assert runner.arm_record(d, "agent")["status"] == "failed"
    with pytest.raises(RuntimeError, match="no interim analysis"):           # not final yet: the run is unfinished
        analysis.report(root)
    out = runner.run(root, inner=backend)                                     # the rerun fails again: final
    assert out["results"]["600000"]["agent"] == "not run (failed in two runs)"
    failed = json.loads((d / "failed.agent.json").read_text())
    assert failed["attempts"] == {"score": 2} and failed["final"] and len(tries) == 2
    assert "## Deviation 1: a step failed in two runs" in (root / confirm.DEVIATIONS_FILE).read_text()
    runner.run(root, inner=backend)                                           # a final failure is not tried again
    assert len(tries) == 2
    assert runner.arm_record(d, "agent")["status"] == "not_run_final"
    result = analysis.report(root)                                            # finished: every step is final
    assert result["completion"]["agent"]["not_run_after_two_failures"] == ["600000"]
    # the agent counts as not run: the entry leaves H3 (agent - direct) only
    assert hyp(result, "H3")["left_out"]["arm_not_run_after_two_failures"] == ["600000"]
    assert hyp(result, "H3")["n_entry_set"] == 0 and len(result["deviations"]) == 1
    for k in (1, 2, 4, 5):
        assert hyp(result, f"H{k}")["n_entry_set"] == 1 and hyp(result, f"H{k}")["main"]["n"] == 1


def test_a_freeze_failure_leaves_the_entry_missing_and_freezing_ends_when_the_run_starts(study):
    from aiomim.facts import SPLIT_SYSTEM

    class Broken(FakeBackend):
        def complete(self, **kw):
            if kw["system"] == SPLIT_SYSTEM:
                raise ValueError("the split service failed")
            return super().complete(**kw)

    root, d = study
    out = runner.freeze(root, inner=Broken())
    assert out["not_frozen"] == ["600000"] and "could not be split" in out["failed"]["600000"]
    assert json.loads((d / "failed.freeze.json").read_text())["attempts"] == 1
    assert "Not frozen (missing, not replaced; section 7): 600000." in (root / confirm.FROZEN_HASHES_FILE).read_text()
    # an error may be rerun before the run starts: a second freeze succeeds and rewrites frozen_hashes.tsv
    out = runner.freeze(root, inner=FakeBackend())
    assert out["not_frozen"] == [] and not (d / "failed.freeze.json").exists()
    assert "Not frozen (missing, not replaced; section 7): none." in (root / confirm.FROZEN_HASHES_FILE).read_text()


def test_an_entry_still_not_frozen_when_the_run_starts_is_missing(study):
    from aiomim.facts import SPLIT_SYSTEM

    class Broken(FakeBackend):
        def complete(self, **kw):
            if kw["system"] == SPLIT_SYSTEM:
                raise ValueError("the split service failed")
            return super().complete(**kw)

    root, d = study
    freeze_and_commit(root, inner=Broken())
    out = runner.run(root, inner=FakeBackend())
    assert out["missing"] == ["600000"] and out["entries"] == [] and not (d / "entry.direct.json").exists()
    log = (root / confirm.DEVIATIONS_FILE).read_text()
    assert "## Deviation 1: drawn entries missing" in log and "- 600000: RuntimeError" in log
    runner.run(root, inner=FakeBackend())
    assert (root / confirm.DEVIATIONS_FILE).read_text().count("## Deviation") == 1    # logged once
    with pytest.raises(RuntimeError, match="generation has started"):          # not replaced, not refrozen
        runner.freeze(root, inner=FakeBackend())
    result = analysis.report(root)
    assert result["missing_entries"] == ["600000"] and result["subsets"]["all"] == 0


def test_the_recommended_arms_stopped_check_is_recorded_as_a_dropped_paper(study):
    from aiomim.auditstress import COMPLETE_SYSTEM

    root, d = study
    backend = FakeBackend(stop=lambda system, prompt: system == COMPLETE_SYSTEM and "PMID 222" in prompt)
    freeze_and_commit(root, inner=backend)
    runner.run(root, inner=backend)
    meta = json.loads((d / "entry.recommended.json").read_text())["meta"]
    assert meta["recommended"]["papers_failed"] == ["222"] and "stopped" in meta["recommended"]["failures"]["222"]
    rec_ = runner.arm_record(d, "recommended")
    assert rec_["status"] == "incomplete" and rec_["dropped"] == ["222"]
    result = analysis.report(root)
    pl = hyp(result, "H2")["sensitivity"]["paper_level"]
    assert pl["exclusions"]["papers_excluded"] == 1 and pl["exclusions"]["facts_excluded"] == 3   # paragraph about 222
    assert result["completion"]["recommended"]["incomplete"] == {"600000": ["222"]}


def test_fill_protocol_writes_section_11_and_is_refused_after_the_tag(tmp_path):
    from aiomim.confirm import guard, register

    root = tmp_path / "repo"
    (root / "evalsets").mkdir(parents=True)
    (root / "evalsets" / "a.tsv").write_text("mim\tstratum\n612345\tx\n")
    (root / "evalsets" / "largeft8.tsv").write_text("#   155600 119 54 33 998176 yes yes\nmim\n155600\n")
    (root / "studies" / "confirmatory").mkdir(parents=True)
    protocol = Path(__file__).resolve().parents[1] / confirm.PROTOCOL_FILE
    (root / confirm.PROTOCOL_FILE).write_text(protocol.read_text())
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "draft")
    r = register.fill(root, version="9.9.9 (Claude Code)")
    text = (root / confirm.PROTOCOL_FILE).read_text()
    sha = hashlib.sha256((root / confirm.EXCLUDED_FILE).read_bytes()).hexdigest()
    assert f"| SHA-256 of `excluded_mims.txt` | `{sha}` (2 MIM numbers) |" in text
    assert "| Claude Code CLI version | `9.9.9 (Claude Code)` |" in text
    assert (f"| SHA-256 of every system prompt and JSON schema the arms use | `{confirm.PROMPT_HASHES_FILE}` "
            f"({r['prompt_hashes']['rows']} rows) |") in text
    assert draw.registered_exclusion_hash(text) == sha
    assert register.fill(root, version="9.9.9 (Claude Code)")["values"] == r["values"]   # idempotent
    assert (root / confirm.PROTOCOL_FILE).read_text() == text
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "filled")
    _git(root, "tag", confirm.TAG)
    with pytest.raises(guard.Refused, match="exists"):
        register.fill(root, version="9.9.9 (Claude Code)")


def test_run_order_is_the_seeded_shuffle_of_the_sorted_entries():
    mims = ["600002", "100001", "620005", "610003"]
    order = sorted(mims, key=int)
    random.Random(20261127).shuffle(order)
    assert runner.run_order(mims) == order
    assert confirm.arms_for({"full_text": True, "hidden_text": False}) == (
        "direct", "recommended", "agent", "kg_matched", "cohort_matched", "closedbook")
    assert confirm.arms_for({"full_text": True, "hidden_text": True}) == confirm.ARMS


def test_freeze_takes_its_entries_from_the_draw_only(study):
    root, d = study
    (d.parent / "draw.json").write_text(json.dumps({"selected": [{"mim": "600001"}]}))
    with pytest.raises(RuntimeError, match="not the record of the draw"):
        runner.freeze(root, inner=FakeBackend())
    (d.parent / "draw.json").unlink()
    with pytest.raises(RuntimeError, match="not the record of the draw"):
        runner.freeze(root, inner=FakeBackend())
