---
name: merge-studies
description: Combine several sources (Lichess studies, chapters, Practice pages, games, articles, PGN files) into ONE coherent, verified Lichess study. Use when the user gives two or more sources to merge or combine.
argument-hint: <link or file> <link or file> … [study name, level, "just combine", existing lesson to add to]
---

# Merge sources into one study

Sources and wishes: `$ARGUMENTS`

Follow the `make-study` skill (`.claude/skills/make-study/SKILL.md`) for all authoring and
verification rules. Here are the merge-specific steps:

1. **Collect.** Put all Lichess links into one fetch:
   `./study fetch <url> <url> … -o sources/<slug>-raw.pgn`.
   Read other sources (articles, PDFs, files) as in make-study step 1.
2. **Inventory.** Tell the user in a few lines what each source contains (chapters, topics,
   overlaps, level) and the order you plan. Ask only if the sources clearly don't fit together.
3. **Combine.**
   - If the user said "just combine" / "as is":
     `./study merge sources/<slug>-raw.pgn[:chapters] … -o lessons/<slug>.pgn`.
   - Otherwise (default), **rewrite** into `lessons/<slug>.pgn`: order from simple to hard,
     combine overlapping chapters (keep the best explanation of each idea), make style and terms
     consistent, fill gaps, and add guided practice and quizzes where sources only explain.
   - Keep `[Source]`/`[Annotator]` tags on adapted chapters and credit authors in the chapter intro.
   - Adding to an existing lesson: edit that file instead of creating a new one.
4. **Verify.** `./study check` then `./study analyze` (`--notes` for quizzes) until there are
   0 errors; fix or justify warnings.
5. **Publish.** `./study create lessons/<slug>.pgn --name "<name>"` (unlisted). For an existing
   lesson, use `./study update … --dry-run` and then `update`. Max 64 chapters, so split if needed.
6. **Report.** Give the link, the chapter list, which source each part came from, and anything
   corrected or dropped.
