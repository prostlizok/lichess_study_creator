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

### Making studies from books, articles and notes

In Claude Code (started in this folder) run:

```
/make-study ~/Books/endgames.pdf pages 40-62, rook endings, beginner
/make-study https://some-site/article-about-the-london-system
/make-study games/my_annotated_games.pgn
/make-study "Lucena and Philidor positions"
```

Claude reads the source and turns diagrams into positions, checking each one. It then writes
`lessons/<slug>.pgn`, runs `check` + `analyze` until clean, and publishes. The full procedure is in
`.claude/skills/make-study/SKILL.md`.

### Collecting and merging sources

```bash
# Lichess studies, single chapters, Practice pages and games → sources/<id>.pgn (lesson format)
.venv/bin/python study.py fetch https://lichess.org/study/AbCd1234
.venv/bin/python study.py fetch https://lichess.org/practice/checkmates/piece-checkmates-i/BJy6fEDf
.venv/bin/python study.py fetch https://lichess.org/AbCdEfGh/black -o sources/game.pgn

# combine chapters from several files (pick chapters with :1-3,5), renumbered, exact duplicates dropped
.venv/bin/python study.py merge sources/a.pgn:1-3 sources/b.pgn lessons/italian_game.pgn:6 -o lessons/mix.pgn
```

Fetched chapters keep `[Source]` (original link) and `[Annotator]` (author) tags for attribution.
`sources/` is not committed, because it holds other people's material. With `/make-study`, you can
give several links at once ("merge these three studies into one, beginner level") and Claude
rewrites them into one consistent lesson rather than a plain merge. Chess.com articles work
like any web page; Chess.com's members-only lessons can't be fetched (no API, and their terms
forbid scraping), but you can paste their moves into the chat.

### Checking chess content

```bash
.venv/bin/python study.py analyze lessons/italian_game.pgn            # Stockfish + Lichess tablebase
.venv/bin/python study.py analyze lessons/italian_game.pgn --notes    # also: equally good moves a quiz rejects
.venv/bin/python study.py position --fen "<FEN>" --moves "1. Rd1+ Kc7"   # print a board (diagram check)
```

`analyze` reports moves marked `!` that are mistakes, `?` marks on moves that are fine, wrong
"correct answers" in interactive lessons, and unmarked blunders. Endgames with ≤7 pieces are checked
against the tablebase, so the result is exact. Needs Stockfish (`brew install stockfish`).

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
