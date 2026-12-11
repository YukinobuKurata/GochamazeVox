import { useEffect, useState, type FormEvent } from 'react'
import { backups, formatBytes, type BackupEntry, type BackupList, type BackupProgress } from '../../api/backups'
import { ApiError } from '../../api/client'
import { system } from '../../api/work'
import { useI18n } from '../../i18n'
import { Dialog } from '../ui/Dialog'

type Confirmation = { kind: 'create'; size: number } | { kind: 'details' | 'restore' | 'delete'; item: BackupEntry }

function BackupDetails({ item }: { item: BackupEntry }) {
  const { locale, t } = useI18n()
  return <>
    <p className="backup-path">{item.name}</p>
    {item.invalid && <p className="error">{t('backup.invalid')}</p>}
    <dl className="backup-summary">
      {!item.invalid && <>
        <dt>{t('backup.date')}</dt><dd>{new Date(item.created_at).toLocaleString(locale)}</dd>
        <dt>{t('backup.projects')}</dt><dd>{item.projects}</dd>
        <dt>{t('backup.takes')}</dt><dd>{item.takes}</dd>
      </>}
      <dt>{t('backup.size')}</dt><dd>{formatBytes(item.size, locale)}</dd>
    </dl>
  </>
}

export function BackupSection() {
  const { locale, t } = useI18n()
  const [data, setData] = useState<BackupList | null>(null)
  const [keep, setKeep] = useState('')
  const [dialog, setDialog] = useState<Confirmation | null>(null)
  const [busy, setBusy] = useState(false)
  const [creating, setCreating] = useState(false)
  const [progress, setProgress] = useState<BackupProgress | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [created, setCreated] = useState<string | null>(null)

  useEffect(() => {
    let active = true
    backups.list().then((result) => {
      if (active) {
        setData(result)
        setKeep(String(result.daily_backup_keep))
      }
    }).catch((e) => {
      if (active) setError(t(e instanceof ApiError ? e.messageKey : 'error.internal_error'))
    })
    return () => { active = false }
  }, [t])

  useEffect(() => {
    if (!creating) return
    let active = true
    const timer = window.setInterval(() => {
      backups.progress().then((result) => { if (active) setProgress(result.progress) }).catch(() => {})
    }, 400)
    return () => { active = false; window.clearInterval(timer) }
  }, [creating])

  async function reload() {
    setData(await backups.list())
  }

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    setCreated(null)
    try { await action() }
    catch (e) { setError(t(e instanceof ApiError ? e.messageKey : 'error.internal_error')) }
    finally { setBusy(false) }
  }

  function changeFolder() {
    void run(async () => {
      // Open at the folder that is set now (Q-12b).
      const result = await backups.choose('folder', data?.directory ?? '')
      if (!result.path) return
      await backups.save({ backup_dir: result.path })
      await reload()
    })
  }

  function saveDaily(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    void run(async () => {
      await backups.save({ daily_backup_keep: Number(keep) })
      await reload()
    })
  }

  function confirm() {
    if (!dialog) return
    void run(async () => {
      switch (dialog.kind) {
        case 'create':
          setCreating(true)
          try {
            const made = await backups.create()
            setCreated(made.path)
          } finally {
            setCreating(false)
            setProgress(null)
          }
          break
        case 'restore': await backups.restore(dialog.item); break
        case 'delete': await backups.remove(dialog.item); break
        default: return
      }
      setDialog(null)
      await reload()
    })
  }

  const progressBar = creating && <div className="backup-progress">
    <span role="status">{t('backup.creating')}</span>
    <progress aria-label={t('backup.creating')} max={progress?.total || 1} value={progress?.done} />
  </div>
  const errorText = error && <p className="error" role="alert">{error}</p>
  if (!data) return errorText || <p role="status">{t('work.loading')}</p>

  const wait = busy ? t('backup.working') : undefined
  const titles = { create: 'backup.createTitle', details: 'backup.detailsTitle', restore: 'backup.restoreTitle', delete: 'backup.deleteTitle' } as const
  return (
    <div className="backup-settings">
      <div className="path-box">
        <div className="path-label">{t('backup.directory')}</div>
        <code className="path-value">{data.directory}</code>
        <div className="backup-actions">
          <button className="btn" type="button" disabled={busy} title={wait} onClick={() => void run(async () => { await backups.openFolder() })}>
            {t('backup.openFolder')}
          </button>
          <button className="btn" type="button" disabled={busy} title={wait} onClick={changeFolder}>{t('backup.changeFolder')}</button>
          <button className="btn" type="button" disabled={busy || !data.backup_dir}
            title={wait ?? (!data.backup_dir ? t('export.audio.atDefault') : undefined)} onClick={() => void run(async () => {
            await backups.save({ backup_dir: '' })
            await reload()
          })}>{t('backup.defaultFolder')}</button>
        </div>
      </div>

      <form onSubmit={saveDaily}>
        <fieldset className="backup-daily">
          <legend>{t('backup.daily')}</legend>
          <label htmlFor="backup-keep">{t('backup.keep')}</label>
          <input autoComplete="off" id="backup-keep" name="daily_backup_keep" type="number" min={1} max={365} step={1} required
            aria-describedby="backup-days-range" value={keep} onChange={(event) => setKeep(event.target.value)} />
          <span id="backup-days-range" className="muted">{t('backup.daysRange')}</span>
          <button className="btn" type="submit" disabled={busy} title={wait}>{t('common.save')}</button>
        </fieldset>
      </form>

      {data.pending ? <div className="note">
        <p role="status">{t('backup.pending', { name: data.pending })}</p>
        <button className="btn" type="button" disabled={busy} title={wait} onClick={() => void run(async () => {
          await backups.cancelRestore()
          await reload()
        })}>{t('backup.cancelRestore')}</button>
      </div> : data.result && <p className={data.result === 'failed' ? 'error' : 'backup-ok'} role={data.result === 'failed' ? 'alert' : 'status'}>
        {data.result === 'failed' ? t('backup.restoreFailed') : `✓ ${t('backup.restored')}`}
      </p>}

      <div className="backup-actions">
        <h3>{t('backup.list')}</h3>
        <button className="btn primary" type="button" disabled={busy} title={wait} onClick={() => void run(async () => {
          const { bytes } = await backups.estimate()
          setDialog({ kind: 'create', size: bytes })
        })}>{t('backup.create')}</button>
      </div>
      {!dialog && <>{progressBar}{errorText}</>}
      {created && <p className="backup-ok" role="status">✓ {t('backup.created')}{' '}
        <button className="btn small" type="button" onClick={() => { void system.reveal(created).catch(() => undefined) }}>{t('common.openFolder')}</button></p>}
      {data.items.length === 0 ? <p className="muted">{t('backup.empty')}</p> : (
        <ul className="backup-list">
          {data.items.map((item) => {
            const restoreReason = wait ?? (data.pending ? t('backup.pendingReason') : item.invalid ? t('backup.invalid') : undefined)
            const deleteReason = wait ?? (data.pending === item.name ? t('backup.pendingReason') : undefined)
            return (
              <li key={item.name}>
                <div>
                  <strong className="backup-path">{item.name}</strong>
                  <div className="muted">
                    {item.invalid ? t('backup.invalid') : new Date(item.created_at).toLocaleString(locale)} · {formatBytes(item.size, locale)}
                  </div>
                </div>
                <div className="backup-actions">
                  <button className="btn small" type="button" disabled={busy} title={wait}
                    onClick={() => { setError(null); setDialog({ kind: 'details', item }) }}>{t('backup.details')}</button>
                  <button className="btn small" type="button" disabled={Boolean(restoreReason)} title={restoreReason}
                    onClick={() => { setError(null); setDialog({ kind: 'restore', item }) }}>{t('backup.restore')}</button>
                  <button className="btn small" type="button" disabled={Boolean(deleteReason)} title={deleteReason}
                    onClick={() => { setError(null); setDialog({ kind: 'delete', item }) }}>{t('backup.delete')}</button>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {dialog && <Dialog open onClose={() => setDialog(null)} title={t(titles[dialog.kind])}
        footer={<>
          <span className="spacer" />
          <button className="btn" type="button" autoFocus onClick={() => setDialog(null)}>
            {t(dialog.kind === 'details' || creating ? 'common.close' : 'common.cancel')}
          </button>
          {dialog.kind !== 'details' && <button className={dialog.kind === 'delete' ? 'btn danger' : 'btn primary'} type="button"
            disabled={busy} title={wait} onClick={confirm}>
            {t(dialog.kind === 'create' ? 'backup.create' : dialog.kind === 'delete' ? 'backup.delete' : 'backup.reserve')}
          </button>}
        </>}>
        {dialog.kind === 'create' ? <>
          <p>{t('backup.estimated', { size: formatBytes(dialog.size, locale) })}</p>
          <p className="backup-path">{data.directory}</p>
          {progressBar}
        </> : <BackupDetails item={dialog.item} />}
        {dialog.kind === 'restore' && <p>{t('backup.restoreNote')}</p>}
        {dialog.kind === 'delete' && <p>{t('backup.deleteNote')}</p>}
        {errorText}
      </Dialog>}
    </div>
  )
}
