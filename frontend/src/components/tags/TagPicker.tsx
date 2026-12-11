import { useEffect, useId, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { useI18n } from '../../i18n'
import { Item, Menu, Sep } from '../ui/Menu'
import { insertTagText } from './insertTag'
import { QUICK_FREE_TAGS, QUICK_SCOPED_TAGS, type TagEntry } from './tagData'
import { TagSheet } from './TagSheet'

export type TagPickerProps = {
  targetRef: RefObject<HTMLTextAreaElement | HTMLInputElement | null>
  value: string
  onChange: (next: string) => void
  variant?: 'button' | 'chips'
}

type RegisteredTarget = {
  getElement: () => HTMLTextAreaElement | HTMLInputElement | null
  insert: (tag: TagEntry) => void
}

let lastFocusedTarget: RegisteredTarget | null = null

/**
 * Tag insertion control for reading inputs (H-3).
 * - variant="button" (default): compact "タグ ▾" menu with popular tags + "タグの早見表を開く…"
 * - variant="chips": horizontal strip of quick-insert tag chips + "早見表…" button
 */
export function TagPicker({ targetRef, value, onChange, variant = 'button' }: TagPickerProps) {
  const { locale, t } = useI18n()
  const menuId = useId()
  const [sheetOpen, setSheetOpen] = useState(false)
  const [sheetSide, setSheetSide] = useState<'left' | 'right'>('right')
  // Q-11b: open the sheet on the side away from the field, so the field stays visible while inserting.
  const openSheet = () => {
    const box = targetRef.current?.getBoundingClientRect()
    setSheetSide(box && box.left + box.width / 2 > window.innerWidth / 2 ? 'left' : 'right')
    setSheetOpen(true)
  }
  const valueRef = useRef(value)
  valueRef.current = value
  const onChangeRef = useRef(onChange)
  onChangeRef.current = onChange
  const lastSelectionRef = useRef<{ start: number; end: number } | null>(null)
  const pendingCursorRef = useRef<{ cursor: number; expected: string } | null>(null)

  const insertIntoSelf = (tag: TagEntry) => {
    const el = targetRef.current
    const current = valueRef.current
    const start = el?.selectionStart ?? lastSelectionRef.current?.start ?? current.length
    const end = el?.selectionEnd ?? lastSelectionRef.current?.end ?? start
    const { value: next, cursor } = insertTagText(current, tag, start, end)
    pendingCursorRef.current = { cursor, expected: next }
    lastSelectionRef.current = { start: cursor, end: cursor }
    onChangeRef.current(next)
  }

  const registrationRef = useRef<RegisteredTarget>({
    getElement: () => null,
    insert: () => undefined,
  })
  registrationRef.current.getElement = () => targetRef.current
  registrationRef.current.insert = insertIntoSelf

  useEffect(() => {
    const el = targetRef.current
    if (!el) return
    const recordSelection = () => {
      if (el.selectionStart !== null && el.selectionEnd !== null) {
        lastSelectionRef.current = { start: el.selectionStart, end: el.selectionEnd }
      }
    }
    const onFocus = () => {
      lastFocusedTarget = registrationRef.current
      recordSelection()
    }
    el.addEventListener('focus', onFocus)
    el.addEventListener('select', recordSelection)
    el.addEventListener('keyup', recordSelection)
    el.addEventListener('mouseup', recordSelection)
    el.addEventListener('input', recordSelection)
    return () => {
      el.removeEventListener('focus', onFocus)
      el.removeEventListener('select', recordSelection)
      el.removeEventListener('keyup', recordSelection)
      el.removeEventListener('mouseup', recordSelection)
      el.removeEventListener('input', recordSelection)
      if (lastFocusedTarget === registrationRef.current) lastFocusedTarget = null
    }
  }, [targetRef])

  useLayoutEffect(() => {
    const pending = pendingCursorRef.current
    const el = targetRef.current
    if (!pending || !el) return
    if (el.value !== pending.expected) return
    pendingCursorRef.current = null
    el.focus()
    el.setSelectionRange(pending.cursor, pending.cursor)
  }, [value, targetRef])

  const insertFromSheet = (tag: TagEntry) => {
    // Prefer the most recently focused registered reading input when it is still mounted
    // and shares the same modal dialog scope (e.g. RereadDialog vs page).
    const selfEl = targetRef.current
    const activeEl = lastFocusedTarget?.getElement() ?? null
    const selfModal = selfEl?.closest('dialog[open]') ?? null
    const activeModal = activeEl?.closest('dialog[open]') ?? null
    if (lastFocusedTarget && activeEl?.isConnected && selfModal === activeModal) {
      lastFocusedTarget.insert(tag)
    } else {
      insertIntoSelf(tag)
    }
  }

  const descOf = (tag: TagEntry) => (locale === 'en' ? tag.descEn : tag.descJa)

  if (variant === 'chips') {
    const chips = [...QUICK_SCOPED_TAGS.slice(0, 3), ...QUICK_FREE_TAGS]
    return (
      <>
        <div className="tag-chips" role="group" aria-label={t('tags.picker.chipsLabel')}>
          {chips.map((tag) => (
            <button
              key={tag.id}
              type="button"
              className="btn small tag-chip"
              title={`${tag.display} — ${descOf(tag)}`}
              onClick={() => insertIntoSelf(tag)}
            >
              {tag.display}
            </button>
          ))}
          <button
            type="button"
            className="btn small"
            onClick={openSheet}
          >
            {t('tags.picker.sheetShort')}
          </button>
        </div>
        <TagSheet open={sheetOpen} side={sheetSide} onClose={() => setSheetOpen(false)} onInsert={insertFromSheet} />
      </>
    )
  }

  return (
    <>
      <Menu
        id={`tag-menu-${menuId}`}
        triggerClassName="btn small"
        label={t('work.tag')}
        title={t('tags.picker.hint')}
        trigger={`${t('work.tag')} ▾`}
      >
        <div className="cap" aria-hidden="true">{t('tags.picker.scoped')}</div>
        {QUICK_SCOPED_TAGS.map((tag) => (
          <Item key={tag.id} hint={descOf(tag)} onClick={() => insertIntoSelf(tag)}>
            <code className="tag">{tag.display}</code>
          </Item>
        ))}
        <Sep />
        <div className="cap" aria-hidden="true">{t('tags.picker.free')}</div>
        {QUICK_FREE_TAGS.map((tag) => (
          <Item key={tag.id} hint={descOf(tag)} onClick={() => insertIntoSelf(tag)}>
            <code className="tag">{tag.display}</code>
          </Item>
        ))}
        <Sep />
        <Item onClick={openSheet}>{t('tags.picker.openSheet')}</Item>
      </Menu>
      <TagSheet open={sheetOpen} side={sheetSide} onClose={() => setSheetOpen(false)} onInsert={insertFromSheet} />
    </>
  )
}
