"""Load, validate and clean lesson PGN files before uploading to Lichess.

Lesson files are ordinary PGN with two optional per-chapter tags:
  [ChapterMode "gamebook"]   -> normal (default) | practice | conceal | gamebook
  [Orientation "white"]      -> white | black
The chapter name comes from the [Event] tag.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import chess
import chess.pgn

VALID_MODES = {"normal", "practice", "conceal", "gamebook"}
VALID_ORIENTATIONS = {"white", "black"}
CUSTOM_TAGS = ("ChapterMode", "Orientation")

_SQUARE = r"[a-h][1-8]"
_ARROW_RE = re.compile(r"\[%cal ([^\]]*)\]")
_CIRCLE_RE = re.compile(r"\[%csl ([^\]]*)\]")
_ARROW_ITEM = re.compile(rf"^[GRYB]{_SQUARE}{_SQUARE}$")
_CIRCLE_ITEM = re.compile(rf"^[GRYB]{_SQUARE}$")


@dataclass
class Chapter:
    name: str
    mode: str  # normal | practice | conceal | gamebook
    orientation: str | None
    pgn: str  # cleaned PGN ready for upload
    stats: dict = field(default_factory=dict)


class LessonError(ValueError):
    pass


def _check_annotations(comment: str, where: str, errors: list[str]) -> None:
    for group in _ARROW_RE.findall(comment):
        for item in group.split(","):
            if not _ARROW_ITEM.match(item.strip()):
                errors.append(f"{where}: bad arrow '{item}' (expected e.g. Gc4f7)")
    for group in _CIRCLE_RE.findall(comment):
        for item in group.split(","):
            if not _CIRCLE_ITEM.match(item.strip()):
                errors.append(f"{where}: bad circle '{item}' (expected e.g. Rf7)")


def _walk(node: chess.pgn.GameNode, label: str, errors: list[str], stats: dict) -> None:
    """Visit every node (main line + variations), checking annotations and counting stuff."""
    for child in node.variations:
        board = node.board()
        where = f"{label} after {board.fullmove_number}{'.' if board.turn else '...'}{child.san()}"
        if child.comment:
            stats["comments"] += 1
            _check_annotations(child.comment, where, errors)
        if not child.is_main_variation():
            stats["variations"] += 1
        stats["moves"] += 1
        _walk(child, label, errors, stats)


def parse_lesson(text: str) -> list[Chapter]:
    """Parse every game in the file; raise LessonError listing ALL problems found."""
    stream = io.StringIO(text)
    chapters: list[Chapter] = []
    errors: list[str] = []
    index = 0

    while True:
        game = chess.pgn.read_game(stream)
        if game is None:
            break
        index += 1
        name = game.headers.get("Event", f"Chapter {index}")
        label = f"Chapter {index} '{name}'"

        # python-chess collects illegal/unparseable moves here instead of raising
        for err in game.errors:
            errors.append(f"{label}: {err}")

        mode = game.headers.get("ChapterMode", "normal").lower()
        if mode not in VALID_MODES:
            errors.append(f"{label}: ChapterMode '{mode}' must be one of {sorted(VALID_MODES)}")
        orientation = game.headers.get("Orientation", "").lower() or None
        if orientation and orientation not in VALID_ORIENTATIONS:
            errors.append(f"{label}: Orientation '{orientation}' must be white or black")

        if "FEN" in game.headers:
            board = chess.Board(game.headers["FEN"])
            status = board.status()
            if status != chess.STATUS_VALID:
                errors.append(f"{label}: FEN is not a valid position ({status!r})")

        if game.comment:
            _check_annotations(game.comment, f"{label} intro", errors)

        stats = {"moves": 0, "comments": int(bool(game.comment)), "variations": 0}
        _walk(game, label, errors, stats)
        if stats["moves"] == 0 and mode == "gamebook":
            errors.append(f"{label}: an interactive lesson needs at least one move")

        if mode == "gamebook" and orientation:
            to_move = "white" if game.board().turn == chess.WHITE else "black"
            if to_move != orientation:
                errors.append(
                    f"{label}: gamebook orientation is {orientation} but {to_move} moves first — "
                    "the student should make the first move"
                )

        for tag in CUSTOM_TAGS:
            game.headers.pop(tag, None)
        exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
        stats["final_fen"] = game.end().board().fen()
        chapters.append(
            Chapter(
                name=name,
                mode=mode,
                orientation=orientation,
                pgn=game.accept(exporter),
                stats=stats,
            )
        )

    if not chapters:
        errors.append("No games found in the file")
    if len(chapters) > 63:
        errors.append(f"{len(chapters)} chapters — a Lichess study holds at most 64")
    if errors:
        raise LessonError("\n".join(errors))
    return chapters
