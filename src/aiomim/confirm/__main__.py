"""python -m aiomim.confirm <command>: see `aiomim.confirm`."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aiomim.confirm",
                                     description="Study C, the confirmatory rerun (studies/confirmatory/PROTOCOL.md).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("exclusions", help="write studies/confirmatory/excluded_mims.txt and print its SHA-256")
    sub.add_parser("hashes", help="write studies/confirmatory/prompt_hashes.tsv")
    sub.add_parser("draw", help="draw the entries (refused unless the tag matches) -> evalsets/confirmatory100.tsv")
    p = sub.add_parser("freeze", help="build the references and freeze fact lists, judgements and subsets")
    p.add_argument("--entries", default="", help="comma-separated MIM numbers (default: every drawn entry)")
    p.add_argument("--jobs", type=int, default=1)
    p = sub.add_parser("run", help="generate, audit (no repair) and score the arms; resumable; stops at the cap")
    p.add_argument("--entries", default="")
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--deviation", default=None, metavar="REASON",
                   help="start although src/aiomim/ or studies/confirmatory/ differs from the tag; the reason and "
                        "the difference are appended to results/confirmatory/deviations.md")
    sub.add_parser("status", help="completion counts and the ledger")
    p = sub.add_parser("analyse", help="sections 6-8 -> results/confirmatory/confirmatory.{md,json}")
    p.add_argument("--out", default=None)
    p.add_argument("--allow-unfinished", action="store_true",
                   help="analyse a run that is unfinished below the cap (a deviation, recorded in the output)")
    sub.add_parser("fill-protocol", help="before the tag only: regenerate the exclusion list and the prompt hashes "
                                         "and write their values into PROTOCOL.md section 11")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    root = Path.cwd()
    mims = [m.strip() for m in getattr(args, "entries", "").split(",") if m.strip()] or None

    if args.cmd == "exclusions":
        from .exclusions import write
        r = write(root)
        print(f"{r['path']}: {r['n']} MIM numbers ({r['evalset_rows']} in evaluation-set data rows, "
              f"{r['shortlist_only']} more in the round-2 shortlist, {r['run_folders_only']} more as run folders)")
        print(f"SHA-256 {r['sha256']}")
    elif args.cmd == "hashes":
        from .hashes import write
        r = write(root)
        print(f"{r['path']}: {r['rows']} rows; Claude Code CLI {r['cli_version']}; SHA-256 {r['sha256']}")
    elif args.cmd == "draw":
        from .draw import DrawRefused, draw
        try:
            r = draw(root)
        except DrawRefused as exc:
            print(f"draw refused: {exc}", file=sys.stderr)
            return 2
        print(f"{len(r['selected'])} entries drawn; {r['walked_full_check']} checked; {r['seconds']} s")
    elif args.cmd == "freeze":
        from .guard import Refused
        from .runner import freeze
        try:
            r = freeze(root, mims, jobs=args.jobs)
        except Refused as exc:
            print(f"freeze refused: {exc}", file=sys.stderr)
            return 2
        print(json.dumps({k: v for k, v in r.items() if k != "done"}, indent=1))
        print(f"frozen: {len(r['done'])}; failed: {len(r['failed'])}; not frozen: {len(r['not_frozen'])}")
    elif args.cmd == "run":
        from .guard import Refused
        from .runner import run
        try:
            r = run(root, mims, jobs=args.jobs, limit=args.limit, deviation=args.deviation,
                    command="python -m aiomim.confirm " + " ".join(argv if argv is not None else sys.argv[1:]))
        except Refused as exc:
            print(f"run refused: {exc}", file=sys.stderr)
            return 2
        print(json.dumps({k: v for k, v in r.items() if k != "results"}, indent=1))
    elif args.cmd == "fill-protocol":
        from .guard import Refused
        from .register import fill
        try:
            r = fill(root)
        except Refused as exc:
            print(f"fill-protocol refused: {exc}", file=sys.stderr)
            return 2
        for key, value in r["values"].items():
            print(f"{key}: {value}")
    elif args.cmd == "status":
        from .runner import status
        print(json.dumps(status(root), indent=1))
    elif args.cmd == "analyse":
        from .analysis import report
        r = report(root, Path(args.out) if args.out else None, allow_unfinished=args.allow_unfinished)
        for h in r["hypotheses"]:
            print(h["id"], h["result"], (h.get("robustness") or {}).get("label", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
