---
name: check-study
description: Check a lesson file or any Lichess study for chess errors (wrong ! / ? marks, wrong quiz answers, unmarked blunders, rejected equal moves) with Stockfish and the Lichess tablebase, and explain the findings in plain language. Use when the user asks to check, verify, review or proofread a study or lesson.
argument-hint: [lesson file or study link] [fix]
---

# Check a study

Target: `$ARGUMENTS`

1. **Get a file.**
   - A lesson file: use it. Nothing given: use the only file in `lessons/`, or ask which one.
   - A study link: `./study fetch <link> -o sources/check-<id>.pgn --overwrite` (works for
     anyone's public study, not just the user's).
2. **Run** `./study check <file>`, then `./study analyze <file> --notes`. Use `--time 0.5` for
   sharp tactical or endgame material.
3. **Explain** in plain language, grouped by chapter. Say what is wrong, why it matters for a
   learner, and the fix you propose (with the engine's better move). Present the `·` notes only
   for quiz/interactive chapters, where they mean "the student gets 'try again' for an equally
   good move". Skip notes for opening practice.
4. **Fix only if asked** (the argument says "fix", or the user agrees). Edit the lesson file, rerun
   check + analyze, then sync with `./study update` for the user's own studies. Someone else's study
   can't be updated; offer to make a corrected copy with `./study create`.
