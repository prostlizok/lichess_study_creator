#!/usr/bin/env python3
"""Create, update and download Lichess studies from lesson PGN files.

  check   validate a lesson file (no network)
  create  publish a lesson file as a new study
  update  sync a lesson file into an existing study (shows the plan first)
  pull    download a study into a lesson file (to keep edits made on Lichess)

Examples:
  python study.py check  lessons/italian_game.pgn
  python study.py create lessons/italian_game.pgn --name "Italian Game: Basics"
  python study.py update lessons/italian_game.pgn --dry-run
  python study.py pull   https://lichess.org/study/AbCd1234 -o lessons/my_study.pgn

The token is read from LICHESS_TOKEN (environment or .env).
Which study belongs to which lesson file is remembered in .studies.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from lichess_api import LichessClient, LichessError, parse_lichess_url, parse_study_id
from pgn_tools import (
    Chapter,
    LessonError,
    RemoteChapter,
    canonical,
    lesson_game_text,
    parse_lesson,
    parse_study_export,
    read_games,
    strip_number,
    to_lesson_pgn,
)

HERE = Path(__file__).resolve().parent
REGISTRY = HERE / ".studies.json"
MAX_CHAPTERS = 64


# ---- config ---------------------------------------------------------------


def load_token(required: bool = True) -> str | None:
    token = os.environ.get("LICHESS_TOKEN", "").strip()
    env_file = HERE / ".env"
    if not token and env_file.exists():
        for line in env_file.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "LICHESS_TOKEN":
                token = value.strip().strip('"').strip("'")
    if not token or "paste_your_token" in token:
        if not required:
            return None
        sys.exit("No LICHESS_TOKEN found (env var or .env file). See README.md.")
    return token


def _registry_key(lesson: Path) -> str:
    path = lesson.resolve()
    try:
        return str(path.relative_to(HERE))
    except ValueError:
        return str(path)


def registry_get(lesson: Path) -> str | None:
    if REGISTRY.exists():
        return json.loads(REGISTRY.read_text()).get(_registry_key(lesson))
    return None


def registry_set(lesson: Path, study_id: str) -> None:
    data = json.loads(REGISTRY.read_text()) if REGISTRY.exists() else {}
    data[_registry_key(lesson)] = study_id
    REGISTRY.write_text(json.dumps(data, indent=2) + "\n")


# ---- shared steps ---------------------------------------------------------


def load_lesson(path: Path, show_pgn: bool = False) -> list[Chapter]:
    """Validate everything locally first — nothing is uploaded if any move is wrong."""
    try:
        chapters = parse_lesson(path.read_text(encoding="utf-8"))
    except LessonError as e:
        sys.exit("Lesson file has problems:\n" + str(e))
    print(f"✓ {len(chapters)} chapters validated (all moves legal):")
    for i, ch in enumerate(chapters, 1):
        s = ch.stats
        arrows = f", {s['mistake_arrows']} mistake arrows" if s.get("mistake_arrows") else ""
        print(
            f"  {i:2}. [{ch.mode:8}] {ch.name}  — {s['moves']} moves, "
            f"{s['comments']} comments, {s['variations']} side lines{arrows}"
        )
        if show_pgn:
            print("\n" + ch.pgn + "\n")
    return chapters


def import_chapter(client: LichessClient, study_id: str, ch: Chapter) -> str:
    result = client.import_pgn(
        study_id,
        ch.pgn,
        name=ch.name,
        orientation=ch.orientation,
        mode=None if ch.mode == "normal" else ch.mode,
    )
    if len(result) != 1:
        raise LichessError(f"expected 1 chapter from import of '{ch.name}', got {len(result)}")
    return result[0]["id"]


def remote_chapters(client: LichessClient, study_id: str) -> list[RemoteChapter]:
    return parse_study_export(client.export_study_pgn(study_id))


# ---- commands -------------------------------------------------------------


def cmd_check(args) -> int:
    load_lesson(args.lesson, args.show_pgn)
    return 0


def cmd_create(args) -> int:
    chapters = load_lesson(args.lesson, args.show_pgn)
    if args.dry_run:
        print("Dry run — nothing uploaded.")
        return 0

    client = LichessClient(load_token())
    print(f"Logged in as {client.username()}")
    name = args.name or args.lesson.stem.replace("_", " ").title()
    study_id = client.create_study(name, visibility=args.visibility)
    registry_set(args.lesson, study_id)
    print(f"✓ Created study '{name}' ({args.visibility})")

    imported = set()
    for i, ch in enumerate(chapters, 1):
        imported.add(import_chapter(client, study_id, ch))
        print(f"  ✓ {i}/{len(chapters)} {ch.name}")

    # Lichess adds an empty "Chapter 1" to every new study — remove it.
    for rc in remote_chapters(client, study_id):
        if rc.id not in imported:
            client.delete_chapter(study_id, rc.id)
            print(f"  ✓ Removed empty placeholder chapter '{rc.name}'")

    print(f"\nDone → {client.study_url(study_id)}")
    return 0


def plan_update(local: list[Chapter], remote: list[RemoteChapter], prune: bool, force: bool):
    """Match chapters by name and decide what to do with each one.

    Returns (actions, final_order) where actions is a list of
    (kind, local_chapter | None, remote_chapter | None) and kind is one of
    same / update / recreate / add / delete / keep.
    """
    unmatched = {rc.id: rc for rc in remote}
    actions = []
    for ch in local:
        rc = next((r for r in unmatched.values() if r.name == ch.name), None)
        if rc is None:
            actions.append(("add", ch, None))
            continue
        del unmatched[rc.id]
        settings_differ = (
            rc.mode != ch.mode
            or rc.fen != ch.fen
            or (ch.orientation is not None and rc.orientation != ch.orientation)
        )
        if settings_differ:
            actions.append(("recreate", ch, rc))
        elif force or rc.canonical != ch.canonical:
            actions.append(("update", ch, rc))
        else:
            actions.append(("same", ch, rc))
    for rc in unmatched.values():
        actions.append(("delete" if prune else "keep", None, rc))

    # Simulate the resulting chapter order: imports are always appended at the end.
    staying = {rc.id for kind, _, rc in actions if kind in ("same", "update", "keep")}
    names = {rc.id: (ch.name if ch else rc.name) for kind, ch, rc in actions if rc}
    final_order = [names[rc.id] for rc in remote if rc.id in staying]
    final_order += [ch.name for kind, ch, _ in actions if kind in ("recreate", "add")]
    return actions, final_order


def cmd_update(args) -> int:
    local = load_lesson(args.lesson, args.show_pgn)
    study_ref = args.study or registry_get(args.lesson)
    if not study_ref:
        sys.exit(
            "Which study? Pass --study <id or URL> once; it will be remembered for this lesson file."
        )
    study_id = parse_study_id(study_ref)

    client = LichessClient(load_token())
    remote = remote_chapters(client, study_id)
    registry_set(args.lesson, study_id)
    print(f"\nStudy {client.study_url(study_id)} has {len(remote)} chapters.")

    if args.rebuild:
        return rebuild(client, study_id, local, remote, args)

    actions, final_order = plan_update(local, remote, args.prune, args.force)
    labels = {
        "same": "  = unchanged ",
        "update": "  ~ update    ",
        "recreate": "  ! recreate  ",
        "add": "  + add       ",
        "delete": "  - delete    ",
        "keep": "  ? not in file (kept; use --prune to delete)",
    }
    print("\nPlan:")
    for kind, ch, rc in actions:
        name = ch.name if ch else rc.name
        extra = ""
        if kind == "recreate":
            changes = []
            if rc.mode != ch.mode:
                changes.append(f"mode {rc.mode}→{ch.mode}")
            if ch.orientation and rc.orientation != ch.orientation:
                changes.append(f"orientation {rc.orientation}→{ch.orientation}")
            if rc.fen != ch.fen:
                changes.append("start position")
            extra = f"  ({', '.join(changes)}; the API can't change these in place, so the chapter link changes)"
        print(f"{labels[kind]} {name}{extra}" if kind != "keep" else f"{labels[kind]}: {name}")

    local_names = [ch.name for ch in local]
    if [n for n in final_order if n in local_names] != local_names:
        print(
            "\n⚠ After this update the chapter order will differ from the file "
            "(the API always adds chapters at the end).\n  Use --rebuild to recreate all chapters in file order."
        )

    todo = [a for a in actions if a[0] in ("update", "recreate", "add", "delete")]
    if not todo:
        print("\nNothing to do — the study already matches the file.")
        registry_set(args.lesson, study_id)
        return 0
    total_after_imports = len(remote) + sum(1 for k, _, _ in todo if k in ("recreate", "add"))
    if total_after_imports > MAX_CHAPTERS:
        sys.exit(f"\nThis would temporarily need {total_after_imports} chapters (max {MAX_CHAPTERS}). Use --prune or --rebuild.")
    if args.dry_run:
        print("\nDry run — nothing changed.")
        return 0

    print()
    # Imports first, deletes last: if something fails midway, no content has been lost.
    for kind, ch, rc in todo:
        if kind == "update":
            client.update_chapter_moves(study_id, rc.id, ch.pgn)
            print(f"  ✓ updated   {ch.name}")
        elif kind in ("recreate", "add"):
            import_chapter(client, study_id, ch)
            print(f"  ✓ {'recreated' if kind == 'recreate' else 'added    '} {ch.name}")
    for kind, ch, rc in todo:
        if kind in ("recreate", "delete"):
            client.delete_chapter(study_id, rc.id)
            if kind == "delete":
                print(f"  ✓ deleted   {rc.name}")

    verify(client, study_id, local)
    registry_set(args.lesson, study_id)
    print(f"\nDone → {client.study_url(study_id)}")
    return 0


def rebuild(client: LichessClient, study_id: str, local: list[Chapter], remote: list[RemoteChapter], args) -> int:
    """Re-import every chapter in file order and delete all old ones (study link stays, chapter links change)."""
    print(f"\nRebuild: import {len(local)} chapters in file order, then delete the {len(remote)} existing ones.")
    if args.dry_run:
        print("Dry run — nothing changed.")
        return 0
    old_ids = [rc.id for rc in remote]
    if len(old_ids) + len(local) > MAX_CHAPTERS:
        # Not enough room to import first: delete first (Lichess leaves one empty chapter behind).
        for cid in old_ids:
            client.delete_chapter(study_id, cid)
        old_ids = []
    imported = {import_chapter(client, study_id, ch) for ch in local}
    print(f"  ✓ imported {len(imported)} chapters")
    for rc in remote_chapters(client, study_id):
        if rc.id not in imported:
            client.delete_chapter(study_id, rc.id)
    print(f"  ✓ removed old chapters")
    verify(client, study_id, local)
    registry_set(args.lesson, study_id)
    print(f"\nDone → {client.study_url(study_id)}")
    return 0


def verify(client: LichessClient, study_id: str, local: list[Chapter], attempts: int = 6) -> None:
    """Re-download the study and confirm every chapter now matches the file.

    The study export lags a few seconds behind writes, so retry before reporting differences.
    """
    for attempt in range(attempts):
        if attempt:
            time.sleep(5)
        remote = {rc.name: rc for rc in remote_chapters(client, study_id)}
        problems = []
        for ch in local:
            rc = remote.get(ch.name)
            if rc is None:
                problems.append(f"missing: {ch.name}")
            elif rc.canonical != ch.canonical or rc.mode != ch.mode or rc.fen != ch.fen:
                problems.append(f"differs: {ch.name}")
        if not problems:
            break
    if problems:
        print("⚠ Verification found differences:\n  " + "\n  ".join(problems))
    else:
        print("  ✓ verified: study content matches the file")


def cmd_analyze(args) -> int:
    from analysis import Evaluator, analyze_chapter

    chapters = load_lesson(args.lesson)
    if args.chapter:
        chapters = [chapters[i - 1] for i in args.chapter]
    print(f"\nChecking moves with Stockfish ({args.time}s/position) and the Lichess tablebase…")
    ev = Evaluator(seconds=args.time, use_tablebase=not args.no_tablebase)
    counts = {"error": 0, "warning": 0, "info": 0}
    try:
        for ch in chapters:
            findings = analyze_chapter(ch, ev)
            for f in findings:
                counts[f.level] += 1
            shown = [f for f in findings if f.level != "info" or args.notes]
            print(f"\n{ch.name}" + ("  ✓" if not shown else ""))
            for f in shown:
                print(f)
    finally:
        ev.close()
    hidden = "" if args.notes or not counts["info"] else " (use --notes to show)"
    print(f"\n{counts['error']} errors, {counts['warning']} warnings, {counts['info']} notes{hidden}")
    return 1 if counts["error"] else 0


def cmd_position(args) -> int:
    import chess

    board = chess.Board(args.fen) if args.fen else chess.Board()
    for san in (args.moves or "").replace(".", ". ").split():
        if san.rstrip(".").isdigit() or san.endswith("..."):
            continue  # skip move numbers like "12." / "12..."
        board.push_san(san)
    status = board.status()
    # Plain letters (White = uppercase) read unambiguously on light and dark terminals.
    ranks = range(7, -1, -1) if not args.flip else range(8)
    files = range(8) if not args.flip else range(7, -1, -1)
    for r in ranks:
        row = [(board.piece_at(chess.square(f, r)) or ".").__str__() for f in files]
        print(f"{r + 1}  {' '.join(row)}")
    print("   " + " ".join("abcdefgh"[f] for f in files))
    print(f"\nFEN: {board.fen()}")
    print(f"{'White' if board.turn else 'Black'} to move · "
          + ("valid position" if status == chess.STATUS_VALID else f"INVALID: {status!r}"))
    print("Legal moves:", " ".join(board.san(m) for m in board.legal_moves))
    return 0 if status == chess.STATUS_VALID else 1


def _write_new(path: Path, text: str, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        sys.exit(f"{path} exists — pass --overwrite to replace it.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _summarize(path: Path) -> None:
    for i, g in enumerate(read_games(path.read_text(encoding="utf-8")), 1):
        mode = g.headers.get("ChapterMode", "normal")
        start = " (from position)" if "FEN" in g.headers else ""
        print(f"  {i:2}. [{mode:8}] {g.headers.get('Event', '?')}{start}")


def cmd_fetch(args) -> int:
    """Download Lichess studies, practice lessons and games as source files (lesson format)."""
    client = LichessClient(load_token(required=False))
    parts: list[str] = []
    first_id = None
    for url in args.urls:
        kind, ident, extra = parse_lichess_url(url)
        first_id = first_id or ident
        if kind == "study":
            pgn = client.export_chapter_pgn(ident, extra) if extra else client.export_study_pgn(ident)
            chapters = parse_study_export(pgn)
            study_name = chapters[0].game.headers.get("StudyName", ident) if chapters else ident
            author = chapters[0].game.headers.get("Annotator", "") if chapters else ""
            parts.append(to_lesson_pgn(chapters))
            print(f"✓ study '{study_name}' ({len(chapters)} chapters) {author}")
        else:
            for g in read_games(client.export_game_pgn(ident)):
                h = g.headers
                title = f"{h.get('White', '?')} – {h.get('Black', '?')}"
                if h.get("Opening", "?") != "?":
                    title += f" ({h['Opening']})"
                site = h.get("Site")
                h["Event"] = title[:100]
                h["Orientation"] = extra or "white"
                h["ChapterMode"] = "normal"
                if site:
                    h["Source"] = site
                parts.append(lesson_game_text(g))
                print(f"✓ game {ident}: {title}")
    out = args.output or HERE / "sources" / f"{first_id}.pgn"
    _write_new(out, "\n\n".join(p.strip() for p in parts) + "\n", args.overwrite)
    print(f"\nSaved to {out}:")
    _summarize(out)
    return 0


def _parse_selection(text: str, count: int, label: str) -> list[int]:
    picked: list[int] = []
    for part in text.split(","):
        a, _, b = part.strip().partition("-")
        lo, hi = int(a), int(b or a)
        if not 1 <= lo <= hi <= count:
            sys.exit(f"{label}: chapters {part} out of range (file has {count})")
        picked += range(lo, hi + 1)
    return picked


def cmd_merge(args) -> int:
    """Combine chapters from several lesson/source files into one lesson file."""
    picked: list[tuple[str, object]] = []
    for spec in args.inputs:
        path, selection = Path(spec), None
        m = re.fullmatch(r"(.+?):([\d,\- ]+)", spec)
        if m and not path.exists():
            path, selection = Path(m.group(1)), m.group(2)
        if not path.exists():
            sys.exit(f"Not found: {path}")
        games = read_games(path.read_text(encoding="utf-8"))
        indexes = _parse_selection(selection, len(games), str(path)) if selection else range(1, len(games) + 1)
        picked += [(f"{path.name}#{i}", games[i - 1]) for i in indexes]

    chapters, seen, moves_seen = [], {}, {}
    for origin, g in picked:
        key = (g.headers.get("FEN"), canonical(g))
        if key in seen:
            print(f"  - skipped {origin} '{g.headers.get('Event')}': identical to {seen[key]}")
            continue
        seen[key] = origin
        moves_key = (g.headers.get("FEN"), tuple(m.uci() for m in g.mainline_moves()))
        if moves_key in moves_seen and g.mainline_moves():
            print(f"  · {origin} has the same main line as {moves_seen[moves_key]} (different comments) — consider combining them")
        moves_seen.setdefault(moves_key, origin)
        chapters.append(g)

    texts = []
    for i, g in enumerate(chapters, 1):
        name = strip_number(g.headers.get("Event") or f"Chapter {i}")
        g.headers["Event"] = (name if args.no_renumber else f"{i}. {name}")[:100]
        texts.append(lesson_game_text(g))
    _write_new(args.output, "\n\n".join(texts) + "\n", args.overwrite)
    print(f"\n✓ {len(chapters)} chapters from {len(args.inputs)} inputs → {args.output}")
    _summarize(args.output)
    if len(chapters) > MAX_CHAPTERS:
        print(f"⚠ {len(chapters)} chapters — a study holds at most {MAX_CHAPTERS}; split it before publishing.")
    try:
        parse_lesson(args.output.read_text(encoding="utf-8"))
        print("✓ passes `check`")
    except LessonError as e:
        print("Needs fixing before publishing (`check` reports):\n" + str(e))
    return 0


def cmd_pull(args) -> int:
    study_id = parse_study_id(args.study)
    out: Path = args.output
    if out.exists() and not args.overwrite:
        sys.exit(f"{out} exists — pass --overwrite to replace it.")
    client = LichessClient(load_token())
    chapters = remote_chapters(client, study_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(to_lesson_pgn(chapters), encoding="utf-8")
    registry_set(out, study_id)
    print(f"✓ Saved {len(chapters)} chapters to {out} (linked to study {study_id})")
    load_lesson(out)
    return 0


# ---- CLI ------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("check", help="validate a lesson file")
    p.add_argument("lesson", type=Path)
    p.add_argument("--show-pgn", action="store_true", help="print the cleaned PGN of each chapter")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("create", help="publish a lesson file as a new study")
    p.add_argument("lesson", type=Path)
    p.add_argument("--name", help="study name (default: from file name)")
    p.add_argument("--visibility", choices=["public", "unlisted", "private"], default="unlisted")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--show-pgn", action="store_true")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("update", help="sync a lesson file into an existing study")
    p.add_argument("lesson", type=Path)
    p.add_argument("--study", help="study id or URL (remembered after the first use)")
    p.add_argument("--dry-run", action="store_true", help="show the plan only")
    p.add_argument("--prune", action="store_true", help="delete study chapters that aren't in the file")
    p.add_argument("--force", action="store_true", help="re-upload chapters even if unchanged")
    p.add_argument("--rebuild", action="store_true", help="recreate all chapters in file order")
    p.add_argument("--show-pgn", action="store_true")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("analyze", help="check every move with Stockfish / tablebase")
    p.add_argument("lesson", type=Path)
    p.add_argument("--time", type=float, default=0.2, help="engine seconds per position (default 0.2)")
    p.add_argument("--chapter", type=int, nargs="+", help="only these chapter numbers")
    p.add_argument("--no-tablebase", action="store_true", help="engine only, no network")
    p.add_argument("--notes", action="store_true",
                   help="also list equally good moves an interactive lesson would reject (useful for quizzes)")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("position", help="show a board from a FEN and/or moves (to verify diagrams)")
    p.add_argument("--fen", help="start position (default: initial position)")
    p.add_argument("--moves", help='moves to play, e.g. "1. e4 e5 2. Nf3"')
    p.add_argument("--flip", action="store_true", help="show from Black's side")
    p.set_defaults(func=cmd_position)

    p = sub.add_parser("fetch", help="download Lichess studies / practice / games as source material")
    p.add_argument("urls", nargs="+", help="study, chapter, practice or game links (several are combined)")
    p.add_argument("-o", "--output", type=Path, help="file to write (default: sources/<id>.pgn)")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("merge", help="combine chapters of several files into one lesson file")
    p.add_argument("inputs", nargs="+", help="files, optionally with chapters: sources/a.pgn:1-3,5")
    p.add_argument("-o", "--output", type=Path, required=True)
    p.add_argument("--no-renumber", action="store_true", help="keep chapter names as they are")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_merge)

    p = sub.add_parser("pull", help="download a study into a lesson file")
    p.add_argument("study", help="study id or URL")
    p.add_argument("-o", "--output", type=Path, required=True, help="lesson file to write")
    p.add_argument("--overwrite", action="store_true")
    p.set_defaults(func=cmd_pull)

    args = ap.parse_args()
    try:
        return args.func(args)
    except (LichessError, ValueError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
