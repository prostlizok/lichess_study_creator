---
name: make-study
description: Turn a chess source (PDF book, web article, PGN file, or rough notes/topic) into a verified Lichess study with explanations, arrows and interactive practice, or extend an existing one. Use when the user gives a source or topic and wants a study, lesson, chapters, quizzes or practice made on Lichess.
argument-hint: <PDF path | URL | PGN path | topic> [wishes: level, side, size, existing lesson file]
---

# Make a Lichess study from a source

Input: `$ARGUMENTS`

The pipeline is: **read source → extract positions & ideas → design lesson → write lesson PGN →
verify (validator + engine/tablebase) → publish → report**. Run every command from the repo root
with `.venv/bin/python`. The format reference is `README.md` ("Lesson file format").
Use the session scratchpad for intermediate files (page images, extracted text, outline).

## 0. Scope

Infer sensible defaults and only ask when the answer really changes the result:
- Level: club player (≈1200–1800) unless told otherwise. Language: the user's language.
- Size: 6–12 chapters per study (hard max 64). For a whole book, ask which chapters/topics first.
- If the user names an existing lesson file or study, extend it (step 6, `update`).

## 1. Read the source

| Source | How |
|---|---|
| PDF with text | `pdfinfo f.pdf` for page count, then `pdftotext -layout -f N -l M f.pdf -`. For big books read the table of contents first, then only the relevant pages. |
| PDF diagrams / scans | `pdftoppm -png -r 120 -f N -l N f.pdf <scratchpad>/p` and Read the PNG (or Read the PDF with `pages`, ≤20 per call). |
| Web page | WebFetch (or the web-fetch agent). Ask for every move sequence, FEN, diagram caption and explanation, with move text **exactly** as written. |
| PGN file | Read it directly; its lines and comments can be reused (still verify). |
| Lichess study / chapter / **Practice** page / game | `study.py fetch <url> [<url>…]` → `sources/<id>.pgn` in lesson format, with comments, arrows, modes, FEN and `[Source]`/`[Annotator]` tags. Works for public and unlisted studies, and private ones the user is a member of. Practice pages are positions without moves (the goal lives outside the PGN), so turn them into `practice` chapters (play vs computer) or gamebook quizzes with a written solution. |
| Chess.com article / blog / web page | WebFetch. Ask for every embedded board's FEN/PGN as well as the text; embedded viewers often carry the PGN in the page data. If boards only exist as images, treat them like diagrams (step 2). |
| Chess.com **lessons** (members-only) | Not accessible: there is no API, and scraping them breaks their terms. Ask the user to paste the moves/positions or an exported PGN, or use the matching free articles. |
| Topic / notes only | Use chess knowledge, but step 5 is the only source of truth for move quality. |

### Several sources → one study

1. Fetch/read every source (`study.py fetch` for Lichess links; others as above).
2. Raw combination when the material is already good: `study.py merge a.pgn:1-3 b.pgn c.pgn:2,5 -o lessons/<slug>.pgn`.
   It renumbers chapters, drops exact duplicates and points out chapters with the same main line.
3. Usually better: use the merged file as raw material and **edit it into one coherent lesson**.
   Order it from simple to hard, combine overlapping chapters (keep the best explanation of
   each idea), make the style and terminology consistent, fill gaps between sources, and add
   practice/quizzes where a source only explains.
4. Keep `[Source]`/`[Annotator]` tags on chapters that come from someone else's study, and credit
   them in the chapter intro ("Adapted from a study by <user>"). Keep merged studies **unlisted or
   private** unless the user owns the material or the authors allow sharing.

Notation conversion: figurine → SAN; Russian Кр=K Ф=Q Л=R С=B К=N; German K D T L S;
descriptive (P-K4) → SAN by replaying from a known position, never by guessing.

## 2. Extract (write an outline in the scratchpad)

For each idea: the principle in one sentence, key positions (FEN), main line, typical mistakes,
and where it came from (page/section).

**Diagram → FEN, carefully:**
1. Transcribe rank 8 → 1, files a → h. Side to move from the text ("White to play"); castling
   rights only if king and rook are on their home squares *and* the text implies it.
2. `study.py position --fen "<FEN>"` and compare the printout square by square with the image
   (use `--flip` if the diagram is shown from Black's side).
3. `study.py position --fen "<FEN>" --moves "<book solution>"`: if any move is illegal, the
   transcription is wrong. Re-read the diagram; never silently "fix" moves to fit.
4. Unreadable diagram → skip it and tell the user which one.

## 3. Design the lesson

Default structure (adapt to the material):
1. **Explanation chapters** (`normal`): the idea with arrows/circles, the main line, typical
   mistakes as side lines with `?`/`??`.
2. **Guided practice** (`gamebook`): the student plays the plan/line themselves.
3. **Quizzes** (`gamebook`, from FEN): 3–6 positions, ideally the source's own exercises, each
   with one clear answer.

Openings start from the initial position; endgames and exercises start from `[FEN]`.
Chapter names: unique, numbered ("1. …"), ≤100 characters.

## 4. Write `lessons/<slug>.pgn`

Content rules:
- Explain **why** (plan, threat, principle, what the opponent wants) in your own words, 1–3
  sentences per comment. Paraphrase the source; never paste long passages.
- First chapter's intro comment credits the source: "Based on <title> by <author>, ch. X."
- Shapes: green = plan / good move, red = threat / danger, yellow = key square; ≤3 per comment.
- Normal chapters: annotate with `!` `?` `??` `!?` `?!`; mark every blunder in the main line.

Interactive (`gamebook`) rules. The script relies on these:
- `[Orientation]` = the student's side, and the **student makes the first move** (for a FEN start,
  the side to move must be the student).
- Root comment = the task: "White to play and win. Hint: …".
- Comment each correct student move with praise + why. Don't move it to the reply yourself:
  the script moves it onto the opponent's reply on upload.
- For each plausible wrong student move, add a side line on that move with a comment explaining
  the refutation in words. Mark **real mistakes** `?`/`??`; leave **acceptable alternatives
  unmarked** with a comment that steers back ("Also good, but here we practise …"). The red/green
  arrows are added automatically.
- Opponent replies: the best or most natural defence.
- The last move's comment wraps up the lesson (it is shown at the end).

## 5. Verify (mandatory, repeat until clean)

```
.venv/bin/python study.py check   lessons/<slug>.pgn
.venv/bin/python study.py analyze lessons/<slug>.pgn          # --notes for quizzes, --time 0.5 for sharp lines
```
- Fix every `✗` error. Fix each `!` warning, or keep it only with a reason you tell the user.
- `--notes` lists equally good moves the student would be told are wrong. In quizzes either pick
  a position with a unique answer or accept those moves via an unmarked side line.
- Engine vs source: the engine (and the tablebase, which is exact for ≤7 pieces) decides what
  is *true*. If it contradicts the source, correct the lesson and tell the user. Where useful the
  comment can say "The book gives X; the engine shows Y is also strong."

## 6. Publish

- New study: `study.py create lessons/<slug>.pgn --name "<Study name>"` (unlisted by default;
  keep book-based studies unlisted or private unless the user asks for public).
- Existing study: `study.py update lessons/<slug>.pgn --dry-run`, show the plan, then run
  without `--dry-run`. If the user edited the study on Lichess, `pull` into the file first.
- More than 64 chapters → split into several lesson files / studies.

## 7. Report

Give the study link, the chapter list with modes, what was verified (engine/tablebase), any
corrections to the source, skipped diagrams, and remind the user to reload open study tabs.
For their own studies, Lichess opens interactive chapters in the editor: click **Preview**, or
use `extras/lichess-auto-preview.user.js`.
