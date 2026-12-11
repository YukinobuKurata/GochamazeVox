import { useEffect, useId, useRef, useState } from 'react'
import { useI18n } from '../../i18n'
import {
  DELIVERY_EXAMPLES,
  FREE_TAGS,
  SCOPED_TAGS,
  TAG_CSV_URL,
  TAG_EXAMPLES_URL,
  type DeliveryExample,
  type TagEntry,
} from './tagData'

export type TagSheetProps = {
  open: boolean
  onClose: () => void
  /** When provided, tag rows show an "Insert" button alongside "Copy". Omitted when opened from Help. */
  onInsert?: (tag: TagEntry) => void
  /** Which side of the window the sheet sits on, so it does not cover the field it fills (Q-11b). Default right. */
  side?: 'left' | 'right'
}

let closeActiveSheet: (() => void) | null = null

function matchesTag(tag: TagEntry, q: string): boolean {
  if (!q) return true
  return [tag.display, tag.open, tag.descJa, tag.descEn, tag.tipJa ?? '', tag.tipEn ?? '']
    .some((part) => part.toLocaleLowerCase().includes(q))
}

function matchesExample(ex: DeliveryExample, q: string): boolean {
  if (!q) return true
  return [ex.labelJa, ex.labelEn, ex.styleJa, ex.styleEn, ex.reading, ex.noteJa, ex.noteEn]
    .some((part) => part.toLocaleLowerCase().includes(q))
}

/**
 * Non-modal tag cheat sheet panel (H-1, H-2, Q-17).
 * Uses <dialog popover="manual"> (Modern Web Guidance dialog Rule 2) so it sits in the top layer
 * on the right without blocking editing in the reading field behind it.
 */
export function TagSheet({ open, onClose, onInsert, side = 'right' }: TagSheetProps) {
  const { locale, t } = useI18n()
  const titleId = useId()
  const dialogRef = useRef<HTMLDialogElement>(null)
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  const [query, setQuery] = useState('')
  const [copiedKey, setCopiedKey] = useState<string | null>(null)
  const copyTimer = useRef<number | undefined>(undefined)

  useEffect(() => {
    if (!open) return
    const closeSelf = () => closeRef.current()
    if (closeActiveSheet && closeActiveSheet !== closeSelf) closeActiveSheet()
    closeActiveSheet = closeSelf
    const el = dialogRef.current
    if (el) {
      let shown = false
      try { shown = el.matches(':popover-open') } catch { /* jsdom */ }
      if (!shown) {
        try { el.showPopover?.() } catch { /* already open or unsupported */ }
      }
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.isComposing) return
      event.preventDefault()
      event.stopPropagation()
      closeRef.current()
    }
    window.addEventListener('keydown', onKeyDown, true)
    return () => {
      window.removeEventListener('keydown', onKeyDown, true)
      if (closeActiveSheet === closeSelf) closeActiveSheet = null
      try { el?.hidePopover?.() } catch { /* ignore */ }
    }
  }, [open])

  useEffect(() => () => window.clearTimeout(copyTimer.current), [])

  if (!open) return null

  const normalized = query.trim().toLocaleLowerCase()
  const scoped = SCOPED_TAGS.filter((tag) => matchesTag(tag, normalized))
  const free = FREE_TAGS.filter((tag) => matchesTag(tag, normalized))
  const examples = DELIVERY_EXAMPLES.filter((ex) => matchesExample(ex, normalized))
  const hasMatches = scoped.length > 0 || free.length > 0 || examples.length > 0

  const copyText = (key: string, text: string) => {
    const write = navigator.clipboard?.writeText
    if (write) {
      void write.call(navigator.clipboard, text).catch(() => undefined)
    }
    setCopiedKey(key)
    window.clearTimeout(copyTimer.current)
    copyTimer.current = window.setTimeout(() => setCopiedKey(null), 1800)
  }

  const renderRow = (tag: TagEntry) => {
    const desc = locale === 'en' ? tag.descEn : tag.descJa
    const tip = locale === 'en' ? tag.tipEn : tag.tipJa
    const copied = copiedKey === tag.id
    return (
      <div className="tagrow" key={tag.id}>
        <code className="tag">{tag.display}</code>
        <span className="tagdesc">
          {desc}
          {tip && <span className="tip">{tip}</span>}
        </span>
        <span className="tagact">
          {onInsert && (
            <button className="btn small" type="button" onClick={() => onInsert(tag)}>
              {t('tags.insert')}
            </button>
          )}
          <button className="btn small" type="button" onClick={() => copyText(tag.id, tag.copyText)}>
            {copied ? t('tags.copied') : t('tags.copy')}
          </button>
        </span>
      </div>
    )
  }

  return (
    <dialog
      ref={dialogRef}
      className="tag-sheet"
      data-side={side}
      popover="manual"
      aria-labelledby={titleId}
    >
      <div className="dhead tag-sheet-head">
        <h2 id={titleId}>{t('tags.sheet.title')}</h2>
        <span className="spacer" />
        <button
          className="btn icon"
          type="button"
          aria-label={t('tags.sheet.close')}
          onClick={onClose}
        >
          ✕
        </button>
      </div>
      <div className="tag-sheet-search">
        <input
          type="search"
          autoComplete="off"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t('tags.sheet.search')}
          aria-label={t('tags.sheet.search')}
        />
        <span className="tag-sheet-hint">
          {onInsert ? t('tags.sheet.hint.insert') : t('tags.sheet.hint.copy')}
        </span>
      </div>
      <div className="tag-sheet-body">
        {!hasMatches && <div className="empty-note">{t('tags.sheet.noResults')}</div>}

        {scoped.length > 0 && (
          <section aria-label={t('tags.sheet.scoped')}>
            <div className="tagsec">{t('tags.sheet.scoped')}</div>
            {scoped.map(renderRow)}
          </section>
        )}

        {free.length > 0 && (
          <section aria-label={t('tags.sheet.free')}>
            <div className="tagsec">{t('tags.sheet.free')}</div>
            {free.map(renderRow)}
          </section>
        )}

        {examples.length > 0 && (
          <section aria-label={t('tags.sheet.examples')}>
            <div className="tagsec">{t('tags.sheet.examples')}</div>
            <div className="tag-examples">
              {examples.map((ex) => {
                const label = locale === 'en' ? ex.labelEn : ex.labelJa
                const styleText = locale === 'en' ? ex.styleEn : ex.styleJa
                const note = locale === 'en' ? ex.noteEn : ex.noteJa
                const styleKey = `${ex.id}:style`
                const readingKey = `${ex.id}:reading`
                return (
                  <div className="tag-example" key={ex.id}>
                    <div className="tag-example-head">
                      <strong>{label}</strong>
                      <span className="b">{note}</span>
                    </div>
                    <div className="tag-example-row">
                      <span className="tag-example-k">{t('tags.sheet.examples.style')}</span>
                      <span className="tag-example-v">{styleText}</span>
                      <button
                        className="btn small"
                        type="button"
                        onClick={() => copyText(styleKey, styleText)}
                      >
                        {copiedKey === styleKey ? t('tags.copied') : t('tags.copy')}
                      </button>
                    </div>
                    <div className="tag-example-row">
                      <span className="tag-example-k">{t('tags.sheet.examples.reading')}</span>
                      <code className="tag-example-v tag-example-code">{ex.reading}</code>
                      <button
                        className="btn small"
                        type="button"
                        onClick={() => copyText(readingKey, ex.reading)}
                      >
                        {copiedKey === readingKey ? t('tags.copied') : t('tags.copy')}
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          </section>
        )}

        <section className="tag-cautions" aria-label={t('tags.sheet.cautions')}>
          <div className="tagsec tagsec-warn">{t('tags.sheet.cautions')}</div>
          <ul>
            <li>{t('tags.sheet.caution.whisper')}</li>
            <li>{t('tags.sheet.caution.giggle')}</li>
            <li>{t('tags.sheet.caution.hushed')}</li>
            <li>{t('tags.sheet.caution.japanese')}</li>
            <li>{t('tags.sheet.caution.stylePair')}</li>
            <li>{t('tags.sheet.caution.refPull')}</li>
            <li>{t('tags.sheet.caution.strength')}</li>
          </ul>
        </section>
      </div>
      <div className="dfoot tag-sheet-foot">
        <div>
          {t('tags.sheet.source.prefix')}
          <a href={TAG_CSV_URL} target="_blank" rel="noopener noreferrer">
            {t('tags.sheet.source.csv')}
          </a>
          {t('tags.sheet.source.csvMeta')}
          <a href={TAG_EXAMPLES_URL} target="_blank" rel="noopener noreferrer">
            {t('tags.sheet.source.examples')}
          </a>
          {t('tags.sheet.source.examplesMeta')} {t('tags.sheet.closing')}
        </div>
      </div>
    </dialog>
  )
}
