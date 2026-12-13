
import { useEffect, useId, useMemo, useRef, useState, type FormEvent, type ReactNode, type RefObject } from 'react'
import { ApiError } from '../../api/client'
import { formatBytes } from '../../api/backups'
import { audioExport, type AudioExportRequest, type ExportPreferences } from '../../api/exports'
import { files, system, type SourceInfo } from '../../api/work'
import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { Dialog } from '../ui/Dialog'

type Props = {
  open: boolean
  choices: ReactNode
  source: SourceInfo | null
  saveDetail?: RefObject<(() => Promise<boolean>) | null>
  onClose: () => void
  onWriteback: () => void
}

const CHECKS = ['combined_srt', 'combined_wav', 'speaker_names', 'per_line_srt'] as const

export function AudioExportDialog({ open, choices, source, saveDetail, onClose, onWriteback }: Props) {
  const { t, locale } = useI18n()
  const { projectId, selected, lines } = useWork()
  const [done, setDone] = useState<{ count: number; folder: string } | null>(null)
  const formId = useId()
  const scopeId = useId()
  const formatId = useId()
  const [scope, setScope] = useState<AudioExportRequest['scope']>('all')
  const [draft, setDraft] = useState<Partial<ExportPreferences>>({})
  const [gap, setGap] = useState<string | null>(null)
  const [writeback, setWriteback] = useState(false)
  const [busy, setBusy] = useState(false)
  const [choosing, setChoosing] = useState(false)
  const active = useRef(false)
  const [error, setError] = useState<unknown>(null)
  const [previewError, setPreviewError] = useState<{ request: AudioExportRequest; error: unknown }>()
  const [preview, setPreview] = useState<{
    request: AudioExportRequest
    value: Awaited<ReturnType<typeof audioExport.preview>>
  }>()
  const gapValid = gap === null || (gap !== '' && Number.isFinite(Number(gap)) && Number(gap) >= 0)
  const request = useMemo<AudioExportRequest>(() => ({
    ...draft, scope, ...(scope === 'selected' ? { line_ids: [...selected] } : {}),
    ...(gap === null || !gapValid ? {} : { gap_sec: Number(gap) }),
  // Data changes invalidate the preview even when the chosen options stay the same.
  }), [draft, scope, selected, gap, gapValid, lines, projectId])

  useEffect(() => {
    active.current = open
    return () => { active.current = false }
  }, [open])

  useEffect(() => {
    if (!open || !projectId || !gapValid) return
    const controller = new AbortController()
    void (async () => {
      try {
        if (await saveDetail?.current?.() === false) throw new Error(t('export.audio.detail_error'))
        if (controller.signal.aborted) return
        const value = await audioExport.preview(projectId, request, controller.signal)
        if (!controller.signal.aborted) {
          setPreviewError(undefined)
          setPreview({ request, value })
        }
      } catch (err) {
        if (!controller.signal.aborted) setPreviewError({ request, error: err })
      }
    })()
    return () => controller.abort()
  }, [open, projectId, request, gapValid, saveDetail, t])

  const currentError = previewError?.request === request && previewError.error
  const fresh = preview?.request === request && !currentError ? preview.value : undefined
  // Q-12b: keep the last estimate on screen while the next one loads. Clearing it made the window
  // shrink and grow again on every checkbox press.
  const current = currentError ? undefined : fresh ?? preview?.value
  const estimating = Boolean(current) && !fresh
  const prefs = { ...preview?.value.preferences, ...draft }
  const audioFormat = prefs.audio_format ?? 'wav'
  // A missing saved destination can prevent the first preview from returning preferences.
  const canResetFolder = Boolean(prefs.folder) ||
    (draft.folder === undefined && currentError instanceof ApiError && currentError.code === 'export_path_invalid')
  const errorMessage = (err: unknown) =>
    err instanceof ApiError ? t(err.messageKey, err.params as Record<string, string | number>) : String(err)

  const chooseFolder = async () => {
    setChoosing(true)
    setError(null)
    try {
      // Open at the folder that is set now (Q-12b). The dated subfolder does not exist yet, so the
      // server opens the folder that will hold it.
      const picked = await files.choose('folder', undefined, current?.folder ?? prefs.folder ?? '')
      const folder = picked.path
      if (folder) setDraft((previous) => ({ ...previous, folder }))
    } catch (err) {
      setError(err)
    } finally {
      setChoosing(false)
    }
  }

  const canWriteback = Boolean(source)
  const whyDisabled = !gapValid ? t('export.audio.gap.invalid')
    : scope === 'selected' && selected.size === 0 ? t('export.audio.no_selection')
      : currentError ? errorMessage(currentError)
        : busy ? t('export.saving')
          : choosing ? t('export.audio.choosing')
            : !current ? t('export.audio.loading')
              : current.audio_count === 0 ? t('error.export_no_audio') : ''

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!projectId || whyDisabled) return
    setBusy(true)
    setError(null)
    try {
      if (await saveDetail?.current?.() === false) {
        setError(t('export.audio.detail_error'))
        return
      }
      const result = await audioExport.save(projectId, request)
      // Q-12 R-8: say where it went and offer to open the folder; write back only when asked for.
      if (active.current) setDone({ count: result.audio_count, folder: result.folder })
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  if (done) {
    return (
      <Dialog open={open} onClose={onClose} title={t('export.audio.resultTitle')} footer={<>
        <span className="spacer" />
        {writeback && canWriteback && <button className="btn" type="button" onClick={onWriteback}>{t('export.audio.toWriteback')}</button>}
        <button className="btn primary" type="button" autoFocus onClick={onClose}>{t('common.close')}</button>
      </>}>
        <p role="status" className="backup-ok">✓ {t('export.audio.result', { n: done.count })}</p>
        <div className="path-box">
          <code className="path-value">{done.folder}</code>
          <button className="btn small" type="button" onClick={() => { void system.reveal(done.folder).catch(setError) }}>{t('common.openFolder')}</button>
        </div>
        {Boolean(error) && <p role="alert" className="error">{errorMessage(error)}</p>}
      </Dialog>
    )
  }

  return (
    <Dialog open={open} onClose={onClose} wide title={t('export.title')} subtitle={t('export.subtitle')}
      footer={<>
        <span className="spacer" />
        <button className="btn" type="button" autoFocus onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="submit" form={formId} disabled={Boolean(whyDisabled)} title={whyDisabled}>
          {busy ? t('export.saving') : t('export.audio.save')}
        </button>
      </>}>
      {choices}
      <form id={formId} method="post" aria-label={t('export.what.audio')} className="audio-export" onSubmit={submit}>
        <fieldset>
          <legend>{t('export.audio.scope')}</legend>
          <div className="choice">
            <label><input name={scopeId} type="radio" checked={scope === 'all'} onChange={() => setScope('all')} />
              {t('export.audio.all')}</label>
            <label><input name={scopeId} type="radio" checked={scope === 'selected'} onChange={() => setScope('selected')}
              disabled={!selected.size} title={!selected.size ? t('export.audio.no_selection') : undefined} />
              {t('export.audio.selected', { n: selected.size })}</label>
          </div>
        </fieldset>
        <fieldset>
          <legend>{t('export.audio.format')}</legend>
          <div className="choice">
            <label><input name={formatId} type="radio" checked={audioFormat === 'wav'}
              onChange={() => setDraft((previous) => ({ ...previous, audio_format: 'wav' }))} />
              {t('export.audio.format.wav')}</label>
            <label><input name={formatId} type="radio" checked={audioFormat === 'mp3'}
              onChange={() => setDraft((previous) => ({ ...previous, audio_format: 'mp3' }))} />
              {t('export.audio.format.mp3')}</label>
          </div>
        </fieldset>
        <div>
          <div className="audio-export-folder">
            <strong>{t('export.audio.folder')}</strong>
            <span className="spacer" />
            <button className="btn small" type="button" disabled={choosing || busy} onClick={() => { void chooseFolder() }}
              title={choosing ? t('export.audio.choosing') : busy ? t('export.saving') : undefined}>
              {t('export.audio.choose')}
            </button>
            {/* Always there (disabled at the default) so the buttons never jump when it becomes usable (Q-12b). */}
            <button className="btn small" type="button" disabled={choosing || busy || !canResetFolder}
              title={!canResetFolder ? t('export.audio.atDefault') : undefined}
              onClick={() => setDraft((previous) => ({ ...previous, folder: '' }))}>{t('export.audio.resetFolder')}</button>
          </div>
          <div className="path-box"><code className="path-value">{current?.folder ?? prefs.folder ?? ''}</code></div>
        </div>
        <fieldset>
          <legend>{t('export.audio.options')}</legend>
          {CHECKS.map((key) => {
            const labelKey = key === 'combined_wav' && audioFormat === 'mp3'
              ? 'export.audio.combined_mp3'
              : (`export.audio.${key}` as const)
            return <label key={key} className="export-connect">
              <input type="checkbox" name={key} checked={prefs[key] ?? (key === 'combined_srt' || key === 'combined_wav')}
                onChange={(event) => { const checked = event.target.checked; setDraft((previous) => ({ ...previous, [key]: checked })) }} />
              <span>{t(labelKey)}
                {key === 'combined_wav' && <small className="muted export-note">{t('export.audio.combined_wav.note')}</small>}</span>
            </label>
          })}
          <label className="audio-export-gap">
            {t('export.audio.gap')}
            <input autoComplete="off" type="number" name="gap_sec" min="0" step="any" required
              value={gap ?? prefs.gap_sec ?? 0.5} onChange={(event) => setGap(event.target.value)} />
          </label>
        </fieldset>
        <div aria-live="polite" aria-busy={estimating || undefined}>
          {current && <>
            <p>{t('export.audio.estimate', {
              n: current.audio_count,
              size: formatBytes(current.estimated_bytes, locale),
            })}</p>
            {current.examples.length > 0 && <div>
              <strong>{t('export.audio.examples')}</strong>
              <ul className="audio-export-examples">{current.examples.map((name) => <li key={name}><code>{name}</code></li>)}</ul>
            </div>}
            {[
              current.stale_count > 0 && t('export.audio.stale', { n: current.stale_count }),
              current.unadopted_count > 0 && t('export.audio.unadopted', { n: current.unadopted_count }),
            ].filter(Boolean).map((warning) => <div className="note export-warn" key={String(warning)}>
              <span className="warning-icon" aria-hidden="true">!</span><span>{warning}</span>
            </div>)}
          </>}
        </div>
        <label className="export-connect">
          <input type="checkbox" name="writeback" checked={writeback && canWriteback} disabled={!canWriteback}
            title={!canWriteback ? t('export.audio.no_source') : undefined}
            onChange={(event) => setWriteback(event.target.checked)} />
          {t('export.audio.writeback')}
        </label>
        {canWriteback
          ? writeback && <p className="muted">{t('export.audio.writeback.hint')}</p>
          : <p className="muted">{t('export.audio.no_source')}</p>}
        {Boolean(error) && <p role="alert" className="error">{errorMessage(error)}</p>}
        {whyDisabled && <p role="status" className="muted">{whyDisabled}</p>}
      </form>
    </Dialog>
  )
}
