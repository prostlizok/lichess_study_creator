# Lichess Study Creator

Lesson PGN files in `lessons/` → Lichess studies via `study.py` (see README.md for the format).
To build a study from a book, article, PGN or topic, follow the `make-study` skill.

## Commands (from repo root)
- `./study check|analyze <lesson>`: validate moves / check quality with Stockfish + tablebase
- `./study create|update <lesson>`: publish (update shows its plan with `--dry-run`)
- `./study pull <study> -o <lesson>`: download a study (keeps edits made on Lichess)
- `./study position --fen … --moves …`: print a board (verify diagram transcriptions)
- `./study fetch <lichess urls…>`: download studies / practice / games into `sources/`
- `./study merge a.pgn:1-3 b.pgn -o <lesson>`: combine chapters from several files

## Rules
- Never upload a lesson that hasn't passed `check` and `analyze` with zero errors.
- The lesson file is the source of truth; `update` overwrites edits made on the website, so `pull` first if the user edited there.
- Never print or commit `.env` (the Lichess token) or `.studies.json`.
- After changing a study, remind the user to reload open study tabs (open pages don't refresh after API updates).
