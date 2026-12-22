#!/usr/bin/env python3
"""Regenerate the repository from TrueInterview's public catalog.

    python3 scripts/sync.py                         # read the live API, write what changed
    python3 scripts/sync.py --check                 # exit 1 if anything WOULD change
    python3 scripts/sync.py --snapshot-out s.json   # also save what was read
    python3 scripts/sync.py --catalog-file s.json   # render from a saved read, no network

The whole repository is rendered in memory first. If any page is over its byte
budget or any relative link points at a file that would not exist, NOTHING is
written and the run fails: a scheduled job that quietly published a truncated
or broken README unattended is the failure this script exists to prevent.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import api  # noqa: E402
import build  # noqa: E402
import model  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

#: Every directory the sync owns. A file in one of these that the render did not
#: produce is an orphan (a company that lost its last OA question, a list that
#: needs one page fewer) and is deleted. Nothing outside them is ever touched.
GENERATED_DIRS = ("companies", "data", "formats", "levels", "platforms", "questions")
GENERATED_FILES = ("README.md",)

#: Hand-written files a generated page may link to.
STATIC_FILES = ("CONTRIBUTING.md", "LICENSE")

LINK = re.compile(r"\]\(([^)\s]+)\)|^\[[a-z]\]:\s*(\S+)", re.MULTILINE)


def broken_links(files: dict[str, str]) -> list[str]:
    """Relative links that would not resolve once ``files`` are written."""
    present = set(files) | set(STATIC_FILES)
    problems = []
    for path, text in files.items():
        if not path.endswith(".md"):
            continue
        base = posixpath.dirname(path)
        for match in LINK.finditer(text):
            target = match.group(1) or match.group(2)
            if re.match(r"^[a-z]+:", target) or target.startswith("#"):
                continue
            resolved = posixpath.normpath(posixpath.join(base, target.split("#", 1)[0]))
            if resolved not in present:
                problems.append(f"{path} → {target}")
    return problems


def read_text(path: Path) -> str:
    """The file's text with its line endings as stored, so a CRLF checkout is
    seen as different from the LF render instead of silently matching it."""
    with path.open(encoding="utf-8", newline="") as handle:
        return handle.read()


def write_text(path: Path, text: str) -> None:
    """Write LF on every platform: the committed bytes must not depend on the
    machine that ran the sync."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def prune_empty_dirs() -> None:
    """Remove folders the sync emptied (a company that lost its last OA
    question), inside the generated directories only."""
    for directory in GENERATED_DIRS:
        folder = ROOT / directory
        if not folder.exists():
            continue
        for sub in sorted((p for p in folder.rglob("*") if p.is_dir()), reverse=True):
            if not any(sub.iterdir()):
                sub.rmdir()


def plan(files: dict[str, str]) -> tuple[dict[str, str], list[Path]]:
    """``(to_write, to_delete)`` against what is on disk."""
    writes = {}
    for path, text in files.items():
        target = ROOT / path
        if not target.exists() or read_text(target) != text:
            writes[path] = text
    deletes = []
    for directory in GENERATED_DIRS:
        folder = ROOT / directory
        if not folder.exists():
            continue
        for file in sorted(folder.rglob("*")):
            if file.is_file() and file.relative_to(ROOT).as_posix() not in files:
                deletes.append(file)
    return writes, deletes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default=os.environ.get("TRUEINTERVIEW_BASE_URL", api.DEFAULT_BASE_URL))
    parser.add_argument("--catalog-file", help="render from a saved snapshot instead of the API")
    parser.add_argument("--snapshot-out", help="save the snapshot that was read")
    parser.add_argument("--today", help="YYYY-MM-DD; defaults to today in UTC")
    parser.add_argument("--check", action="store_true", help="write nothing; exit 1 if anything would change")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    try:
        if args.catalog_file:
            snapshot = json.loads(Path(args.catalog_file).read_text(encoding="utf-8"))
            api.check_questions(snapshot["questions"])
        else:
            snapshot = api.fetch_snapshot(args.base_url)
    except (api.CatalogError, OSError, KeyError, json.JSONDecodeError) as error:
        print(f"sync: could not read the catalog — nothing written. {error}", file=sys.stderr)
        return 2

    if args.snapshot_out:
        write_text(Path(args.snapshot_out), json.dumps(snapshot, ensure_ascii=False, sort_keys=True))

    today = date.fromisoformat(args.today) if args.today else datetime.now(timezone.utc).date()
    catalog = model.load(snapshot)
    files = build.build(catalog, today)

    listed = [q for q in catalog.questions if q.is_oa]
    problems = build.over_budget(files) + [f"broken link: {p}" for p in broken_links(files)]
    if not listed:
        # A catalog that reads fine but reports nothing in an OA would prune
        # every company folder. That is a broken read, not an empty list.
        problems.append("the catalog reports no question in an online assessment")
    if problems:
        print("sync: refusing to write —", *problems[:40], sep="\n  ", file=sys.stderr)
        return 3

    writes, deletes = plan(files)
    future = [q.slug for q in listed if model.is_future(q, today)]
    companies = {r.key for q in listed for r in q.oa}
    summary = (
        f"{len(listed):,} OA questions · {len(companies)} companies · {len(writes)} file(s) changed · {len(deletes)} removed"
        + (f" · future-dated upstream (shown undated): {', '.join(future[:5])}" if future else "")
    )

    if args.check:
        if writes or deletes:
            print(f"sync --check: out of date — {summary}", file=sys.stderr)
            for path in list(writes)[:20]:
                print(f"  ~ {path}", file=sys.stderr)
            for file in deletes[:20]:
                print(f"  - {file.relative_to(ROOT).as_posix()}", file=sys.stderr)
            return 1
        if not args.quiet:
            print(f"sync --check: up to date — {summary}")
        return 0

    for path, text in writes.items():
        write_text(ROOT / path, text)
    for file in deletes:
        file.unlink()
    prune_empty_dirs()
    if not args.quiet:
        print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
