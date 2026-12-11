/** Pure helpers for inserting Irodori-TTS v5 tags into reading text fields (H-3). */

export type TagSpec = {
  open: string
  close?: string
}

export type InsertTagResult = {
  value: string
  cursor: number
}

/** Matches LineDetail's scoped-tag validation (<whisper>, <emphasis>, <soft>, <fast>, <slow>, <stress>, <forceful>). */
export function isScopedTagSpec(tag: TagSpec): boolean {
  return Boolean(tag.close) || /^<(whisper|emphasis|soft|fast|slow|stress|forceful)>$/.test(tag.open)
}

/**
 * Inserts a free-form tag (`[tag]`) or scoped tag (`<tag>...</tag>`) at the current selection.
 * - Free-form tag: inserts at `selectionStart` without erasing selected text; cursor goes right after the inserted tag.
 * - Scoped tag with a selection (`start < end`): wraps the selected text; cursor goes after the closing tag.
 * - Scoped tag without a selection (`start === end`): inserts open+close at the cursor; cursor goes between them so the user can type inside immediately.
 */
export function insertTagText(
  current: string,
  tag: TagSpec,
  selectionStart?: number | null,
  selectionEnd?: number | null,
): InsertTagResult {
  const len = current.length
  const rawStart = selectionStart ?? len
  const rawEnd = selectionEnd ?? rawStart
  const start = Math.max(0, Math.min(len, rawStart))
  const end = Math.max(start, Math.min(len, rawEnd))
  const selected = current.slice(start, end)
  const close = tag.close ?? ''
  const value = current.slice(0, start) + tag.open + selected + close + current.slice(end)
  const cursor = close
    ? start === end
      ? start + tag.open.length
      : start + tag.open.length + selected.length + close.length
    : start + tag.open.length
  return { value, cursor }
}
