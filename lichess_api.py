"""Minimal Lichess Studies API client.

Docs: https://lichess.org/api#tag/Studies
Token needs the `study:write` scope (and `study:read` to export private studies).
"""

from __future__ import annotations

import re
import time

import requests

BASE_URL = "https://lichess.org"
USER_AGENT = "lichess-study-creator/0.1 (personal study generator)"


class LichessError(RuntimeError):
    pass


class LichessClient:
    def __init__(self, token: str, base_url: str = BASE_URL):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update(
            {"Authorization": f"Bearer {token}", "User-Agent": USER_AGENT}
        )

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
        """Import PGN as new chapter(s). mode: None (normal), 'practice', 'conceal' or 'gamebook'."""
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

    def chapter_ids(self, study_id: str) -> list[tuple[str, str]]:
        """Return [(chapter_id, chapter_name)] by exporting the study PGN."""
        pgn = self._request("GET", f"/api/study/{study_id}.pgn").text
        ids = re.findall(r'\[ChapterURL "[^"]*/study/[^/"]+/([^/"]+)"\]', pgn)
        names = re.findall(r'\[ChapterName "([^"]*)"\]', pgn)
        return list(zip(ids, names)) if len(ids) == len(names) else [(i, "") for i in ids]

    def delete_chapter(self, study_id: str, chapter_id: str) -> None:
        self._request("DELETE", f"/api/study/{study_id}/{chapter_id}")

    def study_url(self, study_id: str) -> str:
        return f"{self.base_url}/study/{study_id}"
