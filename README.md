# Lichess Study Creator

Turn chess books, articles, Lichess studies, games and your own notes into **Lichess studies**
with explanations, arrows, and playable lessons and quizzes, and keep improving them afterwards.

- **Create** studies from lesson files (PGN), or let Claude write them from a source with `/make-study`.
- **Interactive lessons**: the student plays the moves. A wrong move gets an explanation plus a
  red/green arrow, and the opponent replies automatically.
- **Verify everything**: every move is checked for legality, and move quality with Stockfish and the
  Lichess endgame tablebase.
- **Update** existing studies in place, and **pull** edits made on the website back into the file.
- **Fetch & merge** Lichess studies, Practice pages and games into one course.

---

## Contents

1. [Quick start](#quick-start)
2. [Commands](#commands)
3. [Workflows](#workflows)
4. [Supported sources](#supported-sources)
5. [Lesson file format](#lesson-file-format)
6. [Quality checks](#quality-checks)
7. [How `update` works](#how-update-works)
8. [Playing your own lessons](#playing-your-own-lessons)
9. [Project structure](#project-structure)
10. [Limits](#limits)
11. [Troubleshooting](#troubleshooting)

---

## Quick start

**Requirements:** macOS or Linux, Python 3.10+, [uv](https://docs.astral.sh/uv/),
[Claude Code](https://claude.com/claude-code) for the slash commands.

```bash
# 1. Install dependencies
uv venv && uv pip install -r requirements.txt
brew install stockfish        # move-quality checks (`analyze`)
brew install poppler          # optional: reading PDF books (pdftotext / pdftoppm)

# 2. Lichess token: create one with the study permissions…
#    https://lichess.org/account/oauth/token/create?scopes[]=study:read&scopes[]=study:write&description=Study+Creator
#    …then put it in .env (never commit this file)
cp .env.example .env          # and replace the placeholder with your token (lip_…)

# 3. Publish the example lesson
./study create lessons/italian_game.pgn --name "Italian Game: Basics"
```

The last command prints the study link. It is **unlisted** by default: only people with the link
can see it.

---

## Commands

### In Claude Code

Start Claude Code **in this folder** (`claude`), then type a command followed by what you want in
plain words:

| Command | What it does | Example |
|---|---|---|
| `/make-study` | Reads a source, writes a lesson, checks it and publishes | `/make-study ~/Books/endgames.pdf pages 40-62, beginner` |
| `/merge-studies` | Combines several sources into one coherent study | `/merge-studies https://lichess.org/study/AAA https://lichess.org/study/BBB "Rook endgames"` |
| `/update-study` | Changes an existing study and syncs it | `/update-study add a quiz about the Evans Gambit` |
| `/check-study` | Checks any study for chess errors, explains them in plain words | `/check-study https://lichess.org/study/AbCd1234` |

More examples:

```
/make-study https://www.chess.com/article/view/some-article-about-the-london-system
/make-study games/my_annotated_games.pgn, make 5 quizzes from the critical moments
/make-study "Lucena and Philidor positions", 8 chapters, play as White
/merge-studies <link> <link> just combine
/update-study make chapter 3 interactive
/check-study lessons/italian_game.pgn fix
```

The detailed instructions Claude follows are in `.claude/skills/*/SKILL.md`.

### In the terminal

`./study` is a shortcut for `.venv/bin/python study.py` and works from any folder.

| Command | Does |
|---|---|
| `./study check <lesson>` | Validates the file: legal moves, valid positions, correct tags. No network needed |
| `./study analyze <lesson>` | Checks move quality with Stockfish and the tablebase |
| `./study create <lesson> --name "…"` | Publishes the file as a new study |
| `./study update <lesson>` | Syncs changes into the existing study (`--dry-run` shows the plan) |
| `./study pull <link> -o <lesson>` | Downloads a study into a lesson file |
| `./study fetch <links…>` | Downloads Lichess studies / Practice pages / games into `sources/` |
| `./study merge a.pgn:1-3 b.pgn -o <lesson>` | Combines chapters from several files |
| `./study position --fen "…" --moves "…"` | Prints a board (to verify a diagram or a line) |

<details>
<summary><b>All options</b></summary>

| Command | Options |
|---|---|
| `check` | `--show-pgn` prints the cleaned PGN of each chapter |
| `create` | `--name`, `--visibility public\|unlisted\|private` (default unlisted), `--dry-run`, `--show-pgn` |
| `update` | `--study <id or link>` (needed once for a study not created here), `--dry-run`, `--prune` (delete chapters not in the file), `--rebuild` (recreate all chapters in file order), `--force` (re-upload unchanged chapters) |
| `analyze` | `--notes` (also list equally good moves a quiz would reject), `--time 0.5` (engine seconds per position, default 0.2), `--chapter 3 5`, `--no-tablebase` |
| `pull` | `-o <file>` (required), `--overwrite` |
| `fetch` | `-o <file>` (default `sources/<id>.pgn`), `--overwrite` |
| `merge` | `-o <file>` (required), `--no-renumber`, `--overwrite`. Pick chapters with `file.pgn:1-3,5` |
| `position` | `--fen`, `--moves "1. e4 e5 2. Nf3"`, `--flip` (Black's view) |

</details>

---

## Workflows

### Make a study from a book, article or topic

```
/make-study ~/Books/endgames.pdf pages 40-62, rook endings, beginner
```

Claude then:
1. **Reads** the source: PDF text and page images, web pages, PGN files, or its own knowledge for a topic.
2. **Turns diagrams into positions** and checks each one. The board is printed back for comparison,
   and the book's own solution must be legal from that position. Unreadable diagrams are skipped
   and reported, never guessed.
3. **Designs the lesson:** explanation chapters → guided practice → quizzes.
4. **Writes** `lessons/<name>.pgn`, in its own words with credit to the source.
5. **Verifies** with `check` + `analyze` until there are 0 errors. If the engine contradicts the
   book, the lesson is corrected and you are told.
6. **Publishes** and reports the link and any corrections.

### Merge several sources into one study

```
/merge-studies https://lichess.org/study/AAA https://lichess.org/study/BBB "Rook endgames, beginner"
```

By default Claude **rewrites** the material into one consistent course: ordered from simple to
hard, overlaps combined, gaps filled, quizzes added. Add `just combine` to keep the chapters as
they are. By hand:

```bash
./study fetch https://lichess.org/study/AAA https://lichess.org/study/BBB -o sources/rooks.pgn
./study merge sources/rooks.pgn:1-4,7 lessons/italian_game.pgn:6 -o lessons/rooks.pgn
./study check lessons/rooks.pgn && ./study analyze lessons/rooks.pgn
./study create lessons/rooks.pgn --name "Rook endgames"
```

`merge` renumbers chapters, drops exact duplicates and points out chapters with the same main
line (to combine by hand).

### Improve an existing study

Edit `lessons/<name>.pgn` (or ask `/update-study …`), then:

```bash
./study update lessons/italian_game.pgn --dry-run   # what will change
./study update lessons/italian_game.pgn             # apply + verify
```

**Reload the study tab afterwards.** Open pages don't refresh after changes made through the API.

> **The lesson file is the master copy.** If you edited the study on lichess.org, download it
> first or the next `update` will overwrite those edits:
> `./study pull https://lichess.org/study/<id> -o lessons/<name>.pgn --overwrite`

### Check a study (yours or anyone's)

```
/check-study https://lichess.org/study/AbCd1234
```

or `./study fetch <link> -o sources/x.pgn && ./study analyze sources/x.pgn --notes`.

---

## Supported sources

| Source | Supported | How |
|---|---|---|
| PDF books (text or scanned) | ✅ | `/make-study`: text is extracted, and diagrams are read from page images and verified |
| Web articles (Chess.com, blogs, …) | ✅ | `/make-study <url>`: text plus positions and moves from embedded boards |
| PGN files, your notes, a topic | ✅ | `/make-study <file or "topic">` |
| Lichess studies & chapters | ✅ | `./study fetch` keeps comments, arrows, modes and positions. Public, unlisted, or private if you're a member |
| Lichess Practice | ✅ | `./study fetch`: positions only (the goal isn't in the PGN). Claude turns them into practice chapters or quizzes |
| Lichess games | ✅ | `./study fetch https://lichess.org/<id>[/black]` |
| Chess.com lessons | ❌ | Members-only, no API, and their terms forbid scraping. Paste the moves into the chat instead |

Fetched material goes to `sources/` (not committed). Chapters keep `[Source]` (original link) and
`[Annotator]` (author) tags, and Claude credits authors in the chapter text. Keep studies built
from other people's material **unlisted or private** unless you have permission to share them.

---

## Lesson file format

A lesson file is ordinary PGN: **one game = one chapter.**

| Tag | Values |
|---|---|
| `[Event "…"]` | Chapter name. Must be unique (used to match chapters on `update`), ≤100 characters |
| `[ChapterMode "…"]` | `normal` (default, analysis), `gamebook` (interactive lesson), `practice` (play vs computer), `conceal` (hide next moves) |
| `[Orientation "…"]` | `white` / `black`. For `gamebook`: the side the student plays (required) |
| `[SetUp "1"]` + `[FEN "…"]` | Start from a position (endgames, quizzes) |
| `[Source "…"]`, `[Annotator "…"]` | Optional attribution (added by `fetch` / `pull`) |

Inside the moves:

| Syntax | Meaning |
|---|---|
| `{ text }` | Comment / explanation |
| `( 3. Bb5 … )` | Side line (alternative or mistake) |
| `!` `!!` `?` `??` `!?` `?!` | Move marks (stored as `$1`, `$3`, `$2`, `$4`, `$5`, `$6`) |
| `[%cal Gc4f7,Rg5f7]` | Arrows, inside a comment |
| `[%csl Rf7,Ye5]` | Highlighted squares, inside a comment |

Colors: **G**reen = good idea / plan, **R**ed = threat / mistake, **Y**ellow = key square, **B**lue.

### Interactive lessons (`gamebook`)

```pgn
[Event "6. Quiz: punish the mistake"]
[Orientation "white"]
[ChapterMode "gamebook"]
[SetUp "1"]
[FEN "r1bqkb1r/ppp2ppp/2n5/3np1N1/2B5/8/PPPP1PPP/RNBQK2R w KQkq - 0 6"]

{ Black just played 5...Nxd5?. Punish it! Hint: look at f7. }
6. Nxf7! { Correct! The knight forks the queen and the rook. }
  ( 6. d4 { Also strong, but find the famous sacrifice! } )
6... Kxf7 7. Qf3+ { Check, and the d5 knight is attacked. } 7... Ke6
8. Nc3 { Perfect! Three attackers on the pinned knight. }
```

| Rule | Why |
|---|---|
| The **student moves first**: `Orientation` = side to move | Lichess plays the other side automatically |
| First comment (before any move) = the task | Shown at the start |
| **Main line** = the correct moves | Played or expected in order |
| Comment on a correct move = praise + why | On upload it's moved onto the opponent's reply, so the opponent answers right away and the comment shows while the student thinks. There's no "Next" pause |
| **Side line on a student move** = a wrong move with explanation | Comment is shown, then the student retries. A **red arrow (your move) + green arrow (right move)** is added automatically |
| Mark real mistakes `?` / `??`; leave acceptable alternatives unmarked ("Also good, but…") | `analyze` checks the marks are fair |
| Last move's comment = summary | Shown at the end of the chapter |

Any wrong move without a side line just shows "try again". The student can also press
**View the solution** for a green arrow.

---

## Quality checks

| | `check` | `analyze` |
|---|---|---|
| Legal moves, valid positions | ✅ | (runs `check` first) |
| Tags, unique names, arrow syntax | ✅ | |
| Interactive lesson setup (orientation, who moves first) | ✅ | |
| Move **quality** | | ✅ Stockfish, plus the Lichess tablebase for ≤7 pieces (exact) |
| Needs | nothing | Stockfish + internet for the tablebase |

`analyze` reports:

| Mark | Meaning |
|---|---|
| `✗` error | A move marked `!` that's a mistake; a `?` on the best move; an interactive lesson whose "correct" answer is a mistake |
| `!` warning | A `?` on a move that's almost as good as the best; an unmarked blunder in a main line; a clearly bad side line in a lesson that isn't marked `?` |
| `·` note (`--notes`) | An equally good move that a quiz would answer with "try again". Matters for quizzes, not for opening practice |

Move quality is measured in win chance (the same scale Lichess uses), so small differences in
won positions don't count. Use `--time 0.5` or more for sharp tactics.

---

## How `update` works

Chapters are matched **by name**:

| Plan | Meaning |
|---|---|
| `= unchanged` | Nothing to do |
| `~ update` | Moves / comments / arrows replaced **in place**. The chapter link stays the same |
| `! recreate` | Mode, side or starting position changed. The API can't change these, so the chapter is re-imported (new link, moved to the end) |
| `+ add` | New chapter, added at the end |
| `- delete` | Chapter not in the file (only with `--prune`) |
| `? not in file` | Kept, because `--prune` was not given |

- If the result would be in a different order than the file, you get a warning. `--rebuild`
  re-imports all chapters in file order (the study link stays, chapter links change).
- After writing, the study is downloaded again and compared with the file (`✓ verified`).
- Which study belongs to which file is remembered in `.studies.json` (not committed).
  For a study created elsewhere, pass `--study <link>` once.

---

## Playing your own lessons

Lichess shows study **members** (you) the lesson **editor**. Visitors always get the playable
version. To play your own lessons:

- click **Preview** under the board (Lichess switches it off when you change chapter), or
- open the study link in a **private window**: unlisted studies open without logging in, or
- install [`extras/lichess-auto-preview.user.js`](extras/lichess-auto-preview.user.js) with
  Tampermonkey or Violentmonkey. It clicks Preview automatically on each interactive chapter.

---

## Project structure

```
study                     ./study shortcut
study.py                  command-line tool (check, create, update, analyze, fetch, merge, pull, position)
lichess_api.py            Lichess API client (studies, chapters, games)
pgn_tools.py              lesson parsing, validation, change detection, lesson transformations
analysis.py               Stockfish + tablebase move-quality checks
lessons/                  your lesson files (the master copies of your studies)
sources/                  fetched material (not committed)
extras/                   lichess-auto-preview userscript
.claude/skills/           /make-study, /merge-studies, /update-study, /check-study
CLAUDE.md                 project rules for Claude Code
.env                      your Lichess token (not committed)
.studies.json             lesson file → study id (not committed)
```

---

## Limits

- 64 chapters per study, 30 new studies per day (Lichess).
- The API can't rename, reorder or change the mode/side/starting position of a chapter in place,
  hence `recreate` and `--rebuild`.
- Gamebook hints ("Get a hint") and "any other wrong move" texts can't be set through the API.
  Use side lines with comments instead.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `zsh: event not found` | You typed a command starting with `!` in a normal terminal. `!` only works inside the Claude Code prompt, so drop it |
| Changes don't show on Lichess | Reload the study tab |
| An interactive chapter looks like plain analysis | You're the owner: click **Preview** (see [Playing your own lessons](#playing-your-own-lessons)) |
| `401 Unauthorized` | Token missing or without `study:write`. Check `.env` |
| `rate limited (429)` | The tool waits and retries automatically |
| `Stockfish not found` | `brew install stockfish` |
| `Which study?` on update | Pass `--study <link>` once; it's remembered |
| Order warning after `update` | Run `./study update <lesson> --rebuild` if the order matters |
| Slash commands missing in Claude Code | Start Claude Code inside this folder, in a new session |
