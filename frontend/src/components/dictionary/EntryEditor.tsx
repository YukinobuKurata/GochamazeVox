import { useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import type { EntryInput, Impact, MatchMode } from '../../api/dictionaries'
import { useI18n, type MessageKey } from '../../i18n'

export const MODES: MatchMode[] = ['exact', 'word_boundary', 'case_insensitive']
export const BLANK_ENTRY: EntryInput = { surface: '', reading: '', match_mode: 'exact', enabled: true, memo: '' }

export function EntryEditor({ initial, draft, onSave, onDuplicate, onDelete, onTransfer }: {
  initial: EntryInput; draft: boolean; onSave: (entry: EntryInput) => Promise<void>
  onDuplicate: (entry: EntryInput) => void; onDelete: () => void
  /** S-8: 「別の辞書へ移す・コピーする…」, the way that needs no dragging. */
  onTransfer?: () => void
}) {
  const { t } = useI18n()
  const [value, setValue] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageKey>()
  const queued = useRef(initial)
  const saved = useRef(initial)
  const tail = useRef(Promise.resolve())
  const pending = useRef(0)

  function save(next: EntryInput) {
    const clean = { ...next, surface: next.surface.trim(), reading: next.reading.trim() }
    if (!clean.surface || !clean.reading || (!draft && JSON.stringify(clean) === JSON.stringify(queued.current))) return
    queued.current = clean
    pending.current += 1
    setBusy(true)
    setError(undefined)
    tail.current = tail.current.then(async () => {
      try {
        await onSave(clean)
        saved.current = clean
        setError(undefined)
      } catch (err) {
        if (queued.current === clean) queued.current = saved.current
        setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
      } finally {
        pending.current -= 1
        if (!pending.current) setBusy(false)
      }
    })
  }

  function update(changes: Partial<EntryInput>, commit = false) {
    const next = { ...value, ...changes }
    setValue(next)
    if (commit && !draft) save(next)
  }

  return <form className="dict-fields" onSubmit={(e) => { e.preventDefault(); save(value) }}>
    <label className="dict-field">{t('dict.surface')}
      <input autoComplete="off" required maxLength={1000} value={value.surface} onChange={(e) => update({ surface: e.target.value })}
        onBlur={() => { if (!draft) save(value) }} />
    </label>
    <label className="dict-field">{t('dict.reading')}
      <input autoComplete="off" required maxLength={1000} value={value.reading} onChange={(e) => update({ reading: e.target.value })}
        onBlur={() => { if (!draft) save(value) }} />
    </label>
    <label className="dict-field">{t('dict.mode')}
      <select value={value.match_mode} onChange={(e) => update({ match_mode: e.target.value as MatchMode }, true)}>
        {MODES.map((mode) => <option value={mode} key={mode}>{t(`dict.mode.${mode}`)}</option>)}
      </select>
    </label>
    <label><input type="checkbox" checked={value.enabled} onChange={(e) => update({ enabled: e.target.checked }, true)} /> {t('dict.enabled')}</label>
    <label className="dict-field">{t('dict.memo')}
      <textarea autoComplete="off" rows={3} maxLength={5000} value={value.memo} onChange={(e) => update({ memo: e.target.value })}
        onBlur={() => { if (!draft) save(value) }} />
    </label>
    <div className="dict-actions">
      {draft ? <button type="submit" className="btn primary" disabled={busy || !value.surface.trim() || !value.reading.trim()}>{t('dict.createEntry')}</button> : <>
        <button type="button" className="btn" disabled={busy} onClick={() => onDuplicate(value)}>{t('dict.duplicate')}</button>
        {onTransfer && <button type="button" className="btn" disabled={busy} onClick={onTransfer}>{t('dict.transfer.open')}</button>}
        <button type="button" className="btn danger" disabled={busy} onClick={onDelete}>{t('dict.deleteEntry')}</button>
      </>}
    </div>
    {!draft && (!value.surface.trim() || !value.reading.trim()) && <p>{t('dict.required')}</p>}
    {busy && <p role="status">{t('dict.saving')}</p>}
    {error && <p className="error" role="alert">{t(error)}</p>}
  </form>
}

export function ImpactPanel({ impact }: { impact: Impact }) {
  const { t } = useI18n()
  return <section className="dict-impact">
    <h3>{t('dict.impact')}</h3>
    <p role="status">{t('dict.lineCount', { n: impact.count })}</p>
    {impact.count > 0 && <p>{t('dict.impactStale')}</p>}
    {impact.projects.map((project) => <details key={project.id} open>
      <summary>{project.name} · {t('dict.lineCount', { n: project.lines.length })}</summary>
      <ul>{project.lines.map((line) => <li key={line.id}>
        <strong>{line.source_id}</strong>
        <dl><dt>{t('sync.before')}</dt><dd>{line.before || '—'}</dd><dt>{t('sync.after')}</dt><dd>{line.after || '—'}</dd></dl>
      </li>)}</ul>
    </details>)}
  </section>
}
