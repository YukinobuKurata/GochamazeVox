import { useEffect, useId, useMemo, useState } from 'react'
import { formatBytes } from '../../api/backups'
import { ApiError } from '../../api/client'
import {
  diagnostics,
  type ConvertMp3Preview,
  type ConvertMp3Request,
  type Integrity,
  type Usage,
} from '../../api/diagnostics'
import { projects, system, type Project } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { Dialog } from '../ui/Dialog'

const FOLDER_KEYS: Record<string, MessageKey> = {
  projects: 'diag.folder.projects', characters: 'diag.folder.characters', trials: 'diag.folder.trials',
  exports: 'diag.folder.exports', cache: 'diag.folder.cache', logs: 'diag.folder.logs', backups: 'diag.folder.backups',
}

/** 設定画面の「診断と整理」(docs/STAGE6.md CO-1; decisions I01, I02, I11 to I15). */
export function DiagnosticsSection() {
  const { t, locale } = useI18n()
  const [usage, setUsage] = useState<Usage | null>(null)
  const [check, setCheck] = useState<Integrity | null>(null)
  const [log, setLog] = useState<string[] | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [confirmCache, setConfirmCache] = useState(false)
  const [openConvert, setOpenConvert] = useState(false)
  const [projectList, setProjectList] = useState<Project[]>([])
  const [targetProjectId, setTargetProjectId] = useState('')
  const [mp3Bitrate, setMp3Bitrate] = useState<128 | 192>(192)
  const [keepAdopted, setKeepAdopted] = useState(true)
  const [mp3Preview, setMp3Preview] = useState<{ key: string; value: ConvertMp3Preview } | null>(null)
  const [mp3PreviewError, setMp3PreviewError] = useState<{ key: string; message: string } | null>(null)
  const [convertError, setConvertError] = useState<string | null>(null)
  const projectSelectId = useId()
  const bitrateGroupName = useId()
  const [done, setDone] = useState<string | null>(null)
  const [reportPath, setReportPath] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const size = (bytes: number) => formatBytes(bytes, locale)

  useEffect(() => {
    let active = true
    diagnostics.usage().then((value) => { if (active) setUsage(value) }).catch(() => undefined)
    return () => { active = false }
  }, [])

  const convertRequest = useMemo<ConvertMp3Request>(
    () => ({
      project_id: targetProjectId || null,
      keep_adopted_wav: keepAdopted,
      bitrate_kbps: mp3Bitrate,
    }),
    [targetProjectId, keepAdopted, mp3Bitrate],
  )
  const convertKey = `${targetProjectId}|${keepAdopted ? 1 : 0}|${mp3Bitrate}`

  useEffect(() => {
    if (!openConvert) return
    let active = true
    projects.list().then((list) => { if (active) setProjectList(list) }).catch(() => undefined)
    return () => { active = false }
  }, [openConvert])

  useEffect(() => {
    if (!openConvert) return
    const controller = new AbortController()
    diagnostics
      .previewConvertMp3(convertRequest, controller.signal)
      .then((value) => {
        if (!controller.signal.aborted) {
          setMp3PreviewError(null)
          setMp3Preview({ key: convertKey, value })
        }
      })
      .catch((e: unknown) => {
        if (!controller.signal.aborted) {
          setMp3PreviewError({
            key: convertKey,
            message: t(e instanceof ApiError ? e.messageKey : 'error.internal_error'),
          })
        }
      })
    return () => controller.abort()
  }, [openConvert, convertRequest, convertKey, t])

  const openConvertDialog = () => {
    setTargetProjectId('')
    setMp3Bitrate(192)
    setKeepAdopted(true)
    setMp3Preview(null)
    setMp3PreviewError(null)
    setConvertError(null)
    setOpenConvert(true)
  }

  const currentMp3Error = mp3PreviewError?.key === convertKey ? mp3PreviewError.message : null
  const freshMp3Preview = mp3Preview?.key === convertKey && !currentMp3Error ? mp3Preview.value : null
  const shownMp3Preview = currentMp3Error ? null : (freshMp3Preview ?? mp3Preview?.value ?? null)
  const mp3PreviewLoading = !currentMp3Error && !freshMp3Preview
  const convertingMp3 = busy === 'convertMp3'

  const whyConvertDisabled = convertingMp3
    ? t('backup.working')
    : currentMp3Error
      ? currentMp3Error
      : mp3PreviewLoading || !freshMp3Preview
        ? t('diag.mp3.loading')
        : !freshMp3Preview.ffmpeg_available
          ? t('diag.mp3.noFfmpeg')
          : freshMp3Preview.wav_count === 0
            ? t('diag.mp3.none')
            : ''

  const executeConvert = async () => {
    if (whyConvertDisabled) return
    setBusy('convertMp3')
    setConvertError(null)
    setError(null)
    setDone(null)
    try {
      const result = await diagnostics.convertMp3(convertRequest)
      setOpenConvert(false)
      setDone(t('diag.mp3.done', { n: result.converted_count, size: size(result.saved_bytes) }))
      const nextUsage = await diagnostics.usage().catch(() => null)
      if (nextUsage) setUsage(nextUsage)
    } catch (e: unknown) {
      setConvertError(t(e instanceof ApiError ? e.messageKey : 'error.internal_error'))
    } finally {
      setBusy(null)
    }
  }

  const run = async (name: string, action: () => Promise<void>) => {
    setBusy(name)
    setError(null)
    setDone(null)
    try { await action() }
    catch (e) { setError(t(e instanceof ApiError ? e.messageKey : 'error.internal_error')) }
    finally { setBusy(null) }
  }
  const wait = busy ? t('backup.working') : undefined

  return <div className="diag">
    {error && <p className="error" role="alert">{error}</p>}
    {done && <p className="backup-ok" role="status">✓ {done}</p>}

    <h3>{t('diag.engine')}</h3>
    <p className="muted">{t('diag.engine.note')}</p>
    <div className="backup-actions">
      <button className="btn" type="button" disabled={!!busy} title={wait}
        onClick={() => void run('vram', async () => { await diagnostics.releaseVram(); setDone(t('diag.vram.done')) })}>
        {t('diag.vram')}
      </button>
    </div>

    <h3>{t('diag.integrity')}</h3>
    <p className="muted">{t('diag.integrity.note')}</p>
    <div className="backup-actions">
      <button className="btn" type="button" disabled={!!busy} title={wait}
        onClick={() => void run('check', async () => { setCheck(await diagnostics.integrity()) })}>
        {t('diag.integrity.run')}
      </button>
    </div>
    {check && (check.ok && check.unknown_files === 0
      ? <p className="backup-ok" role="status">✓ {t('diag.integrity.ok')}</p>
      : <ul className="diag-list" role="status">
        {check.missing_takes > 0 && <li>{t('diag.integrity.missingTakes', { n: check.missing_takes })}
          <ul>{check.missing_take_examples.map((m) => <li key={m.project + m.file}><code>{m.project} / {m.file}</code></li>)}</ul></li>}
        {check.missing_clips > 0 && <li>{t('diag.integrity.missingClips', { n: check.missing_clips })}
          <ul>{check.missing_clip_examples.map((m) => <li key={m.speaker + m.file}><code>{m.speaker} / {m.file}</code></li>)}</ul></li>}
        {check.broken_adoptions > 0 && <li>{t('diag.integrity.brokenAdoptions', { n: check.broken_adoptions })}</li>}
        {check.unknown_files > 0 && <li>{t('diag.integrity.unknownFiles', { n: check.unknown_files, size: size(check.unknown_bytes) })}</li>}
      </ul>)}

    <h3>{t('diag.usage')}</h3>
    {usage ? <div className="table-scroll"><table className="diag-usage">
      <tbody>
        <tr><th scope="row">{t('diag.folder.db')}</th><td>{size(usage.db_bytes)}</td><td /></tr>
        {usage.folders.map((f) => <tr key={f.name}><th scope="row">{FOLDER_KEYS[f.name] ? t(FOLDER_KEYS[f.name]) : f.name}</th>
          <td>{size(f.bytes)}</td>
          <td>{f.files > 0 && <button className="btn small icon-btn" type="button" title={t('common.openFolder')}
            aria-label={`${t('common.openFolder')}：${FOLDER_KEYS[f.name] ? t(FOLDER_KEYS[f.name]) : f.name}`}
            onClick={() => void run('open', async () => { await diagnostics.openFolder(f.name) })}>
            <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></svg>
          </button>}</td></tr>)}
        <tr><th scope="row">{t('diag.total')}</th><td><strong>{size(usage.total_bytes)}</strong></td><td /></tr>
      </tbody>
    </table></div> : <p role="status">{t('work.loading')}</p>}

    <h3>{t('diag.mp3')}</h3>
    <p className="muted">{t('diag.mp3.note')}</p>
    <div className="backup-actions">
      <button className="btn" type="button" disabled={!!busy} title={wait} onClick={openConvertDialog}>
        {t('diag.mp3.run')}
      </button>
    </div>

    <h3>{t('diag.cache')}</h3>
    <p className="muted">{t('diag.cache.note')}</p>
    <div className="backup-actions">
      <button className="btn" type="button" disabled={!!busy} title={wait} onClick={() => setConfirmCache(true)}>{t('diag.cache.run')}</button>
    </div>

    <h3>{t('diag.log')}</h3>
    <div className="backup-actions">
      <button className="btn" type="button" disabled={!!busy} title={wait}
        onClick={() => void run('log', async () => { setLog((await diagnostics.log()).lines) })}>{t('diag.log.show')}</button>
      <button className="btn" type="button" disabled={!!busy} title={wait}
        onClick={() => void run('logs', async () => { await diagnostics.openLogs() })}>{t('diag.log.open')}</button>
    </div>
    {log && <pre className="diag-log" tabIndex={0} aria-label={t('diag.log')}>{log.length ? log.join('\n') : t('diag.log.empty')}</pre>}

    <h3>{t('diag.report')}</h3>
    <p className="muted">{t('diag.report.note')}</p>
    <div className="backup-actions">
      <button className="btn" type="button" disabled={!!busy} title={wait}
        onClick={() => void run('report', async () => {
          const { path } = await diagnostics.report()
          setDone(t('diag.report.done', { path }))
          setReportPath(path)
        })}>{t('diag.report.run')}</button>
      {reportPath && <button className="btn" type="button" onClick={() => { void system.reveal(reportPath).catch(() => undefined) }}>{t('common.openFolder')}</button>}
    </div>

    <Dialog open={confirmCache} title={t('diag.cache.title')} onClose={() => setConfirmCache(false)} footer={<>
      <button type="button" className="btn" autoFocus onClick={() => setConfirmCache(false)}>{t('dict.transfer.cancel')}</button>
      <button type="button" className="btn danger" onClick={() => {
        setConfirmCache(false)
        void run('cache', async () => {
          const result = await diagnostics.clearCache()
          setDone(t('diag.cache.done', { size: size(result.freed_bytes) }))
          setUsage(await diagnostics.usage())
        })
      }}>{t('diag.cache.confirm')}</button>
    </>}>
      <p>{t('diag.cache.question')}</p>
    </Dialog>

    <Dialog
      open={openConvert}
      title={t('diag.mp3.title')}
      onClose={() => {
        if (!convertingMp3) setOpenConvert(false)
      }}
      footer={
        <>
          <span className="spacer" />
          <button
            type="button"
            className="btn"
            ref={(button) => {
              if (button) button.autofocus = true
            }}
            disabled={convertingMp3}
            onClick={() => setOpenConvert(false)}
          >
            {t('common.cancel')}
          </button>
          <button
            type="button"
            className="btn primary"
            disabled={Boolean(whyConvertDisabled)}
            title={whyConvertDisabled || undefined}
            onClick={() => {
              void executeConvert()
            }}
          >
            {convertingMp3 ? t('backup.working') : t('diag.mp3.confirm')}
          </button>
        </>
      }
    >
      <div className="diag-mp3-form">
        <div className="diag-mp3-field">
          <label htmlFor={projectSelectId}>{t('diag.mp3.project')}</label>
          <select
            id={projectSelectId}
            disabled={convertingMp3}
            value={targetProjectId}
            onChange={(event) => {
              const next = event.currentTarget.value
              setTargetProjectId(next)
            }}
          >
            <option value="">{t('diag.mp3.allProjects')}</option>
            {projectList.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
        </div>

        <fieldset className="diag-mp3-fieldset" disabled={convertingMp3}>
          <legend>{t('settings.files.mp3Bitrate')}</legend>
          <div className="settings-inline">
            <label className="settings-check-label">
              <input
                type="radio"
                name={bitrateGroupName}
                checked={mp3Bitrate === 192}
                onChange={() => setMp3Bitrate(192)}
              />
              <span>{t('settings.files.mp3Bitrate.192')}</span>
            </label>
            <label className="settings-check-label">
              <input
                type="radio"
                name={bitrateGroupName}
                checked={mp3Bitrate === 128}
                onChange={() => setMp3Bitrate(128)}
              />
              <span>{t('settings.files.mp3Bitrate.128')}</span>
            </label>
          </div>
        </fieldset>

        <label className="settings-check-label">
          <input
            type="checkbox"
            checked={keepAdopted}
            disabled={convertingMp3}
            onChange={(event) => {
              const checked = event.currentTarget.checked
              setKeepAdopted(checked)
            }}
          />
          <span>{t('diag.mp3.keepAdopted')}</span>
        </label>

        <div className="diag-mp3-preview" aria-live="polite" aria-busy={mp3PreviewLoading || undefined}>
          {currentMp3Error ? (
            <p className="error" role="alert">
              {currentMp3Error}
            </p>
          ) : !shownMp3Preview ? (
            <p className="muted" role="status">
              {t('diag.mp3.loading')}
            </p>
          ) : !shownMp3Preview.ffmpeg_available ? (
            <p className="diag-mp3-warn" role="alert">
              {t('diag.mp3.noFfmpeg')}
            </p>
          ) : shownMp3Preview.wav_count === 0 ? (
            <p className="muted" role="status">
              {shownMp3Preview.skipped_adopted_count > 0
                ? t('diag.mp3.noneWithSkipped', { skipped: shownMp3Preview.skipped_adopted_count })
                : t('diag.mp3.none')}
            </p>
          ) : (
            <>
              <dl className="backup-summary">
                <dt>{t('diag.mp3.targetCount')}</dt>
                <dd>
                  {shownMp3Preview.skipped_adopted_count > 0
                    ? t('diag.mp3.countWithSkipped', {
                        n: shownMp3Preview.wav_count,
                        skipped: shownMp3Preview.skipped_adopted_count,
                      })
                    : t('diag.mp3.count', { n: shownMp3Preview.wav_count })}
                </dd>
                <dt>{t('diag.mp3.currentSize')}</dt>
                <dd>{size(shownMp3Preview.current_bytes)}</dd>
                <dt>{t('diag.mp3.estimatedSize')}</dt>
                <dd>{t('diag.mp3.approxSize', { size: size(shownMp3Preview.estimated_mp3_bytes) })}</dd>
                <dt>{t('diag.mp3.savedSize')}</dt>
                <dd>
                  <strong>{t('diag.mp3.approxSize', { size: size(shownMp3Preview.estimated_saved_bytes) })}</strong>
                </dd>
              </dl>
              <p className="diag-mp3-confirm-note">{t('diag.mp3.confirmNote')}</p>
            </>
          )}
        </div>

        {convertError && (
          <p className="error" role="alert">
            {convertError}
          </p>
        )}
      </div>
    </Dialog>
  </div>
}
