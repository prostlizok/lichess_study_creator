"""Load, validate, compare and convert lesson PGN.

Lesson files are ordinary PGN with two optional per-chapter tags (the same tags
Lichess uses in its own study exports):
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
_COMMAND_RE = re.compile(r"\[%[^\]]*\]")
_ARROW_ITEM = re.compile(rf"^[GRYB]{_SQUARE}{_SQUARE}$")
_CIRCLE_ITEM = re.compile(rf"^[GRYB]{_SQUARE}$")


class LessonError(ValueError):
    pass


@dataclass
class Chapter:
    """A chapter from a local lesson file, validated and ready for upload."""

    name: str
    mode: str  # normal | practice | conceal | gamebook
    orientation: str | None
    fen: str | None  # None = standard starting position
    pgn: str  # cleaned PGN ready for upload
    canonical: tuple  # content fingerprint, used to detect changes
    stats: dict = field(default_factory=dict)


@dataclass
class RemoteChapter:
    """A chapter as it currently exists in a Lichess study."""

    id: str
    name: str
    mode: str
    orientation: str | None
    fen: str | None
    canonical: tuple
    game: chess.pgn.Game


# ---- helpers --------------------------------------------------------------


def _split_comment(comment: str) -> tuple[str, tuple[str, ...]]:
    """Separate plain text from board shapes so formatting differences don't count as changes."""
    shapes = []
    for group in _ARROW_RE.findall(comment) + _CIRCLE_RE.findall(comment):
        shapes += [s.strip() for s in group.split(",") if s.strip()]
    text = " ".join(_COMMAND_RE.sub(" ", comment).split())
    return text, tuple(sorted(shapes))


def canonical(game: chess.pgn.Game) -> tuple:
    """Fingerprint of the move tree: moves, order of variations, comments, shapes and NAGs."""

    def node_repr(node: chess.pgn.GameNode) -> tuple:
        return (
            _split_comment(node.starting_comment) if node.parent else ("", ()),
            node.san() if node.parent else "",
            _split_comment(node.comment),
            tuple(sorted(node.nags)),
            tuple(node_repr(child) for child in node.variations),
        )

    return node_repr(game)


def _start_fen(game: chess.pgn.Game) -> str | None:
    fen = game.headers.get("FEN")
    if not fen:
        return None
    # Compare positions only (ignore move counters) and treat the initial position as "no FEN".
    board = chess.Board(fen)
    epd = board.epd()
    return None if epd == chess.Board().epd() else epd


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


def _join_comments(*comments: str) -> str:
    """Merge comments into one: texts in order, all shapes combined into single %csl/%cal commands."""
    texts, circles, arrows = [], [], []
    for c in comments:
        text, shapes = _split_comment(c)
        if text:
            texts.append(text)
        for s in shapes:
            (arrows if len(s) == 5 else circles).append(s)
    parts = [" ".join(texts)]
    if circles:
        parts.append(f"[%csl {','.join(dict.fromkeys(circles))}]")
    if arrows:
        parts.append(f"[%cal {','.join(dict.fromkeys(arrows))}]")
    return " ".join(p for p in parts if p)


def shift_comments_to_replies(game: chess.pgn.Game, student: chess.Color) -> int:
    """Interactive lessons: move the comment on a student's correct move onto the opponent's reply.

    Lichess pauses after a commented student move until "Next" is pressed. A comment on the
    opponent's reply is shown while the student is thinking about their next move instead, so the
    flow becomes: student moves → opponent replies → feedback is shown during the student's turn.
    The last move of a line keeps its comment (there is no reply to carry it).
    Returns how many comments were moved.
    """
    moved = 0
    for node in game.mainline():
        if node.parent.turn() != student or not node.comment or not node.variations:
            continue
        reply = node.variations[0]
        reply.comment = _join_comments(node.comment, reply.comment)
        node.comment = ""
        moved += 1
    return moved


MISTAKE_NOTE = "The green arrow shows the right move."


def add_mistake_arrows(game: chess.pgn.Game, student: chess.Color) -> int:
    """Interactive lessons: on every explained wrong move, draw the mistake (red) and the right move (green).

    A side line on a student's move is what Lichess shows as "wrong move" feedback, and the
    board keeps that node's arrows while the comment is displayed. Skips lines that already
    have arrows, so hand-made ones are kept. Returns how many lines were annotated.
    """
    added = 0
    for parent in [game, *game.mainline()]:
        if parent.turn() != student or len(parent.variations) < 2:
            continue
        right = parent.variations[0].move.uci()[:4]
        for wrong in parent.variations[1:]:
            if "[%cal" in wrong.comment:
                continue
            note = "" if MISTAKE_NOTE in wrong.comment else f" {MISTAKE_NOTE}"
            wrong.comment = f"{wrong.comment.strip()}{note} [%cal R{wrong.move.uci()[:4]},G{right}]".strip()
            added += 1
    return added


def _read_games(text: str):
    stream = io.StringIO(text)
    while (game := chess.pgn.read_game(stream)) is not None:
        yield game


# ---- local lesson files ---------------------------------------------------


def parse_lesson(text: str) -> list[Chapter]:
    """Parse every game in the file; raise LessonError listing ALL problems found."""
    chapters: list[Chapter] = []
    errors: list[str] = []

    for index, game in enumerate(_read_games(text), 1):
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
            try:
                status = chess.Board(game.headers["FEN"]).status()
                if status != chess.STATUS_VALID:
                    errors.append(f"{label}: FEN is not a valid position ({status!r})")
            except ValueError as e:
                errors.append(f"{label}: bad FEN ({e})")
                continue

        if game.comment:
            _check_annotations(game.comment, f"{label} intro", errors)

        stats = {"moves": 0, "comments": int(bool(game.comment)), "variations": 0}
        _walk(game, label, errors, stats)

        if mode == "gamebook":
            if stats["moves"] == 0:
                errors.append(f"{label}: an interactive lesson needs at least one move")
            if not orientation:
                errors.append(f"{label}: interactive lessons need [Orientation] (the side the student plays)")
            else:
                to_move = "white" if game.board().turn == chess.WHITE else "black"
                if to_move != orientation:
                    errors.append(
                        f"{label}: gamebook orientation is {orientation} but {to_move} moves first — "
                        "the student should make the first move"
                    )

        if any(c.name == name for c in chapters):
            errors.append(f"{label}: duplicate chapter name (names are used to match chapters on update)")

        if mode == "gamebook" and orientation in VALID_ORIENTATIONS:
            student = orientation == "white"
            stats["mistake_arrows"] = add_mistake_arrows(game, student)
            stats["shifted_comments"] = shift_comments_to_replies(game, student)

        for tag in CUSTOM_TAGS:
            game.headers.pop(tag, None)
        exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
        stats["final_fen"] = game.end().board().fen()
        chapters.append(
            Chapter(
                name=name,
                mode=mode,
                orientation=orientation,
                fen=_start_fen(game),
                pgn=game.accept(exporter),
                canonical=canonical(game),
                stats=stats,
            )
        )

    if not chapters:
        errors.append("No games found in the file")
    if len(chapters) > 64:
        errors.append(f"{len(chapters)} chapters — a Lichess study holds at most 64")
    if errors:
        raise LessonError("\n".join(errors))
    return chapters


# ---- Lichess study exports ------------------------------------------------


def parse_study_export(text: str) -> list[RemoteChapter]:
    """Parse GET /api/study/{id}.pgn into chapters, in study order."""
    chapters = []
    for game in _read_games(text):
        url = game.headers.get("ChapterURL", "")
        m = re.search(r"/study/[^/]+/([A-Za-z0-9]+)", url)
        if not m:
            raise LessonError(f"Export has a chapter without ChapterURL: {game.headers.get('Event')}")
        chapters.append(
            RemoteChapter(
                id=m.group(1),
                name=game.headers.get("ChapterName", game.headers.get("Event", "")),
                mode=game.headers.get("ChapterMode", "normal").lower(),
                orientation=game.headers.get("Orientation", "").lower() or None,
                fen=_start_fen(game),
                canonical=canonical(game),
                game=game,
            )
        )
    return chapters


# Tags kept in lesson files. Source / Annotator preserve attribution when material comes from elsewhere.
LESSON_TAGS = ("Event", "Orientation", "ChapterMode", "SetUp", "FEN", "Source", "Annotator")


def read_games(text: str) -> list[chess.pgn.Game]:
    """Parse a PGN text as-is (no lesson transformations)."""
    return list(_read_games(text))


def lesson_game_text(game: chess.pgn.Game) -> str:
    """Export one game with only lesson tags, in a tidy format."""
    fen = game.headers.get("FEN")
    if not fen or _start_fen(game) is None:  # drop FEN tags that are just the initial position
        game.headers.pop("FEN", None)
        game.headers.pop("SetUp", None)
    else:
        game.headers["SetUp"] = "1"
    for tag in list(game.headers.keys()):
        if tag not in LESSON_TAGS:
            del game.headers[tag]
    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True, columns=100)
    return game.accept(exporter)


def to_lesson_pgn(chapters: list[RemoteChapter]) -> str:
    """Convert exported study chapters into lesson-file format (keeps author + source link)."""
    out = []
    for ch in chapters:
        game = ch.game
        source = game.headers.get("ChapterURL")
        game.headers["Event"] = ch.name
        if ch.orientation:
            game.headers["Orientation"] = ch.orientation
        game.headers["ChapterMode"] = ch.mode
        if source:
            game.headers["Source"] = source
        out.append(lesson_game_text(game))
    return "\n\n".join(out) + "\n"


_NUMBER_PREFIX = re.compile(r"^\s*(?:chapter\s*)?\d+\s*[.):\-–]\s*", re.IGNORECASE)


def strip_number(name: str) -> str:
    """'3. Lucena' / 'Chapter 3: Lucena' -> 'Lucena'."""
    return _NUMBER_PREFIX.sub("", name).strip() or name
