"""Redaction of passages identical to curator text (aiomim.redact). All text here is synthetic."""

import json

import pytest

from aiomim import redact as R
from aiomim.redact import MARKER, CuratorIndex, Removed, redact_json_text, redact_obj, redact_text, redact_tsv

# Two invented "curator" paragraphs (no relation to any real entry).
CURATOR_A = ("The quorlax protein was studied in eleven unrelated families from the valley of Zentra, where "
             "affected members showed slowly progressive blue tinting of the fingernails beginning in adolescence.")
CURATOR_B = ("In a cohort of plover breeders, Trel et al. (2031) found that a frameshift in the GRUNT gene "
             "segregated with the ochre feather phenotype in all tested birds of the third generation.")
PASSAGE_A = CURATOR_A[4:130]       # 126 characters taken from the middle of A


def test_spans_overlapping_and_adjacent_are_merged():
    index = CuratorIndex([CURATOR_A])
    # Two passages of A that overlap in the draft, then a second copy after a full stop only.
    first, second = CURATOR_A[:90], CURATOR_A[60:170]
    text = f"Intro words here. {first}{second[30:]}. {CURATOR_A[:80]} closing words of our own."
    out, removed = redact_text(text, index)
    assert out.startswith("Intro words here. ")
    assert out.endswith(" closing words of our own.")
    # Overlapping and adjacent passages merge into one span and one marker.
    assert out.count(MARKER) == 1 and removed.spans == 1
    assert removed.chars == len(text[len("Intro words here. "):-len(" closing words of our own.")].strip())


def test_separate_passages_are_separate_spans():
    index = CuratorIndex([CURATOR_A, CURATOR_B])
    text = f"{CURATOR_A[:70]} Our own sentence lies between them. {CURATOR_B[100:]}"
    out, removed = redact_text(text, index)
    assert removed.spans == 2 and out.count(MARKER) == 2
    assert "Our own sentence lies between them." in out


def test_normalisation_whitespace_and_case_and_position_mapping():
    index = CuratorIndex([CURATOR_A])
    # Same passage with different case, line breaks and doubled spaces.
    messy = PASSAGE_A.upper().replace(" ", "  \n ", 3)
    text = f"Before   it.\t{messy}  After it."
    out, removed = redact_text(text, index)
    assert out == f"Before   it.\t{MARKER}  After it."          # original spacing outside the span kept
    assert removed.spans == 1 and removed.chars == len(messy)
    norm, pos = R.normalise("  Ab \n\t C ")
    assert norm == "ab c" and pos == [2, 3, 4, 8]


def test_normalisation_does_not_fold_punctuation():
    index = CuratorIndex([CURATOR_A])
    altered = PASSAGE_A.replace(" ", "-")                     # hyphens for spaces: not identical
    assert redact_text(altered, index) == (altered, Removed())


def test_nothing_below_sixty_characters_is_redacted():
    index = CuratorIndex([CURATOR_A])
    for n in (30, 58, 59):
        text = f"Prefix of ours: {CURATOR_A[10:10 + n]} and a suffix of ours."   # shared edge spaces don't count
        assert redact_text(text, index) == (text, Removed()), n
    start = next(i for i in range(10, 40) if CURATOR_A[i] != " " and CURATOR_A[i + 59] != " ")
    text = f"Prefix of ours: {CURATOR_A[start:start + 60]} and a suffix of ours."   # exactly 60
    out, removed = redact_text(text, index)
    assert removed.spans == 1 and MARKER in out
    # A curator text shorter than 60 characters is never a source.
    short = "brief curator line of forty-odd characters"
    assert redact_text(f"We wrote: {short}, then more.", [short])[1] == Removed()


def test_shared_passages_across_two_short_matches_do_not_add_up():
    # Two 40-character pieces of A joined by our own words: neither is 60 long.
    text = f"{CURATOR_A[:40]} plus words of our own {CURATOR_A[50:90]}"
    assert redact_text(text, [CURATOR_A])[1] == Removed()


def test_citations_and_pmids_inside_a_span_are_kept():
    index = CuratorIndex([CURATOR_B])
    text = f"Results. {CURATOR_B} [PubMed: 99999999] PMID: 12345678."
    out, removed = redact_text(text, index)
    assert "Trel et al. (2031)" in out
    assert "[PubMed: 99999999]" in out and "PMID: 12345678" in out
    assert out.count(MARKER) == 2 and removed.spans == 1     # one span, prose on both sides of the citation
    assert "frameshift" not in out and "plover" not in out
    paren = CURATOR_A[:70] + " (Moss and Fenn, 2029; Ito et al., 2030) " + CURATOR_A[70:150]
    out, _ = redact_text(paren, [paren])
    assert "(Moss and Fenn, 2029; Ito et al., 2030)" in out and "quorlax" not in out


def test_markdown_structure_is_kept():
    index = CuratorIndex([CURATOR_A])
    md = (f"## Clinical Features\n\n{PASSAGE_A}\n\n### Molecular Genetics\n\n- {CURATOR_A[:100]}\n\n"
          f"| Col | Text |\n|---|---|\n| 1 | {CURATOR_A[20:120]} |\n")
    out, removed = redact_text(md, index)
    assert out.startswith("## Clinical Features\n\n")
    assert "\n\n### Molecular Genetics\n\n- " + MARKER in out
    assert f"| 1 | {MARKER} |" in out and "| Col | Text |\n|---|---|\n" in out
    assert removed.spans == 3
    # A heading that is itself identical to curator text stays.
    heading = "# " + PASSAGE_A + "\n\nBody of ours.\n"
    assert redact_text(heading, index) == (heading, Removed())


def test_passage_does_not_cross_table_cells_or_paragraphs():
    index = CuratorIndex([CURATOR_A])
    split = f"| {CURATOR_A[:45]} | {CURATOR_A[46:95]} |\n\n{CURATOR_A[100:140]}\n\n{CURATOR_A[141:180]}\n"
    assert redact_text(split, index) == (split, Removed())


def test_json_stays_valid_and_keys_untouched():
    key = CURATOR_A[:70]                                       # a key identical to curator text is never changed
    doc = {"meta": {"strategy": "direct", "n": 3}, key: 1,
           "sections": [{"heading": "Clinical Features", "paragraphs": [
               {"text": f"Novel words. {PASSAGE_A}", "pmids": ["123"]},
               {"text": "Quote \"inside\" \\ backslash é " + CURATOR_B, "pmids": []}]}]}
    for raw in (json.dumps(doc, indent=1), json.dumps(doc, separators=(",", ":"), ensure_ascii=False)):
        out, removed = redact_json_text(raw, [CURATOR_A, CURATOR_B])
        data = json.loads(out)
        assert removed.spans == 2 and key in data and data[key] == 1
        assert data["meta"] == doc["meta"]
        paras = data["sections"][0]["paragraphs"]
        assert paras[0]["text"] == f"Novel words. {MARKER}" and paras[0]["pmids"] == ["123"]
        assert paras[1]["text"].startswith("Quote \"inside\" \\ backslash é ")
        assert "Trel et al. (2031)" in paras[1]["text"]
    # Unchanged bytes outside redacted strings.
    raw = json.dumps({"a": 1.5e-07, "b": [1, 2], "c": "no match here"}, indent=2)
    assert redact_json_text(raw, [CURATOR_A]) == (raw, Removed())
    obj, removed = redact_obj(doc, [CURATOR_A])
    assert obj[key] == 1 and removed.spans == 1 and doc["sections"][0]["paragraphs"][0]["text"].endswith(PASSAGE_A)


def test_tsv_cells_are_redacted_one_by_one():
    tsv = f"mim\tlabel\tpmids\n100001\t{PASSAGE_A}\t123;456\n100002\tshort\t789\n"
    out, removed = redact_tsv(tsv, [CURATOR_A])
    assert out == f"mim\tlabel\tpmids\n100001\t{MARKER}\t123;456\n100002\tshort\t789\n"
    assert removed.spans == 1


def test_redaction_is_idempotent():
    index = CuratorIndex([CURATOR_A, CURATOR_B])
    text = f"# Title\n\nOur intro. {CURATOR_B}\n\n{CURATOR_A.upper()} Our outro."
    once, r1 = redact_text(text, index)
    twice, r2 = redact_text(once, index)
    assert r1.spans >= 2 and once == twice and r2 == Removed()
    raw = json.dumps({"t": text})
    j1, _ = redact_json_text(raw, index)
    assert redact_json_text(j1, index) == (j1, Removed())


def test_entry_names_are_not_redacted():
    name = "Progressive Fingernail Blue Tinting Syndrome Of The Zentra Valley Type 2"
    curator = f"Families with {name.lower()} were reported; the {name.lower()} locus maps near the centromere."
    index = CuratorIndex([curator], names=[name])
    assert redact_text(name.upper(), index) == (name.upper(), Removed())          # a name alone stays
    text = f"Families with {name.lower()} were reported; the {name.lower()} locus maps near the centromere."
    out, removed = redact_text(text, index)
    # The passage has well over 60 characters outside the names: redacted, with the names kept.
    assert removed.spans == 1 and out.count(name.lower()) == 2 and "centromere" not in out


def test_count_and_sidecar(tmp_path):
    target = tmp_path / "out" / "report.md"
    removed = R.write_redacted(target, f"Intro. {PASSAGE_A}\n", [CURATOR_A])
    assert removed == Removed(1, len(PASSAGE_A))
    side = json.loads((tmp_path / "out" / R.SIDECAR).read_text())
    assert side["files"] == {"report.md": {"spans": 1, "chars": len(PASSAGE_A)}}
    assert "quorlax" not in (tmp_path / "out" / R.SIDECAR).read_text()       # counts only
    R.write_result_json(tmp_path / "out" / "r.json", {"x": PASSAGE_A}, [CURATOR_A])
    assert json.loads((tmp_path / "out" / "r.json").read_text()) == {"x": MARKER}
    R.record(tmp_path / "out", {"report.md": Removed()}, accumulate=True)     # nothing new: unchanged
    assert json.loads((tmp_path / "out" / R.SIDECAR).read_text())["total"] == {"spans": 2,
                                                                                "chars": 2 * len(PASSAGE_A)}


def test_export_redacts_drafts_but_not_the_run(tmp_path):
    from aiomim.export import export_run

    run = tmp_path / "runs" / "demo"
    entry = run / "100001"
    entry.mkdir(parents=True)
    gold = {"mim": "100001", "title": "DEMO DISORDER", "allelic_variants": [
        {"omim_id": "100002.0001", "name": "DEMO, X1Y", "paragraphs": [{"text": CURATOR_A, "pmids": ["1"]}]}]}
    (entry / "gold.json").write_text(json.dumps(gold))
    (entry / "seed.json").write_text(json.dumps({"mim": "100001", "title": "DEMO DISORDER"}))
    draft = {"mim": "100001", "sections": [{"paragraphs": [{"text": f"Our words. {PASSAGE_A}", "pmids": ["1"]}]}]}
    (entry / "entry.direct.json").write_text(json.dumps(draft, indent=2))
    (entry / "entry.direct.md").write_text(f"# Demo\n\n## Text\n\nOur words. {PASSAGE_A}\n")
    out = tmp_path / "results" / "demo"
    assert export_run(run, out) == 1
    exported = json.loads((out / "100001" / "entry.direct.json").read_text())
    assert exported["sections"][0]["paragraphs"][0]["text"] == f"Our words. {MARKER}"
    assert (out / "100001" / "entry.direct.md").read_text() == f"# Demo\n\n## Text\n\nOur words. {MARKER}\n"
    assert PASSAGE_A in (entry / "entry.direct.json").read_text()             # the run keeps the original
    side = json.loads((out / R.SIDECAR).read_text())
    assert side["files"] == {"100001/entry.direct.json": {"spans": 1, "chars": len(PASSAGE_A)},
                             "100001/entry.direct.md": {"spans": 1, "chars": len(PASSAGE_A)}}
    assert not (out / "100001" / "gold.json").exists()
    export_run(run, out)                                                      # re-export: same counts
    assert json.loads((out / R.SIDECAR).read_text()) == side


@pytest.mark.parametrize("text", ["", "short", "x" * 59])
def test_short_inputs_pass_through(text):
    assert redact_text(text, [CURATOR_A]) == (text, Removed())
