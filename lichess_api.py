"""Minimal Lichess Studies API client.

Docs: https://lichess.org/api#tag/Studies
Token needs the `study:write` scope (and `study:read` to export private studies).
"""

from __future__ import annotations

import re
import time

import requests

BASE_URL = "https://lichess.org"
USER_AGENT = "lichess-study-creator/0.2 (personal study generator)"


class LichessError(RuntimeError):
    pass


def parse_study_id(value: str) -> str:
    """Accept a bare id or any study / chapter URL and return the 8-char study id."""
    m = re.search(r"study/([A-Za-z0-9]{8})", value)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z0-9]{8}", value):
        return value
    raise ValueError(f"'{value}' is not a Lichess study id or URL")


def parse_lichess_url(value: str) -> tuple[str, str, str | None]:
    """Classify a Lichess URL/id: ('study', studyId, chapterId|None) or ('game', gameId, 'white'|'black'|None).

    Handles study links, Lichess Practice links (each practice page is a study) and game links.
    """
    m = re.search(r"lichess\.org/(?:study|practice/[^/]+/[^/]+)/([A-Za-z0-9]{8})(?:/([A-Za-z0-9]{8}))?", value)
    if m:
        return "study", m.group(1), m.group(2)
    m = re.search(r"lichess\.org/(?:game/export/)?([A-Za-z0-9]{8})(?:[A-Za-z0-9]{4})?(?:/(white|black))?/?(?:[#?].*)?$", value)
    if m:
        return "game", m.group(1), m.group(2)
    if re.fullmatch(r"[A-Za-z0-9]{8}", value):
        return "study", value, None
    raise ValueError(f"Not a Lichess study, practice or game link: {value}")


class LichessClient:
    def __init__(self, token: str | None = None, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        if token:  # public studies and games can be downloaded without one
            self.session.headers["Authorization"] = f"Bearer {token}"

    # ---- low level -------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs) -> requests.Response:
        """One request at a time; on 429 wait a minute and retry (per Lichess API guidelines)."""
        url = f"{self.base_url}{path}"
        for attempt in range(3):
            resp = self.session.request(method, url, timeout=30, **kwargs)
            if resp.status_code == 429:
                wait = 60 * (attempt + 1)
                print(f"  rate limited (429) — waiting {wait}s…")
                time.sleep(wait)
                continue
            if resp.status_code == 401:
                raise LichessError("401 Unauthorized — check LICHESS_TOKEN and that it has the study:write scope.")
            if not resp.ok:
                raise LichessError(f"{method} {path} failed: {resp.status_code} {resp.text[:500]}")
            return resp
        raise LichessError(f"{method} {path}: still rate limited after retries")

    # ---- account ---------------------------------------------------------

    def username(self) -> str:
        return self._request("GET", "/api/account").json()["username"]

    # ---- studies ---------------------------------------------------------

    def create_study(
        self,
        name: str,
        visibility: str = "unlisted",
        computer: str = "everyone",
        explorer: str = "everyone",
        cloneable: str = "everyone",
        shareable: str = "everyone",
        chat: str = "member",
        sticky: bool = False,
    ) -> str:
        """Create a study (Lichess also adds one empty chapter). Returns the study id."""
        data = {
            "name": name,
            "visibility": visibility,
            "computer": computer,
            "explorer": explorer,
            "cloneable": cloneable,
            "shareable": shareable,
            "chat": chat,
            "sticky": str(sticky).lower(),
        }
        return self._request("POST", "/api/study", data=data).json()["id"]

    def import_pgn(
        self,
        study_id: str,
        pgn: str,
        name: str | None = None,
        orientation: str | None = None,
        mode: str | None = None,
    ) -> list[dict]:
        """Import PGN as new chapter(s), appended at the end of the study.
        mode: None (normal), 'practice', 'conceal' or 'gamebook'."""
        data = {"pgn": pgn}
        if name:
            data["name"] = name[:100]
        if orientation:
            data["orientation"] = orientation
        if mode:
            data["mode"] = mode
        body = self._request("POST", f"/api/study/{study_id}/import-pgn", data=data).json()
        if body.get("error"):
            raise LichessError(f"import-pgn reported an error: {body['error']}")
        return body.get("chapters", [])

    def export_study_pgn(self, study_id: str) -> str:
        """All chapters as PGN, with ChapterName / ChapterURL / ChapterMode / Orientation tags."""
        return self._request("GET", f"/api/study/{study_id}.pgn").text

    def export_chapter_pgn(self, study_id: str, chapter_id: str) -> str:
        return self._request("GET", f"/api/study/{study_id}/{chapter_id}.pgn").text

    def export_game_pgn(self, game_id: str) -> str:
        """A game with its annotations (literate = include move-quality text)."""
        params = {"literate": "true", "clocks": "false", "evals": "false", "opening": "true"}
        return self._request("GET", f"/game/export/{game_id}", params=params).text

    def update_chapter_moves(self, study_id: str, chapter_id: str, pgn: str) -> None:
        """Replace a chapter's move tree (comments, variations, arrows). Tags and settings are kept."""
        self._request("POST", f"/api/study/{study_id}/{chapter_id}/moves", data={"pgn": pgn})

    def delete_chapter(self, study_id: str, chapter_id: str) -> None:
        self._request("DELETE", f"/api/study/{study_id}/{chapter_id}")

    def study_url(self, study_id: str) -> str:
        return f"{self.base_url}/study/{study_id}"
