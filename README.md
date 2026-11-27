# Lichess Study Creator

Turns lesson files (PGN with comments, arrows, side lines and interactive quizzes) into Lichess
studies, and keeps them in sync as you improve them. Every move is checked for legality before
anything is uploaded.

## Setup

1. Create a token: https://lichess.org/account/oauth/token/create?scopes[]=study:read&scopes[]=study:write&description=Study+Creator
2. `cp .env.example .env`, then paste the token into `.env`
3. `uv venv && uv pip install -r requirements.txt`

## Usage

```bash
.venv/bin/python study.py check  lessons/italian_game.pgn                 # validate only
.venv/bin/python study.py create lessons/italian_game.pgn --name "Italian Game: Basics"
.venv/bin/python study.py update lessons/italian_game.pgn --dry-run       # show what would change
.venv/bin/python study.py update lessons/italian_game.pgn                 # apply it
.venv/bin/python study.py pull   https://lichess.org/study/AbCd1234 -o lessons/my_study.pgn
```

`create` remembers which study belongs to which lesson file (in `.studies.json`, not committed),
so `update` needs no study id. For a study made elsewhere, pass `--study <id or URL>` once.

### How `update` works

Chapters are matched **by name** (the `[Event]` tag):

| Plan | Meaning |
|---|---|
| `= unchanged` | nothing to do |
| `~ update` | moves/comments/arrows replaced in place; the chapter link stays the same |
| `! recreate` | mode, orientation or start position changed. The API can't change these in place, so the chapter is re-imported (its link changes and it moves to the end) |
| `+ add` | new chapter, added at the end |
| `- delete` | chapter not in the file (only with `--prune`) |

- `--rebuild` re-imports every chapter in file order (use it to fix ordering; chapter links change).
- `--force` re-uploads every chapter even if unchanged.
- After writing, the script re-downloads the study and verifies it matches the file.

**The lesson file is the source of truth.** If you edit the study on Lichess, run `pull` first,
or the next `update` will overwrite those edits.

## Lesson file format

Standard PGN, one game per chapter. Per-chapter tags:

| Tag | Values |
|---|---|
| `[Event "..."]` | chapter name (must be unique) |
| `[ChapterMode "..."]` | `normal` (default), `gamebook` (interactive lesson), `practice` (vs computer), `conceal` (hide next moves) |
| `[Orientation "..."]` | `white` / `black`; in gamebook mode, the side the student plays (required) |
| `[SetUp "1"]` + `[FEN "..."]` | start from a position (quizzes, endgames) |

Inside moves: `{ comment }`, `( side line )`, `!` `?` `??`, arrows `[%cal Gc4f7,Rg5f7]`,
highlighted squares `[%csl Rf7]` (colors G/R/Y/B).

### Interactive lessons (`gamebook`)

- The student plays the `Orientation` side; the other side's moves play automatically.
- The **main line** holds the correct moves. Comments on them are shown as praise or explanation.
- A **side line on a student move** is an explained mistake: its comment is shown and the student
  retries. The script automatically adds a red arrow for the mistake and a green arrow for the right
  move, unless you drew arrows there yourself.
- Any other wrong move just says "try again". The student can also press *View the solution*.
- **Comment timing:** write comments on the student's moves as usual. On upload, the script moves
  each one onto the opponent's reply. The opponent then answers right away and the comment is
  shown while the student thinks about the next move, instead of Lichess pausing until "Next"
  is clicked. The last move of a line keeps its comment.

### Playing your own lessons (Preview)

Lichess always shows study members the editor; visitors get the playable version. To play your
own lessons, either:
- open the study link in a private window (logged out). Unlisted studies work fine, or
- install `extras/lichess-auto-preview.user.js` with a userscript extension (Tampermonkey or
  Violentmonkey). It clicks **Preview** automatically on each interactive chapter. Click Preview again
  to get back to the editor.

## Limits

64 chapters per study, 30 new studies per day. Chapter order, names and modes can't be changed
through the API (hence `recreate` / `--rebuild`).
