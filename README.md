# Lichess Study Creator

Turns a lesson file (PGN with comments, arrows, side lines) into a Lichess study.
Every move is checked for legality before anything is uploaded.

## Setup

1. Create a token: https://lichess.org/account/oauth/token/create?scopes[]=study:read&scopes[]=study:write&description=Study+Creator
2. `cp .env.example .env`, then paste the token into `.env`
3. `uv venv && uv pip install -r requirements.txt`

## Usage

```bash
.venv/bin/python create_study.py lessons/italian_game.pgn --dry-run      # validate only
.venv/bin/python create_study.py lessons/italian_game.pgn --name "Italian Game: Basics"
.venv/bin/python create_study.py my.pgn --study-id AbCd1234              # add to an existing study
```

`--visibility public|unlisted|private` (default `unlisted`).

## Lesson file format

Standard PGN, one game per chapter. Per-chapter tags:

| Tag | Values |
|---|---|
| `[Event "..."]` | chapter name |
| `[ChapterMode "..."]` | `normal` (default), `gamebook` (interactive lesson), `practice` (vs computer), `conceal` (hide next moves) |
| `[Orientation "..."]` | `white` / `black`; in gamebook mode, the side the student plays |
| `[SetUp "1"]` + `[FEN "..."]` | start from a position (quizzes, endgames) |

Inside moves: `{ comment }`, `( side line )`, `!` `?` `??`, arrows `[%cal Gc4f7,Rg5f7]`,
highlighted squares `[%csl Rf7]` (colors G/R/Y/B).

In **gamebook** chapters the student plays the oriented side. The main line holds the correct moves,
and a side line on a student move works as a "wrong move" with its comment as the hint.

## Limits

64 chapters per study, 30 new studies per day.
