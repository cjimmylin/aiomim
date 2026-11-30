"""Remove passages identical to OMIM curator text from what is written to `results/` and other committed files.

Rule (project decision: "redact passages identical to omim"): every maximal passage of at least 60 characters
that is identical to a passage of the entry's curator text is replaced by `MARKER`. Only the copies written to
`results/` (and other committed files) are redacted; the drafts in `runs/` stay as generated and every score is
computed from them, so no score changes.

Comparison. Both texts are compared after the normalisation of `openai_study.validate.normalize`: every run of
whitespace (spaces, tabs, line breaks) becomes one space, leading and trailing whitespace is dropped, and each
character is lower-cased where that keeps it one character (case-insensitive). Nothing else is folded: punctuation,
hyphens, quotes and digits must agree exactly. The 60-character threshold is that of `largetier.text_windows` and
`validate.WINDOW`. A passage found in the normalised text is mapped back to the original characters it came from,
so the original's spacing, line breaks and case are kept outside the redacted passage.

Finding the passages. The curator texts are indexed by their 30-character pieces at positions 0, 30, 60, ...; any
shared passage of 59 or more characters contains one of them whole. Each hit is extended character by character in
both directions to the longest identical passage on that alignment, and kept when it is at least 60 characters
long. Kept passages that overlap or are separated only by whitespace and punctuation are merged into one span.

What is never touched:
  * structure: Markdown headings, horizontal rules, blank-line paragraph breaks, table-cell and TSV-cell
    boundaries are barriers a passage cannot cross, and heading lines are never redacted; in JSON only string
    values are redacted (keys never), each value on its own, so the file stays valid JSON;
  * citations and identifiers inside a span: author-year citations ("Name et al. (1999)", "(Name and Other,
    1999; ...)"), PubMed/PMID/PMC/DOI identifiers and LaTeX `\\cite{...}` keys are kept in place, and only the
    prose around them is replaced, one marker per stretch of prose;
  * anything shorter than 60 characters: a stretch is only removed as part of a passage of at least 60
    identical characters.

Redacting twice changes nothing: the marker does not occur in any curator text, so a redacted text has no
further identical passage.

Command line (no network, no model calls):

    python -m aiomim.redact results            redact every committed text file under results/ in place and
                                               write results/REDACTION.md (counts only)
    python -m aiomim.redact scan [PATH ...]    count, without changing anything, the passages identical to any
                                               available curator text in every tracked file that reads as text
                                               (default: the whole repository); exit status 1 if any
    python -m aiomim.redact paths PATH ...     redact committed text files under the given paths in place
                                               against every available curator text

Curator text comes from `runs/<run>/<mim>/gold.json` and the gold cache `data/gold/<mim>.json` (neither is
tracked): the allelic-variant paragraphs and names, a definition whose source is OMIM, and OMIM API text and
clinical synopsis where present. Entry titles and alternative titles are names the pipeline is given as input and
every file uses as an identifier (headings, index tables, the knowledge-graph disease column): they are exempt
(`REDACT_TITLES`), and a passage counts only if at least 60 of its characters lie outside them.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MARKER = "[passage identical to curator text removed]"
MIN_LEN = 60
SIDECAR = "redactions.json"
TEXT_SUFFIXES = (".md", ".json", ".tsv", ".txt")
RULE = ("Every maximal passage of at least 60 characters identical to a passage of the entry's OMIM curator text "
        "(whitespace runs collapsed to one space, case-insensitive) is replaced by "
        f"`{MARKER}`; overlapping and adjacent passages are merged; citations, PMIDs, Markdown "
        "headings, JSON keys and table/TSV cell boundaries are kept. Entry names (OMIM titles and alternative "
        "titles) are identifiers, not redacted: a passage counts only if 60 of its characters lie outside them.")

_WS = re.compile(r"\s")
_ALNUM = re.compile(r"[^\W_]")

# --------------------------------------------------------------------------- #
# Counts
# --------------------------------------------------------------------------- #


@dataclass
class Removed:
    """What a redaction removed: merged spans and the characters replaced by markers."""

    spans: int = 0
    chars: int = 0

    def __add__(self, other: "Removed") -> "Removed":
        return Removed(self.spans + other.spans, self.chars + other.chars)

    def __bool__(self) -> bool:
        return self.spans > 0

    def as_dict(self) -> dict[str, int]:
        return {"spans": self.spans, "chars": self.chars}


# --------------------------------------------------------------------------- #
# Normalisation with a position map
# --------------------------------------------------------------------------- #


def _lower1(c: str) -> str:
    lc = c.lower()
    return lc if len(lc) == 1 else c


def normalise(text: str) -> tuple[str, list[int]]:
    """`validate.normalize(text)` and, for each of its characters, the index of the original character.

    A collapsed whitespace run maps to its first character.
    """
    out: list[str] = []
    pos: list[int] = []
    space = True  # drops leading whitespace
    for i, c in enumerate(text):
        if _WS.match(c):
            if not space:
                out.append(" ")
                pos.append(i)
                space = True
        else:
            out.append(_lower1(c))
            pos.append(i)
            space = False
    if out and out[-1] == " ":
        out.pop()
        pos.pop()
    return "".join(out), pos


def normalised(text: str) -> str:
    return normalise(text)[0]


# --------------------------------------------------------------------------- #
# The index of curator texts
# --------------------------------------------------------------------------- #


NAME_KEY = 8  # names shorter than this are not looked for


class CuratorIndex:
    """Curator texts, normalised, indexed for finding every shared passage of at least `min_len` characters.

    `names` are entry names (titles): a shared passage counts only if at least `min_len` of its characters lie
    outside occurrences of a name, and the names inside a redacted passage are kept.
    """

    def __init__(self, texts: Iterable[str], min_len: int = MIN_LEN, names: Iterable[str] = ()):
        self.min_len = min_len
        self.names: dict[str, list[str]] = {}
        self.max_name = 0
        for name in names:
            nm = normalised(name or "")
            if len(nm) >= NAME_KEY and nm not in self.names.get(nm[:NAME_KEY], []):
                self.names.setdefault(nm[:NAME_KEY], []).append(nm)
                self.max_name = max(self.max_name, len(nm))
        self.k = max(1, min_len // 2)
        seen: set[str] = set()
        self.texts: list[str] = []
        for text in texts:
            t = normalised(text or "")
            if len(t) >= min_len and t not in seen:
                seen.add(t)
                self.texts.append(t)
        self.seeds: dict[str, list[tuple[int, int]]] = {}
        k = self.k
        for ti, t in enumerate(self.texts):
            for p in range(0, len(t) - k + 1, k):
                self.seeds.setdefault(t[p:p + k], []).append((ti, p))

    def __len__(self) -> int:
        return len(self.texts)

    @classmethod
    def union(cls, *indexes: "CuratorIndex") -> "CuratorIndex":
        """One index holding the texts and names of all of them (one pass finds passages spanning two sources)."""
        return cls([t for ix in indexes for t in ix.texts], min(ix.min_len for ix in indexes),
                   names=[n for ix in indexes for group in ix.names.values() for n in group])

    def find(self, t: str) -> list[tuple[int, int]]:
        """Merged spans [a, b) of the normalised text `t` that lie in a shared passage of `min_len`+ characters."""
        n, k = len(t), self.k
        if n < self.min_len or not self.seeds:
            return []
        seeds, texts = self.seeds, self.texts
        reach: dict[tuple[int, int], int] = {}
        found: list[tuple[int, int]] = []
        for i in range(n - k + 1):
            hits = seeds.get(t[i:i + k])
            if not hits:
                continue
            for ti, p in hits:
                if reach.get((ti, i - p), -1) >= i + k:
                    continue  # already inside a passage found on this alignment
                g = texts[ti]
                a, q = i, p
                while a > 0 and q > 0 and t[a - 1] == g[q - 1]:
                    a -= 1
                    q -= 1
                b, q = i + k, p + k
                while b < n and q < len(g) and t[b] == g[q]:
                    b += 1
                    q += 1
                reach[(ti, i - p)] = b
                while a < b and t[a] == " ":
                    a += 1
                while b > a and t[b - 1] == " ":
                    b -= 1
                if b - a >= self.min_len:
                    found.append((a, b))
        return _merge(found)

    def name_cover(self, t: str, a: int, b: int) -> list[tuple[int, int]]:
        """Occurrences of names in the normalised text `t` that overlap [a, b), clipped to it and merged."""
        if not self.names:
            return []
        out: list[tuple[int, int]] = []
        for i in range(max(0, a - self.max_name + 1), min(b, len(t) - NAME_KEY + 1)):
            for nm in self.names.get(t[i:i + NAME_KEY], ()):
                if i + len(nm) > a and t.startswith(nm, i):
                    out.append((max(a, i), min(b, i + len(nm))))
        return _merge(out)

    def passages(self, t: str) -> list[tuple[int, int, list[tuple[int, int]]]]:
        """`find`, without passages that have fewer than `min_len` characters outside names; with the names."""
        out = []
        for a, b in self.find(t):
            cover = self.name_cover(t, a, b)
            if (b - a) - sum(y - x for x, y in cover) >= self.min_len:
                out.append((a, b, cover))
        return out


def _merge(spans: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def as_index(curator: "CuratorIndex | Iterable[str]") -> CuratorIndex:
    return curator if isinstance(curator, CuratorIndex) else CuratorIndex(curator)


# --------------------------------------------------------------------------- #
# Structure: where a passage may lie, and what inside it is kept
# --------------------------------------------------------------------------- #

_HEADING = re.compile(r"^[ \t]{0,3}#{1,6}(?:[ \t]|$)")
_RULE_LINE = re.compile(r"^[ \t]*(?:[-*_][ \t]*){3,}$")
_TEX_BARRIER = re.compile(r"^[ \t]*(?:\\(?:(?:sub)*section|paragraph|chapter|caption|begin|end|item|label)\b|%)")
_PARTICLE = r"(?:(?:van|von|de|der|den|du|di|da|del|della|la|le|ten|ter|al|el|dos|das)[ \t]+)*"
_NAME = r"[A-Z][\w'’.\-]*"
_YEAR = r"(?:1[5-9]|20)\d\d[a-z]?"
PROTECTED = re.compile(
    r"\([^()\n]{0,400}?\b" + _YEAR + r"\)"                                    # (Name et al., 1999; Other, 2001)
    + r"|" + _PARTICLE + _NAME + r"(?:[ \t]+" + _PARTICLE + _NAME + r")*"
    + r"(?:[ \t]+et[ \t]+al\.?|[ \t]+and[ \t]+" + _PARTICLE + _NAME + r"(?:[ \t]+" + _NAME + r")*)?"
    + r"[ \t]*\((?:" + _YEAR + r"(?:[,;][ \t]*" + _YEAR + r")*)\)"            # Name et al. (1999)
    + r"|\[(?:PubMed|PMID|PMC|DOI|doi)[^\]\n]{0,200}\]"                       # [PubMed: 123]
    + r"|\b(?:PMID|PubMed|pmid)\b[:\s]{0,3}\d+"                               # PMID: 123
    + r"|\bPMC\d+|\bdoi:\s*\S+|\b10\.\d{4,9}/\S+"                             # PMC ids, DOIs
    + r"|\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{[^{}]*\}"                         # \cite{key}
    + r"|^[ \t]*(?:[-*+]|\d+[.)])[ \t]+",                                     # list markers
    re.MULTILINE,
)


def _segments(text: str, tex: bool = False) -> list[tuple[int, int]]:
    """Stretches of `text` a passage may lie in: paragraphs of non-structural lines, and table cells."""
    segs: list[tuple[int, int]] = []
    start: int | None = None
    end = 0
    pos = 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        lo, hi = pos, pos + len(body)
        pos += len(line)
        barrier = (not body.strip() or _HEADING.match(body) or _RULE_LINE.match(body)
                   or (tex and _TEX_BARRIER.match(body)))
        table = body.lstrip().startswith("|")
        if barrier or table:
            if start is not None:
                segs.append((start, end))
                start = None
            if table:
                cell = lo
                for m in re.finditer(r"(?<!\\)\|", body):
                    segs.append((cell, lo + m.start()))
                    cell = lo + m.end()
                segs.append((cell, hi))
            continue
        if start is None:
            start = lo
        end = hi
    if start is not None:
        segs.append((start, end))
    return [(a, b) for a, b in segs if b - a >= MIN_LEN]


def _protected(text: str) -> list[tuple[int, int]]:
    return [(m.start(), m.end()) for m in PROTECTED.finditer(text) if m.end() > m.start()]


def _find_original(text: str, index: CuratorIndex,
                   tex: bool = False) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    """Spans of the original `text` (structure respected) identical to curator text, not yet merged, and the
    entry names inside them (kept)."""
    out: list[tuple[int, int]] = []
    names: list[tuple[int, int]] = []
    for s, e in _segments(text, tex):
        norm, pos = normalise(text[s:e])
        for a, b, cover in index.passages(norm):
            while a < b and norm[a] == " ":
                a += 1
            while b > a and norm[b - 1] == " ":
                b -= 1
            if b > a:
                out.append((s + pos[a], s + pos[b - 1] + 1))
                names += [(s + pos[x], s + pos[y - 1] + 1) for x, y in cover]
    return out, names


def _merge_adjacent(text: str, spans: list[tuple[int, int]],
                    protected: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge spans that overlap or are separated only by whitespace and punctuation (no citation between)."""
    out: list[tuple[int, int]] = []
    for a, b in sorted(spans):
        if out:
            pa, pb = out[-1]
            gap = text[pb:a] if a > pb else ""
            if a <= pb or (not _ALNUM.search(gap) and "\n\n" not in gap
                           and not any(x < a and y > pb for x, y in protected)):
                out[-1] = (pa, max(pb, b))
                continue
        out.append((a, b))
    return out


def redact_text(text: str, curator: "CuratorIndex | Iterable[str]", *, tex: bool = False) -> tuple[str, Removed]:
    """`text` with every passage identical to curator text (60+ characters) replaced by `MARKER`.

    Returns the redacted text and what was removed (merged spans, characters replaced). Citations and
    identifiers inside a span stay; each stretch of prose around them becomes one marker.
    """
    if not text or len(text) < MIN_LEN:
        return text, Removed()
    index = as_index(curator)
    if not index.texts:
        return text, Removed()
    found, names = _find_original(text, index, tex)
    if not found:
        return text, Removed()
    prot = _merge(_protected(text) + names)
    spans = _merge_adjacent(text, found, prot)
    out: list[str] = []
    last = 0
    removed = Removed()
    for a, b in spans:
        out.append(text[last:a])
        # Cut the span at kept tokens; replace each stretch of prose between them.
        cuts = [(max(a, x), min(b, y)) for x, y in prot if x < b and y > a]
        pieces: list[tuple[int, int, bool]] = []
        cur = a
        for x, y in _merge(cuts):
            if x > cur:
                pieces.append((cur, x, False))
            pieces.append((x, y, True))
            cur = y
        if cur < b:
            pieces.append((cur, b, False))
        replaced = False
        for x, y, keep in pieces:
            piece = text[x:y]
            if keep or not _ALNUM.search(piece):
                out.append(piece)
                continue
            core = piece.strip()
            lead = piece[:len(piece) - len(piece.lstrip())]
            trail = piece[len(piece.rstrip()):]
            out.append(lead + MARKER + trail)
            removed.chars += len(core)
            replaced = True
        if replaced:
            removed.spans += 1
        last = b
    out.append(text[last:])
    return "".join(out), removed


# --------------------------------------------------------------------------- #
# File formats
# --------------------------------------------------------------------------- #


def redact_obj(node: Any, curator: "CuratorIndex | Iterable[str]") -> tuple[Any, Removed]:
    """A JSON-like value with every string value redacted (keys untouched)."""
    index = as_index(curator)
    total = Removed()

    def walk(x: Any) -> Any:
        nonlocal total
        if isinstance(x, str):
            new, r = redact_text(x, index)
            total += r
            return new
        if isinstance(x, list):
            return [walk(v) for v in x]
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        return x

    return walk(node), total


_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"', re.DOTALL)


def redact_json_text(raw: str, curator: "CuratorIndex | Iterable[str]") -> tuple[str, Removed]:
    """Redact the string values of a JSON document in place, keeping all other bytes as they were.

    A file that is not valid JSON to begin with is redacted as plain text.
    """
    index = as_index(curator)
    try:
        json.loads(raw)
    except ValueError:
        return redact_text(raw, index)  # not valid JSON to begin with (e.g. a truncated file): plain text
    ascii_only = raw.isascii()
    out: list[str] = []
    last = 0
    total = Removed()
    for m in _JSON_STRING.finditer(raw):
        j = m.end()
        while j < len(raw) and raw[j] in " \t\r\n":
            j += 1
        if j < len(raw) and raw[j] == ":":
            continue  # a key
        value = json.loads(m.group(0))
        if len(value) < MIN_LEN:
            continue
        new, r = redact_text(value, index)
        if not r:
            continue
        total += r
        out.append(raw[last:m.start()])
        out.append(json.dumps(new, ensure_ascii=ascii_only))
        last = m.end()
    if not total:
        return raw, total
    out.append(raw[last:])
    result = "".join(out)
    json.loads(result)
    return result, total


def redact_tsv(text: str, curator: "CuratorIndex | Iterable[str]") -> tuple[str, Removed]:
    """Redact each TSV cell on its own; tabs and line breaks stay where they are."""
    index = as_index(curator)
    total = Removed()
    lines = text.split("\n")
    for li, line in enumerate(lines):
        if len(line) < MIN_LEN:
            continue
        cells = line.split("\t")
        for ci, cell in enumerate(cells):
            new, r = redact_text(cell, index)
            if r:
                cells[ci] = new
                total += r
        lines[li] = "\t".join(cells)
    return ("\n".join(lines), total) if total else (text, total)


def redact_content(text: str, suffix: str, curator: "CuratorIndex | Iterable[str]") -> tuple[str, Removed]:
    """Redact a file's text according to its type (.json, .tsv, .tex; anything else as Markdown/prose)."""
    index = as_index(curator)
    suffix = suffix.lower()
    if suffix == ".json":
        return redact_json_text(text, index)
    if suffix == ".tsv":
        return redact_tsv(text, index)
    return redact_text(text, index, tex=suffix == ".tex")


def count_content(text: str, suffix: str, curator: "CuratorIndex | Iterable[str]") -> Removed:
    """What `redact_content` would remove, without changing anything."""
    return redact_content(text, suffix, curator)[1]


# --------------------------------------------------------------------------- #
# Sidecar: per-file counts (never the removed text)
# --------------------------------------------------------------------------- #


def _read_sidecar(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("files"), dict):
            return data
    except (OSError, ValueError):
        pass
    return {"rule": RULE, "marker": MARKER, "files": {}}


def record(sidecar_dir: Path, counts: dict[str, Removed], *, accumulate: bool) -> None:
    """Write per-file counts to `<sidecar_dir>/redactions.json` (keys: paths relative to that directory).

    `accumulate` adds to what is recorded (an in-place pass over files redacted before); otherwise the counts
    replace what is recorded for those files (a fresh export). Files with nothing removed are left out.
    """
    path = Path(sidecar_dir) / SIDECAR
    data = _read_sidecar(path)
    files: dict[str, Any] = data["files"]
    changed = False
    for name, r in counts.items():
        old = files.get(name)
        if accumulate:
            if not r:
                continue
            base = Removed(**old) if old else Removed()
            files[name] = (base + r).as_dict()
            changed = True
        elif r:
            if old != r.as_dict():
                files[name] = r.as_dict()
                changed = True
        elif old is not None:
            del files[name]
            changed = True
    if not changed and path.exists():
        return
    if not files and not path.exists():
        return
    data["rule"], data["marker"] = RULE, MARKER
    data["files"] = dict(sorted(files.items()))
    data["total"] = sum((Removed(**v) for v in files.values()), Removed()).as_dict()
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")


def write_redacted(path: Path, text: str, curator: "CuratorIndex | Iterable[str] | None" = None,
                   sidecar_dir: Path | None = None) -> Removed:
    """Write `text` to `path` with passages identical to curator text redacted; record the count.

    Without `curator`, every curator text available locally is used (`all_curator_index`). The count goes to
    `redactions.json` in `sidecar_dir` (default: the file's directory).
    """
    path = Path(path)
    index = all_curator_index() if curator is None else as_index(curator)
    new, removed = redact_content(text, path.suffix, index)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new, encoding="utf-8")
    side = Path(sidecar_dir) if sidecar_dir else path.parent
    record(side, {str(path.resolve().relative_to(side.resolve())): removed}, accumulate=False)
    return removed


def write_result_json(path: Path, data: Any, curator: "CuratorIndex | Iterable[str] | None" = None,
                      **dump: Any) -> Removed:
    """`write_redacted` for a JSON result (default layout: indent 2, non-ASCII kept). `data` is not changed."""
    kw = {"indent": 2, "ensure_ascii": False, "default": str, **dump}
    return write_redacted(path, json.dumps(data, **kw), curator)


# --------------------------------------------------------------------------- #
# Curator texts available locally
# --------------------------------------------------------------------------- #


# Entry titles and alternative titles are the entry's name: the pipeline is given them as input (seed.json) and
# every file uses them as an identifier (headings, tables, index columns). They are not redacted unless asked for.
REDACT_TITLES = False


def curator_texts(gold: dict[str, Any], titles: bool | None = None) -> list[str]:
    """The OMIM-curator-written texts of one gold record (a `gold.json` as a dict).

    Allelic-variant paragraphs and names, a definition whose source is OMIM, OMIM API text and clinical synopsis;
    with `titles` (default `REDACT_TITLES`) also the entry title and alternative titles.
    """
    out: list[str] = []
    for av in gold.get("allelic_variants") or []:
        out.append(av.get("name") or "")
        for p in av.get("paragraphs") or []:
            out.append(p.get("text") or "")
    if REDACT_TITLES if titles is None else titles:
        out.append(gold.get("title") or "")
        out += list(gold.get("alt_titles") or [])
    if "omim" in str(gold.get("definition_source") or "").lower():
        out.append(gold.get("definition") or "")
    for block in ("omim_text", "omim_clinical_synopsis"):
        for text in (gold.get(block) or {}).values():
            out.append(text or "")
    return [t for t in out if t]


def _project_root() -> Path:
    here = Path.cwd()
    for p in (here, *here.parents):
        if (p / "pyproject.toml").exists() and (p / "src" / "aiomim").exists():
            return p
    return here


def _load(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _dirs(root: Path | None) -> tuple[Path, Path]:
    """(runs directory, data directory): `root`/runs and `root`/data, or the configured ones (AIOMIM_RUNS/HOME)."""
    if root is not None:
        return Path(root).resolve() / "runs", Path(root).resolve() / "data"
    from .config import get_settings

    s = get_settings()
    return Path(s.runs).resolve(), Path(s.home).resolve()


def gold_files(root: Path | None = None) -> list[Path]:
    """Every local gold record: runs/*/*/gold.json and the gold cache data/gold/*.json."""
    runs, home = _dirs(root)
    return sorted(runs.glob("*/*/gold.json")) + sorted((home / "gold").glob("*.json"))


def entry_gold(root: Path, run: str, mim: str) -> Path | None:
    """The gold record of an entry: the run's own, else another run's, else the gold cache."""
    runs, home = _dirs(root)
    for p in (runs / run / mim / "gold.json", *sorted(runs.glob(f"*/{mim}/gold.json")), home / "gold" / f"{mim}.json"):
        if p.exists():
            return p
    return None


_ALL: dict[tuple[str, str], CuratorIndex] = {}
_NAMES: dict[tuple[str, str], list[str]] = {}


def all_names(root: Path | None = None) -> list[str]:
    """Every entry title and alternative title in the local gold records (empty when titles are redacted)."""
    if REDACT_TITLES:
        return []
    key = tuple(map(str, _dirs(root)))
    if key not in _NAMES:
        names: set[str] = set()
        for p in gold_files(root):
            gold = _load(p) or {}
            names.update(n for n in [gold.get("title") or "", *(gold.get("alt_titles") or [])] if n)
        _NAMES[key] = sorted(names)
    return _NAMES[key]


def entry_index(gold: dict[str, Any], root: Path | None = None) -> CuratorIndex:
    """One entry's curator texts, with every local entry name exempt (see `CuratorIndex`)."""
    names = [] if REDACT_TITLES else [gold.get("title") or "", *(gold.get("alt_titles") or []), *all_names(root)]
    return CuratorIndex(curator_texts(gold), names=names)


def run_curator_index(run_dir: Path, root: Path | None = None) -> CuratorIndex:
    """Curator texts of every entry of a run directory (runs/<run>), with every entry name exempt."""
    texts: list[str] = []
    names: list[str] = [] if REDACT_TITLES else list(all_names(root))
    for p in sorted(Path(run_dir).glob("*/gold.json")):
        gold = _load(p)
        if gold:
            texts += curator_texts(gold)
            if not REDACT_TITLES:
                names += [gold.get("title") or "", *(gold.get("alt_titles") or [])]
    return CuratorIndex(texts, names=names)


def all_curator_index(root: Path | None = None) -> CuratorIndex:
    """Every curator text available locally (all runs' gold.json and the gold cache), built once per process.

    `root` is the project folder (its runs/ and data/); without it, the configured AIOMIM_RUNS and AIOMIM_HOME.
    """
    key = tuple(map(str, _dirs(root)))
    if key not in _ALL:
        texts: list[str] = []
        for p in gold_files(root):
            gold = _load(p)
            if gold:
                texts += curator_texts(gold)
        _ALL[key] = CuratorIndex(texts, names=all_names(root))
    return _ALL[key]


# --------------------------------------------------------------------------- #
# Committed files
# --------------------------------------------------------------------------- #

_ENTRY_DIR = re.compile(r"^\d{6}$")


def committed_text_files(root: Path, paths: Iterable[str] = (), suffixes=TEXT_SUFFIXES) -> list[str]:
    """Tracked files (relative paths) with a text suffix, under `paths` (default: the whole repository).

    `suffixes=None`: every tracked file that reads as UTF-8 text, whatever its suffix.
    """
    res = subprocess.run(["git", "ls-files", "-z", "--", *paths], cwd=root, capture_output=True, text=True,
                         check=True)
    files = [f for f in res.stdout.split("\0") if f and (root / f).is_file()]
    if suffixes is not None:
        return sorted(f for f in files if Path(f).suffix.lower() in suffixes)
    out = []
    for f in files:
        try:
            data = (root / f).read_bytes()
            if b"\0" not in data:
                data.decode("utf-8")
                out.append(f)
        except (OSError, UnicodeDecodeError):
            pass
    return sorted(out)


def _results_run_and_entry(rel: str) -> tuple[str, str | None]:
    parts = rel.split("/")
    run = parts[1] if len(parts) > 2 else ""
    entry = next((p for p in parts[2:-1] if _ENTRY_DIR.match(p)), None)
    return run, entry


@dataclass
class RunTally:
    scanned: int = 0
    changed: int = 0
    removed: Removed = field(default_factory=Removed)
    cross_entry: Removed = field(default_factory=Removed)
    by_kind: dict[str, Removed] = field(default_factory=dict)
    no_gold: list[str] = field(default_factory=list)
    run_level: list[str] = field(default_factory=list)


def redact_results(root: Path | None = None, results: str = "results", write: bool = True) -> dict[str, RunTally]:
    """Redact every committed text file under `results/` in place; return per-run tallies.

    Every file is redacted in one pass against every curator text available (all runs' gold.json and the gold
    cache), which includes each entry's own: a passage may also repeat another entry's text, or the same entry's
    text as another retrieval of its gold record holds it. For a file in an entry folder (results/<run>/<mim>/...)
    the tally notes how much more that removes than the entry's own curator text alone would. Entry files whose
    entry has no local gold record, and files with no entry (run-level reports), are listed.
    """
    root = Path(root or _project_root()).resolve()
    everything = all_curator_index(root)
    entry_cache: dict[str, CuratorIndex] = {}
    tallies: dict[str, RunTally] = {}
    by_dir: dict[Path, dict[str, Removed]] = {}
    for rel in committed_text_files(root, [results]):
        if Path(rel).name == SIDECAR or rel == f"{results}/REDACTION.md":
            continue
        run, mim = _results_run_and_entry(rel)
        tally = tallies.setdefault(run or "(top level)", RunTally())
        tally.scanned += 1
        path = root / rel
        text = path.read_text(encoding="utf-8")
        suffix = path.suffix
        own = Removed()
        if mim:
            gp = entry_gold(root, run, mim)
            if gp is not None:
                if gp not in entry_cache:
                    entry_cache.clear()
                    entry_cache[gp] = entry_index(_load(gp) or {}, root)
                own = count_content(text, suffix, entry_cache[gp])
            else:
                tally.no_gold.append(rel)
        else:
            tally.run_level.append(str(Path(rel).relative_to(Path(results) / run)) if run else rel)
        text, removed = redact_content(text, suffix, everything)
        if mim and removed:
            tally.cross_entry += Removed(max(0, removed.spans - own.spans), max(0, removed.chars - own.chars))
        if removed:
            tally.changed += 1
            tally.removed += removed
            kind = file_kind(rel)
            tally.by_kind[kind] = tally.by_kind.get(kind, Removed()) + removed
            if write:
                path.write_text(text, encoding="utf-8")
        run_dir = root / results / run if run else root / results
        by_dir.setdefault(run_dir, {})[str(path.relative_to(run_dir))] = removed
    if write:
        for d, counts in by_dir.items():
            record(d, counts, accumulate=True)
    return tallies


def redact_paths(root: Path, paths: Iterable[str], write: bool = True,
                 suffixes: tuple[str, ...] | None = TEXT_SUFFIXES + (".tex",)) -> dict[str, Removed]:
    """Redact (or with write=False only count) committed text files under `paths` against every curator text."""
    root = Path(root).resolve()
    index = all_curator_index(root)
    out: dict[str, Removed] = {}
    for rel in committed_text_files(root, list(paths), suffixes):
        path = root / rel
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        new, removed = redact_content(text, path.suffix, index)
        if removed:
            out[rel] = removed
            if write:
                path.write_text(new, encoding="utf-8")
    return out


_KIND = re.compile(r"^(entry|eval|knowledge_graph|gaps|editorial|usage|judge_[^.]+)\.[^.]+\.")


def file_kind(rel: str) -> str:
    """A file's kind for the tallies: its name with the strategy left out (entry.<strategy>.md)."""
    name = Path(rel).name
    return _KIND.sub(r"\1.<strategy>.", name)


def report_markdown(tallies: dict[str, RunTally], command: str, date: str) -> str:
    total = RunTally()
    for t in tallies.values():
        total.scanned += t.scanned
        total.changed += t.changed
        total.removed += t.removed
        total.cross_entry += t.cross_entry
        for k, r in t.by_kind.items():
            total.by_kind[k] = total.by_kind.get(k, Removed()) + r
    lines = [
        "# Redaction of passages identical to OMIM curator text", "",
        f"Command: `{command}` (no network, no model calls). Date: {date}.", "",
        f"Rule: {RULE}", "",
        "Matching: every file is compared, in one pass, with every curator text available locally: all runs' "
        "`runs/<run>/<mim>/gold.json` and the gold cache `data/gold/` (allelic-variant paragraphs and names, "
        "an OMIM-sourced definition, OMIM text and clinical synopsis where present). That includes each entry's "
        "own curator text, other entries' paragraphs and other retrievals of the same entry's record; the last "
        "column counts what this removes beyond the entry's own `gold.json` alone. Matching is case-insensitive "
        "with whitespace runs collapsed. The text removed is whatever is identical, whoever wrote it first: "
        "drafts, the audit's evidence quotes, extracted findings and paper abstracts (`papers.json`) where OMIM's wording repeats a "
        "paper's. JSON files stay valid: only string values are changed. Scores are unaffected: they were "
        "computed from the unredacted files in `runs/`, which are not tracked.", "",
        "Counts only; the removed text is not recorded anywhere. Per-file counts: `<run>/redactions.json`. "
        "Characters removed excludes citations kept inside a span.", "",
        "| Run | Files scanned | Files changed | Spans removed | Characters removed | "
        "beyond the entry's own gold.json |",
        "|---|---|---|---|---|---|",
    ]
    for run in sorted(tallies):
        t = tallies[run]
        lines.append(f"| {run} | {t.scanned} | {t.changed} | {t.removed.spans} | {t.removed.chars} | "
                     f"{t.cross_entry.spans} spans, {t.cross_entry.chars} chars |")
    lines.append(f"| **all** | {total.scanned} | {total.changed} | {total.removed.spans} | {total.removed.chars} | "
                 f"{total.cross_entry.spans} spans, {total.cross_entry.chars} chars |")
    lines += ["", "## By kind of file (all runs)", "", "| File | Spans removed | Characters removed |",
              "|---|---|---|"]
    for k, r in sorted(total.by_kind.items(), key=lambda kv: -kv[1].chars):
        lines.append(f"| `{k}` | {r.spans} | {r.chars} |")
    no_gold = [f for t in tallies.values() for f in t.no_gold]
    lines += ["", "## Entry files without a local gold record", ""]
    if no_gold:
        lines += ["Compared with every curator text available:", ""] + [f"- `{f}`" for f in no_gold]
    else:
        lines.append("None: every entry folder's entry has a local `gold.json`.")
    lines += ["", "## Files with no entry (compared with every curator text available)", ""]
    for run in sorted(tallies):
        if tallies[run].run_level:
            lines.append(f"- {run}: " + ", ".join(f"`{f}`" for f in tallies[run].run_level))
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aiomim.redact", description=__doc__.split("\n\n")[0])
    parser.add_argument("cmd", choices=("results", "scan", "paths"))
    parser.add_argument("paths", nargs="*")
    parser.add_argument("--date", default=None, help="date written to REDACTION.md (default: today)")
    args = parser.parse_args(argv)
    root = _project_root()
    if args.cmd == "results":
        tallies = redact_results(root)
        date = args.date or _dt.date.today().isoformat()
        md = report_markdown(tallies, "PYTHONPATH=src python -m aiomim.redact results", date)
        out = root / "results" / "REDACTION.md"
        old = out.read_text(encoding="utf-8") if out.exists() else None
        if any(t.changed for t in tallies.values()) or old is None:
            out.write_text(md, encoding="utf-8")
        for run in sorted(tallies):
            t = tallies[run]
            print(f"{run}\tscanned {t.scanned}\tchanged {t.changed}\tspans {t.removed.spans}\t"
                  f"chars {t.removed.chars}\tno-gold {len(t.no_gold)}")
        return 0
    if args.cmd == "scan":
        # Every tracked file that reads as text (any suffix), against every curator text available.
        found = redact_paths(root, args.paths, write=False, suffixes=None)
        for rel, r in sorted(found.items()):
            print(f"{rel}\tspans {r.spans}\tchars {r.chars}")
        total = sum(found.values(), Removed())
        n = len(committed_text_files(root, args.paths, None))
        print(f"scanned {n} committed text files; {len(found)} with passages identical to curator text; "
              f"spans {total.spans}, chars {total.chars}")
        return 1 if found else 0
    found = redact_paths(root, args.paths, write=True)
    for rel, r in sorted(found.items()):
        print(f"{rel}\tspans {r.spans}\tchars {r.chars}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
