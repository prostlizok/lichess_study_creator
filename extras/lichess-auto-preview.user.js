// ==UserScript==
// @name         Lichess: open interactive lessons in Preview
// @description  For your own studies, clicks "Preview" automatically on every interactive-lesson chapter, so you play it like a student instead of seeing the editor. Click Preview again to edit.
// @version      1.0
// @match        https://lichess.org/study/*
// @grant        none
// @run-at       document-idle
// ==/UserScript==

(() => {
  // Lichess resets Preview on every chapter change, so click once per chapter.
  // If you switch Preview off yourself, it stays off until you change chapter.
  let handledChapter = null;

  const currentChapter = () =>
    document.querySelector('.study__chapters .active')?.getAttribute('data-id') || location.pathname;

  const check = () => {
    // Only study members get this <button>; visitors already see the playable version.
    const preview = document.querySelector('.gamebook-buttons button.preview, button.fbt.preview');
    if (!preview) return;
    const chapter = currentChapter();
    if (chapter === handledChapter) return;
    handledChapter = chapter;
    if (!preview.classList.contains('active')) preview.click();
  };

  new MutationObserver(check).observe(document.body, { childList: true, subtree: true });
  check();
})();
