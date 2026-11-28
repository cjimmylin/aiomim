"""The working tree against the registered tag (PROTOCOL.md, section 10), and the deviations log.

`differences` compares every file under `src/aiomim/` and `studies/confirmatory/` with the tree of the tag
`confirmatory-protocol-v1`:

* a tracked file changed, added or deleted since the tag (`git diff --name-only <tag> -- <paths>`: the tag's tree
  against the working tree, staged or not);
* an untracked file that git does not ignore (`git ls-files --others --exclude-standard`), and any untracked `.py`
  file under `src/aiomim/` even where an ignore rule covers it; `__pycache__` never counts.

The one file under them written after the tag, `studies/confirmatory/frozen_hashes.tsv` (by freeze), is allowed to
differ; the run requires it committed (`check_committed`) and checks it against the frozen records. `check` refuses on
any other difference, or when the tag is missing. The draw, the freeze and the run use it.

Deviations (`results/confirmatory/deviations.md`) are appended as `## Deviation <n>: <kind> (<time>)` sections; the
analysis lists every level-2 section of the file, these and any written by hand.
"""

from __future__ import annotations

import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from . import CODE_DIR, DEVIATIONS_FILE, GUARDED, TAG, WRITTEN_AFTER_TAG

_lock = threading.Lock()


class Refused(RuntimeError):
    """The registered protocol is not in place, or the working tree differs from it: the step does not start."""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, timeout=120)


def tag_commit(root: Path, tag: str = TAG) -> str | None:
    """The tag's commit, or None when the tag does not exist; `Refused` when git cannot be used."""
    try:
        found = _git(Path(root), "rev-parse", "-q", "--verify", f"refs/tags/{tag}^{{commit}}")
    except (OSError, subprocess.SubprocessError) as exc:
        raise Refused(f"git is not usable here ({exc}); the tag {tag} cannot be checked") from exc
    commit = found.stdout.strip()
    return commit if found.returncode == 0 and commit else None


def differences(root: Path, tag: str = TAG) -> dict[str, Any]:
    """Every file under the guarded paths that differs from the tag, and those allowed to (written after it)."""
    root = Path(root)
    commit = tag_commit(root, tag)
    if commit is None:
        raise Refused(f"the tag {tag} is missing: register the protocol (commit and tag) first")
    changed = _git(root, "diff", "--name-only", commit, "--", *GUARDED)
    if changed.returncode != 0:
        raise Refused(f"git diff against {tag} failed: {changed.stderr.strip()[:300]}")
    untracked = _git(root, "ls-files", "--others", "--exclude-standard", "--", *GUARDED)
    ignored_py = _git(root, "ls-files", "--others", "--", CODE_DIR)
    files = set(changed.stdout.split()) | set(untracked.stdout.split())
    files |= {f for f in ignored_py.stdout.split() if f.endswith(".py")}
    files = {f for f in files if "__pycache__" not in Path(f).parts}
    allowed = sorted(f for f in files if f in WRITTEN_AFTER_TAG)
    return {"tag": tag, "commit": commit, "guarded": list(GUARDED), "differ": sorted(files - set(allowed)),
            "allowed": allowed, "untracked": sorted(set(untracked.stdout.split()) - set(allowed))}


def check(root: Path, tag: str = TAG) -> dict[str, Any]:
    """`differences`, refusing on any difference that is not allowed."""
    d = differences(root, tag)
    if d["differ"]:
        raise Refused(f"the working tree differs from {tag} under {', '.join(GUARDED)}: {', '.join(d['differ'][:20])}"
                      + (f" and {len(d['differ']) - 20} more" if len(d["differ"]) > 20 else ""))
    return d


def check_committed(root: Path, path: str) -> str:
    """`path` committed: present at HEAD, the working copy equal to it, nothing staged. Returns HEAD's commit."""
    root = Path(root)
    head = _git(root, "rev-parse", "-q", "--verify", "HEAD^{commit}").stdout.strip()
    if not head:
        raise Refused(f"no commit at HEAD: {path} must be committed")
    if _git(root, "cat-file", "-e", f"HEAD:{path}").returncode != 0:
        raise Refused(f"{path} is not committed: commit it before the run (section 10)")
    if _git(root, "diff", "--quiet", "HEAD", "--", path).returncode != 0 \
            or _git(root, "diff", "--quiet", "--cached", "--", path).returncode != 0:
        raise Refused(f"{path} has uncommitted changes: it must equal the version at HEAD")
    return head


def diff_stat(root: Path, tag: str = TAG) -> str:
    out = _git(Path(root), "diff", "--stat", tag, "--", *GUARDED)
    return out.stdout.rstrip() or "(no change to tracked files)"


def log_deviation(root: Path, kind: str, body: str) -> int:
    """Append one deviation to results/confirmatory/deviations.md; returns its number."""
    path = Path(root) / DEVIATIONS_FILE
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text(encoding="utf-8") if path.exists() else (
            "# Study C: deviations from the registered protocol\n\n"
            "Each section is one deviation (studies/confirmatory/PROTOCOL.md, tag confirmatory-protocol-v1). "
            "Sections headed \"Deviation n\" are written by `python -m aiomim.confirm`; others by hand.\n")
        n = len(re.findall(r"^## Deviation \d+", text, re.M)) + 1
        text = text.rstrip("\n") + f"\n\n## Deviation {n}: {kind} ({time.strftime('%Y-%m-%dT%H:%M:%S')})\n\n" \
            + body.rstrip() + "\n"
        path.write_text(text, encoding="utf-8")
    return n


def read_deviations(root: Path) -> list[dict[str, str]]:
    """Every level-2 section of deviations.md: its heading and its first line of text."""
    path = Path(root) / DEVIATIONS_FILE
    if not path.exists():
        return []
    out: list[dict[str, str]] = []
    for block in re.split(r"^(?=## )", path.read_text(encoding="utf-8"), flags=re.M):
        if not block.startswith("## "):
            continue
        lines = block.splitlines()
        first = next((x.strip() for x in lines[1:] if x.strip() and not x.startswith("```")), "")
        out.append({"heading": lines[0][3:].strip(), "first_line": first[:300]})
    return out


def run_deviation(root: Path, reason: str, command: str) -> int:
    """The deviation a run started with `--deviation` records: the reason, the time, and the difference from the tag
    (`git diff --stat confirmatory-protocol-v1 -- src/aiomim studies/confirmatory`, and untracked files)."""
    d = differences(root)
    body = [f"Reason: {reason.strip()}", "", f"Command: `{command}`", "",
            f"Difference from {TAG} (commit {d['commit']}), `git diff --stat {TAG} -- {' '.join(GUARDED)}`:", "",
            "```", diff_stat(root), "```"]
    if d["untracked"]:
        body += ["", "Untracked files under the guarded paths: " + ", ".join(d["untracked"])]
    if not d["differ"]:
        body += ["", "No file under the guarded paths differs from the tag (other than those written after it)."]
    return log_deviation(root, "run started with --deviation", "\n".join(body))
