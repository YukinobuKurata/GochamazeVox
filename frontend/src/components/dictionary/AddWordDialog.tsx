import { useEffect, useId, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { dictionaries, type Dictionary, type MatchMode } from '../../api/dictionaries'
import { speakers } from '../../api/speakers'
import { useI18n, type MessageKey } from '../../i18n'
import { Dialog } from '../ui/Dialog'
import { BLANK_ENTRY, MODES } from './EntryEditor'

export function AddWordDialog({ selected, projectId, speakerSlug, onClose }: {
  selected: string; projectId: string; speakerSlug: string | null; onClose: () => void
}) {
  const { t } = useI18n()
  const formId = useId()
  const ruby = /^[｜|]([^｜|《》\[<>\n]+)《([^《》\n]+)》$/u.exec(selected.trim())
  const [surface, setSurface] = useState(ruby?.[1] ?? selected.trim())
  const [reading, setReading] = useState(ruby?.[2] ?? '')
  const [mode, setMode] = useState<MatchMode>('exact')
  const [choices, setChoices] = useState<Dictionary[]>()
  const [destination, setDestination] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageKey>()
  const submitting = useRef(false)
  const mounted = useRef(false)

  useEffect(() => {
    let active = true
    mounted.current = true
    void Promise.all([
      dictionaries.catalog(),
      speakerSlug ? speakers.list() : Promise.resolve([]),
    ]).then(([catalog, registered]) => {
      if (!active) return
      const speakerId = registered.find((speaker) => speaker.slug === speakerSlug)?.id
      const project = catalog.dictionaries.filter((dictionary) => dictionary.kind === 'project' && dictionary.owner_id === projectId)
      const personal = catalog.dictionaries.filter((dictionary) => dictionary.kind === 'character' && dictionary.owner_id === speakerId)
      // Q-11b: every common dictionary; the ones this project uses come first.
      const commons = catalog.dictionaries.filter((dictionary) => dictionary.kind === 'common')
      const common = [...commons.filter((d) => d.project_ids.includes(projectId)), ...commons.filter((d) => !d.project_ids.includes(projectId))]
      const options = [...project, ...personal, ...common]
      setChoices(options)
      setDestination(options[0]?.id ?? '')
    }).catch((err: unknown) => {
      if (active) setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
    })
    return () => { active = false; mounted.current = false }
  }, [projectId, speakerSlug])

  const hasText = Boolean(surface.trim() && reading.trim())
  const tooLong = surface.trim().length > 1000 || reading.trim().length > 1000
  const valid = hasText && !tooLong && Boolean(destination)

  async function save() {
    if (!valid || submitting.current) return
    submitting.current = true
    setBusy(true)
    setError(undefined)
    try {
      await dictionaries.addEntry(destination, { ...BLANK_ENTRY, surface: surface.trim(), reading: reading.trim(), match_mode: mode })
      if (mounted.current) onClose()
    } catch (err) {
      if (mounted.current) setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
    } finally {
      submitting.current = false
      if (mounted.current) setBusy(false)
    }
  }

  return <Dialog open title={t('work.reread.add_dict')} onClose={onClose} footer={<>
    <button type="button" className="btn" onClick={onClose}>{t('dict.cancel')}</button>
    <button type="submit" className="btn primary" form={formId} disabled={busy || !valid}
      title={!hasText ? t('dict.required') : undefined}>{t('dict.createEntry')}</button>
  </>}>
    <form id={formId} className="dict-fields" onSubmit={(e) => { e.preventDefault(); void save() }}>
      <label className="dict-field">{t('dict.surface')}
        <input autoComplete="off" required maxLength={1000} value={surface} onChange={(e) => setSurface(e.target.value)} />
      </label>
      <label className="dict-field">{t('dict.reading')}
        <input autoFocus autoComplete="off" required maxLength={1000} value={reading} onChange={(e) => setReading(e.target.value)} />
      </label>
      <label className="dict-field">{t('dict.addWordDestination')}
        <select value={destination} disabled={!choices?.length} onChange={(e) => setDestination(e.target.value)}>
          {!choices?.length && <option value="">—</option>}
          {choices?.map((dictionary) => <option key={dictionary.id} value={dictionary.id}>
            {t(`dict.kind.${dictionary.kind}`)} · {dictionary.name}{dictionary.kind === 'common' && !dictionary.project_ids.includes(projectId) ? t('dict.addWordUnused') : ''}
          </option>)}
        </select>
      </label>
      <label className="dict-field">{t('dict.mode')}
        <select value={mode} onChange={(e) => setMode(e.target.value as MatchMode)}>
          {MODES.map((option) => <option value={option} key={option}>{t(`dict.mode.${option}`)}</option>)}
        </select>
      </label>
      {!choices && !error && <p role="status">{t('dict.loading')}</p>}
      {choices?.length === 0 && <p>{t('dict.addWordNoDestination')}</p>}
      {choices?.some((d) => d.id === destination && d.kind === 'common' && !d.project_ids.includes(projectId)) && <p className="speaker-muted">{t('dict.addWordUnusedNote')}</p>}
      {tooLong && <p className="error" role="status">{t('dict.addWordLimit')}</p>}
      {error && <p className="error" role="alert">{t(error)}</p>}
    </form>
  </Dialog>
}
