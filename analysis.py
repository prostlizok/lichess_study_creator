"""Check a lesson's chess content with Stockfish and the Lichess endgame tablebase.

Catches the typical errors of generated (or hand-written) lessons:
  - a move marked ! / !! that is actually a mistake
  - a move marked ? / ?? that is actually fine
  - an interactive lesson whose "correct" answer is a mistake
  - an interactive lesson that rejects a move which is just as good as the answer
  - an unmarked blunder in a main line

Move quality is measured in win-probability points (0–100, the same scale Lichess uses for
inaccuracies/mistakes/blunders), so +8 vs +10 doesn't count as an error but +1 vs -1 does.
Positions with 7 pieces or fewer use the tablebase (perfect play), so endgame lessons are exact.
"""

from __future__ import annotations

import io
import math
import os
import shutil
from dataclasses import dataclass

import chess
import chess.engine
import chess.pgn
import requests

from pgn_tools import Chapter

TABLEBASE_URL = "https://tablebase.lichess.ovh/standard"
INACCURACY, MISTAKE, BLUNDER = 10, 20, 30  # win% lost
# A move marked ? only needs to be noticeably worse: e.g. +0.1 -> +0.8 in an opening is ~6%, and
# books rightly call that a mistake. Below this it is effectively equal to the best move.
SLIGHT = 4
GOOD_NAGS = {chess.pgn.NAG_GOOD_MOVE, chess.pgn.NAG_BRILLIANT_MOVE}
BAD_NAGS = {chess.pgn.NAG_MISTAKE, chess.pgn.NAG_BLUNDER}

# Tablebase categories from the point of view of the side to move.
_TB_VALUE = {
    "win": 100, "maybe-win": 90, "cursed-win": 60,
    "draw": 50, "unknown": 50,
    "blessed-loss": 40, "maybe-loss": 10, "loss": 0,
}


def win_pct(score: chess.engine.PovScore, color: chess.Color) -> float:
    s = score.pov(color)
    if s.is_mate():
        return 100.0 if s.mate() > 0 else 0.0
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * s.score())) - 1)


@dataclass
class Finding:
    chapter: str
    where: str
    level: str  # error | warning | info
    message: str

    def __str__(self) -> str:
        icon = {"error": "✗", "warning": "!", "info": "·"}[self.level]
        return f"  {icon} {self.where}: {self.message}"


class Evaluator:
    """Evaluates moves in win% for the side that plays them; caches everything."""

    def __init__(self, seconds: float = 0.2, use_tablebase: bool = True, engine_path: str | None = None):
        path = engine_path or shutil.which("stockfish")
        if not path:
            raise RuntimeError("Stockfish not found — install it with: brew install stockfish")
        self.engine = chess.engine.SimpleEngine.popen_uci(path)
        self.engine.configure({"Threads": max(1, (os.cpu_count() or 2) // 2), "Hash": 256})
        self.limit = chess.engine.Limit(time=seconds)
        self.use_tablebase = use_tablebase
        self.http = requests.Session()
        self.http.headers["User-Agent"] = "lichess-study-creator/0.3"
        self._tb: dict[str, dict | None] = {}
        self._best: dict[str, tuple[float, list[tuple[chess.Move, float]]]] = {}
        self._move: dict[tuple[str, str], float] = {}
        self.source: dict[str, str] = {}  # fen -> "tablebase" | "engine"

    def close(self) -> None:
        self.engine.quit()

    # -- tablebase --
    def _tablebase(self, board: chess.Board) -> dict | None:
        if not self.use_tablebase or chess.popcount(board.occupied) > 7 or board.castling_rights:
            return None
        fen = board.fen()
        if fen not in self._tb:
            try:
                r = self.http.get(TABLEBASE_URL, params={"fen": fen}, timeout=15)
                self._tb[fen] = r.json() if r.ok else None
            except requests.RequestException:
                self._tb[fen] = None
        return self._tb[fen]

    # -- public --
    def top_moves(self, board: chess.Board, n: int = 2) -> list[tuple[chess.Move, float]]:
        """Best n moves with their win% for the side to move."""
        fen = board.fen()
        cached = self._best.get(fen)
        if cached and len(cached[1]) >= min(n, board.legal_moves.count()):
            return cached[1][:n]
        tb = self._tablebase(board)
        if tb and tb.get("moves"):
            moves = [
                (chess.Move.from_uci(m["uci"]), 100 - _TB_VALUE.get(m["category"], 50))
                for m in tb["moves"]
            ]
            moves.sort(key=lambda mv: -mv[1])  # API order already prefers faster wins; sort is stable
            self.source[fen] = "tablebase"
        else:
            infos = self.engine.analyse(board, self.limit, multipv=n)
            moves = [(info["pv"][0], win_pct(info["score"], board.turn)) for info in infos if info.get("pv")]
            self.source[fen] = "engine"
        self._best[fen] = (moves[0][1], moves)
        return moves[:n]

    def move_value(self, board: chess.Board, move: chess.Move) -> float:
        key = (board.fen(), move.uci())
        if key not in self._move:
            top = self.top_moves(board, 1)
            if self.source[board.fen()] == "tablebase":
                values = dict(self._best[board.fen()][1])
                self._move[key] = values.get(move, 50)
            elif top and top[0][0] == move:
                self._move[key] = top[0][1]
            else:
                info = self.engine.analyse(board, self.limit, root_moves=[move])
                self._move[key] = win_pct(info["score"], board.turn)
        return self._move[key]

    def loss(self, board: chess.Board, move: chess.Move) -> tuple[float, chess.Move]:
        """Win% lost by `move` compared with the best move, and the best move."""
        best_move, best_value = self.top_moves(board, 1)[0]
        return max(0.0, best_value - self.move_value(board, move)), best_move


def _label(node: chess.pgn.ChildNode) -> str:
    board = node.parent.board()
    num = f"{board.fullmove_number}{'.' if board.turn == chess.WHITE else '...'}"
    line = "" if node.is_mainline() else " (side line)"
    return f"{num}{node.san()}{line}"


def analyze_chapter(ch: Chapter, ev: Evaluator) -> list[Finding]:
    game = chess.pgn.read_game(io.StringIO(ch.pgn))
    findings: list[Finding] = []
    gamebook = ch.mode == "gamebook"
    student = chess.WHITE if ch.orientation == "white" else chess.BLACK

    def add(node, level, msg):
        findings.append(Finding(ch.name, _label(node), level, msg))

    def visit(parent: chess.pgn.GameNode) -> None:
        board = parent.board()
        for node in parent.variations:
            loss, best = ev.loss(board, node.move)
            best_san = board.san(best)
            nags = set(node.nags)
            exact = " (tablebase)" if ev.source.get(board.fen()) == "tablebase" else ""

            if nags & GOOD_NAGS and loss >= MISTAKE:
                add(node, "error", f"marked as good but loses {loss:.0f}% win chance{exact}; best is {best_san}")
            if nags & BAD_NAGS and loss < SLIGHT and best != node.move:
                add(node, "warning", f"marked as a mistake but is nearly as good as the best move {best_san}{exact}")
            if nags & BAD_NAGS and best == node.move:
                add(node, "error", f"marked as a mistake but it is the best move{exact}")

            student_turn = gamebook and board.turn == student and parent.is_mainline()
            if student_turn and node.is_main_variation():
                if loss >= MISTAKE:
                    add(node, "error", f"this is the lesson's correct answer, but it loses {loss:.0f}%{exact}; best is {best_san}")
                elif loss >= INACCURACY:
                    add(node, "warning", f"lesson's answer is inaccurate ({loss:.0f}% worse than {best_san}){exact}")
                # Equally good moves the student would be told are wrong
                covered = {v.move for v in parent.variations}
                for move, value in ev.top_moves(board, 3):
                    if move not in covered and ev.move_value(board, node.move) - value < INACCURACY:
                        add(node, "info",
                            f"{board.san(move)} is about as good{exact}; the student gets 'try again' for it — "
                            "consider a side line that accepts/explains it")
            elif student_turn:
                # Convention: a side line on a student move marked ? / ?? is a real mistake (checked
                # above against the best move); unmarked means "acceptable, but play the lesson move".
                main_loss, _ = ev.loss(board, parent.variations[0].move)
                if not nags & (BAD_NAGS | {chess.pgn.NAG_DUBIOUS_MOVE}) and loss - main_loss >= MISTAKE:
                    add(node, "warning",
                        f"clearly worse than {board.san(parent.variations[0].move)} ({loss - main_loss:.0f}%){exact} "
                        "but not marked — add ? so the student sees it is a mistake")
            elif node.is_mainline() and loss >= BLUNDER and not nags & BAD_NAGS:
                add(node, "warning", f"unmarked blunder: loses {loss:.0f}%{exact}; best is {best_san}")

            visit(node)

    visit(game)
    return findings
