import { useEffect, useState } from 'react'
import { formatBytes } from '../../api/backups'
import { ApiError } from '../../api/client'
import { diagnostics, type Integrity, type Usage } from '../../api/diagnostics'
import { system } from '../../api/work'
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
  const [done, setDone] = useState<string | null>(null)
  const [reportPath, setReportPath] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const size = (bytes: number) => formatBytes(bytes, locale)

  useEffect(() => {
    let active = true
    diagnostics.usage().then((value) => { if (active) setUsage(value) }).catch(() => undefined)
    return () => { active = false }
  }, [])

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
  </div>
}
