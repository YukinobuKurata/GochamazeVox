import { useEffect, useId, useRef, useState } from 'react'
import { generation, lines as linesApi, type Line, type Take } from '../../api/work'
import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { AddWordDialog } from '../dictionary/AddWordDialog'
import { Dialog } from '../ui/Dialog'
import { TagPicker } from '../tags/TagPicker'
import { takeLabel } from './format'

function isTakeCount(n: number): boolean {
  return Number.isInteger(n) && n >= 1 && n <= 200
}

export function RereadDialog({
  open,
  line,
  take,
  onClose,
  onLineChanged,
}: {
  open: boolean
  line: Line | null
  take: Take | null
  onClose: () => void
  onLineChanged?: () => void
}) {
  const { t } = useI18n()
  const work = useWork()
  const [reading, setReading] = useState('')
  const [countDraft, setCountDraft] = useState('5')
  const [busy, setBusy] = useState(false)
  const [confirmOver, setConfirmOver] = useState(false)
  const [selectedWord, setSelectedWord] = useState('')
  const [wordToAdd, setWordToAdd] = useState('')
  const areaRef = useRef<HTMLTextAreaElement>(null)
  const addWordButton = useRef<HTMLButtonElement>(null)
  const readingId = useId()
  const countId = useId()

  // Initialize only when opening for a line/take so background reloads never overwrite typing.
  useEffect(() => {
    if (!open || !line) return
    setReading(line.reading || line.text)
    setCountDraft(String(work.takeCount))
    setBusy(false)
    setConfirmOver(false)
    setSelectedWord('')
    setWordToAdd('')
  }, [open, line?.id, take?.id]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!line) return null

  const count = Number(countDraft)
  const validCount = /^\d+$/.test(countDraft.trim()) && isTakeCount(count)
  const canSubmit = Boolean(work.projectId && reading.trim().length > 0 && validCount && !busy
    && !work.generationBusy && (!line.generate || work.generationLocation))

  const insertTag = (openTag: string, closeTag = '') => {
    const area = areaRef.current
    const start = area?.selectionStart ?? reading.length
    const end = area?.selectionEnd ?? start
    const selected = reading.slice(start, end)
    const next = reading.slice(0, start) + openTag + selected + closeTag + reading.slice(end)
    setReading(next)
    window.requestAnimationFrame(() => {
      if (!areaRef.current) return
      const pos = start + openTag.length + selected.length + closeTag.length
      areaRef.current.focus()
      areaRef.current.setSelectionRange(pos, pos)
    })
  }

  const runSubmit = async (confirmed: boolean) => {
    if (!canSubmit || !work.projectId) return
    if (line.generate && count > 50 && !confirmed) {
      setConfirmOver(true)
      return
    }
    setConfirmOver(false)
    setBusy(true)
    const projectId = work.projectId
    const lineId = line.id
    const nextReading = reading
    const shouldGenerate = line.generate
    try {
      const ok = await work.withSavedLines(projectId, [lineId], async (isCurrent) => {
        await linesApi.patch(lineId, { reading: nextReading })
        if (!isCurrent()) return false
        if (shouldGenerate) {
          await generation.create({
            project_id: projectId,
            line_ids: [lineId],
            count,
            confirm_over_limit: count > 50,
            location: work.generationLocation ?? undefined,
          })
        }
        if (!isCurrent()) return false
        await work.reload()
        if (!isCurrent()) return false
        onLineChanged?.()
        return true
      })
      if (ok) onClose()
    } finally {
      setBusy(false)
    }
  }

  const subtitle = take
    ? `ID ${line.source_id}・${line.speaker || t('work.nospeaker')}・${takeLabel(take.take_no)}`
    : `ID ${line.source_id}・${line.speaker || t('work.nospeaker')}`

  return (
    <>
      <Dialog
        open={open}
        onClose={onClose}
        title={t('work.reread.title')}
        subtitle={subtitle}
        footer={
          <>
            <span className="spacer" />
            <button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
            <button className="btn primary" type="button" disabled={!canSubmit} onClick={() => { void runSubmit(false) }}>
              {t('work.reread.submit')}
            </button>
          </>
        }
      >
        <div className="reread-orig">
          <span className="k">{t('work.reread.orig')}</span>
          <span>{line.text || '—'}</span>
        </div>

        <label htmlFor={readingId} style={{ display: 'block', fontSize: 12, color: 'var(--muted)', marginBottom: '.25rem' }}>
          {t('work.reread.reading')}
        </label>
        <textarea
          ref={areaRef}
          autoComplete="off"
          autoFocus
          id={readingId}
          rows={3}
          value={reading}
          onChange={(e) => { setReading(e.target.value); setSelectedWord('') }}
          onSelect={(e) => {
            const area = e.currentTarget
            setSelectedWord(area.value.slice(area.selectionStart, area.selectionEnd).trim())
          }}
          style={{ inlineSize: '100%' }}
        />

        <div className="reread-tools">
          <TagPicker targetRef={areaRef} value={reading} onChange={setReading} variant="button" />
          <button className="btn small" type="button" title={t('work.ruby.hint')} onClick={() => insertTag('｜', '《よみ》')}>
            {t('work.ruby')}
          </button>
          <span className="spacer" />
          <button ref={addWordButton} className="btn small" type="button" disabled={!selectedWord || !work.projectId}
            title={!selectedWord ? t('work.reread.add_dict.select') : undefined} onClick={() => setWordToAdd(selectedWord)}>
            {t('work.reread.add_dict')}
          </button>
        </div>

        <div className="reread-count">
          <label htmlFor={countId}>{t('work.reread.count')}</label>
          <input
            autoComplete="off"
            id={countId}
            type="number"
            min={1}
            max={200}
            step={1}
            value={countDraft}
            aria-invalid={!validCount}
            onChange={(e) => setCountDraft(e.target.value)}
          />
          <small>1–200</small>
          {!validCount && <span className="field-error" role="status">{t('work.count.range')}</span>}
        </div>

        {!line.generate && (
          <div className="note export-warn" role="note">
            <span className="warning-icon" aria-hidden="true">!</span>
            <span>{t('work.reread.skip_note')}</span>
          </div>
        )}
      </Dialog>

      {open && wordToAdd && work.projectId && <AddWordDialog selected={wordToAdd} projectId={work.projectId}
        speakerSlug={line.character?.slug ?? null} onClose={() => {
          setWordToAdd('')
          window.requestAnimationFrame(() => addWordButton.current?.focus())
        }} />}

      <Dialog
        open={confirmOver}
        onClose={() => setConfirmOver(false)}
        title={t('work.take.confirm_title')}
        footer={
          <>
            <span className="spacer" />
            <button className="btn" type="button" autoFocus onClick={() => setConfirmOver(false)}>{t('common.cancel')}</button>
            <button className="btn primary" type="button" disabled={busy} onClick={() => { void runSubmit(true) }}>
              {t('work.reread.submit')}
            </button>
          </>
        }
      >
        <p>{t('work.take.confirm_count', { n: count })}</p>
      </Dialog>
    </>
  )
}
