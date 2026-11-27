---
name: update-study
description: Change an existing Lichess study made with this project (edit comments, add/remove/reorder chapters, make chapters interactive, add quizzes, fix errors) and sync it to Lichess. Use when the user asks to change, improve, extend or fix a study.
argument-hint: [lesson file or study link] <what to change>
---

# Update a study

Request: `$ARGUMENTS`

1. **Find the lesson file.** Use the file or link given. Otherwise, if `lessons/` has one file use
   it; if there are several, check `.studies.json` (lesson → study id) or ask which one.
   A study link with no lesson file yet: `./study pull <link> -o lessons/<slug>.pgn`.
2. **Check for website edits first:** `./study update <lesson> --dry-run`.
   If it isn't "Nothing to do" before you've changed anything, the study and the file differ
   (edited on Lichess, or the file was edited locally). Ask the user which version to keep.
   Keeping the website version means `./study pull <study> -o <lesson> --overwrite`.
3. **Make the change** in the lesson file, following the authoring rules in
   `.claude/skills/make-study/SKILL.md` (step 4). New content from a source? Read and verify it
   as in make-study steps 1–2.
4. **Verify:** `./study check <lesson>` then `./study analyze <lesson>` (only the touched chapters
   is fine: `--chapter 3 5`). Aim for 0 errors.
5. **Sync:** `./study update <lesson> --dry-run`, show the plan in a line or two, then
   `./study update <lesson>`. If the plan warns about chapter order, explain it and use
   `--rebuild` only if the user agrees (chapter links change). Use `--prune` when the user removed
   chapters.
6. **Report** what changed, and remind them to reload the open study tab.
