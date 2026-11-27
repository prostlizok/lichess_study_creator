#!/usr/bin/env python3
"""Validate a lesson PGN file and publish it as a Lichess study.

Usage:
  python create_study.py lessons/italian_game.pgn --dry-run
  python create_study.py lessons/italian_game.pgn --name "Italian Game: Basics"

Token: set LICHESS_TOKEN in the environment or in a .env file next to this script.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from lichess_api import LichessClient, LichessError
from pgn_tools import LessonError, parse_lesson

HERE = Path(__file__).resolve().parent


def load_token() -> str | None:
    if os.environ.get("LICHESS_TOKEN"):
        return os.environ["LICHESS_TOKEN"].strip()
    env_file = HERE / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "LICHESS_TOKEN" and value.strip():
                return value.strip().strip('"').strip("'")
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lesson", type=Path, help="PGN lesson file")
    ap.add_argument("--name", help="study name (default: from file name)")
    ap.add_argument("--visibility", choices=["public", "unlisted", "private"], default="unlisted")
    ap.add_argument("--study-id", help="add chapters to an existing study instead of creating one")
    ap.add_argument("--dry-run", action="store_true", help="validate only, don't touch Lichess")
    ap.add_argument("--show-pgn", action="store_true", help="print the cleaned PGN of each chapter")
    args = ap.parse_args()

    # 1. Validate everything locally first — nothing is uploaded if any move is wrong.
    try:
        chapters = parse_lesson(args.lesson.read_text(encoding="utf-8"))
    except LessonError as e:
        print("Lesson file has problems:\n" + str(e), file=sys.stderr)
        return 1

    print(f"✓ {len(chapters)} chapters validated (all moves legal):")
    for i, ch in enumerate(chapters, 1):
        s = ch.stats
        print(
            f"  {i:2}. [{ch.mode:8}] {ch.name}  — {s['moves']} moves, "
            f"{s['comments']} comments, {s['variations']} side lines"
        )
        if args.show_pgn:
            print("\n" + ch.pgn + "\n")

    if args.dry_run:
        print("Dry run — nothing uploaded.")
        return 0

    token = load_token()
    if not token:
        print("No LICHESS_TOKEN found (env var or .env file). See README.md.", file=sys.stderr)
        return 1

    client = LichessClient(token)
    try:
        print(f"Logged in as {client.username()}")
        study_name = args.name or args.lesson.stem.replace("_", " ").title()

        if args.study_id:
            study_id, fresh = args.study_id, False
        else:
            study_id, fresh = client.create_study(study_name, visibility=args.visibility), True
            print(f"✓ Created study '{study_name}' ({args.visibility})")

        imported: set[str] = set()
        for i, ch in enumerate(chapters, 1):
            result = client.import_pgn(
                study_id,
                ch.pgn,
                name=ch.name,
                orientation=ch.orientation,
                mode=None if ch.mode == "normal" else ch.mode,
            )
            imported.update(c["id"] for c in result)
            print(f"  ✓ {i}/{len(chapters)} {ch.name}")

        # Lichess adds an empty "Chapter 1" to every new study — remove it.
        if fresh:
            for chapter_id, chapter_name in client.chapter_ids(study_id):
                if chapter_id not in imported:
                    client.delete_chapter(study_id, chapter_id)
                    print(f"  ✓ Removed empty placeholder chapter '{chapter_name}'")
    except LichessError as e:
        print(f"Lichess error: {e}", file=sys.stderr)
        return 1

    print(f"\nDone → {client.study_url(study_id)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
