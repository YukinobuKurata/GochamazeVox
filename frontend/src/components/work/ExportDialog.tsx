import { useEffect, useId, useState, type ReactNode, type RefObject } from 'react'
import { ApiError } from '../../api/client'
import {
  files, google, scriptExport,
  type GoogleStatus, type ScriptExportFormat, type SourceInfo,
} from '../../api/work'
import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { timestampSuffix } from '../../app/fileNames'
import { Dialog } from '../ui/Dialog'
import { AudioExportDialog } from './AudioExportDialog'

function ensureSuffix(rawPath: string, fmt: 'csv' | 'xlsx'): string {
  const trimmed = rawPath.trim()
  if (!trimmed) return ''
  const lower = trimmed.toLowerCase()
  const want = `.${fmt}`
  if (lower.endsWith(want)) return trimmed
  if (fmt === 'csv' && lower.endsWith('.xlsx')) return trimmed.slice(0, -5) + '.csv'
  if (fmt === 'xlsx' && lower.endsWith('.csv')) return trimmed.slice(0, -4) + '.xlsx'
  return trimmed + want
}

type ExportProps = {
  open: boolean
  source: SourceInfo | null
  saveDetail?: RefObject<(() => Promise<boolean>) | null>
  onClose: () => void
  onSaved: () => void
  onWriteback: () => void
}

export function ExportDialog(props: ExportProps) {
  if (!props.open) return null
  return <ExportChoices {...props} />
}

function ExportChoices(props: ExportProps) {
  const { t } = useI18n()
  const [kind, setKind] = useState<'script' | 'audio'>('script')
  const radioName = useId()
  const choices = (
    <div className="export-opts" role="radiogroup" aria-label={t('export.what')}>
      {(['audio', 'script'] as const).map((value) => <label key={value} className={kind === value ? 'opt on' : 'opt'}>
        <input type="radio" name={radioName} checked={kind === value} onChange={() => setKind(value)} />
        <span className="t">{t(`export.what.${value}`)}</span>
        <span className="d">{t(`export.what.${value}.desc`)}</span>
      </label>)}
    </div>
  )
  return <>
    <ScriptExportDialog {...props} open={kind === 'script'} choices={choices} />
    <AudioExportDialog {...props} open={kind === 'audio'} choices={choices} />
  </>
}

function ScriptExportDialog({
  open,
  source,
  saveDetail,
  onClose,
  onSaved,
  choices,
}: ExportProps & { choices: ReactNode }) {
  const { t } = useI18n()
  const work = useWork()
  const [format, setFormat] = useState<ScriptExportFormat>('csv')
  const [path, setPath] = useState('')
  const [title, setTitle] = useState('')
  const [connect, setConnect] = useState(true)
  const [account, setAccount] = useState<GoogleStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [overwritePath, setOverwritePath] = useState<string | null>(null)
  const pathId = useId()
  const titleId = useId()

  // Reset fields only when the dialog opens (background source reloads must not wipe user input or errors).
  useEffect(() => {
    if (!open) return
    setFormat('csv')
    setPath('')
    setTitle(work.project?.name ?? '')
    setConnect(!source)
    setBusy(false)
    setError(null)
    setOverwritePath(null)
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!open || format !== 'google') return
    let active = true
    google.status().then((status) => { if (active) setAccount(status) }).catch(() => undefined)
    return () => { active = false }
  }, [open, format])

  useEffect(() => {
    if (!open || format !== 'google' || account?.sign_in !== 'pending') return
    const timer = window.setInterval(() => {
      google.status().then(setAccount).catch(() => undefined)
    }, 2000)
    return () => window.clearInterval(timer)
  }, [open, format, account?.sign_in])

  const changeFormat = (next: ScriptExportFormat) => {
    setFormat(next)
    setError(null)
    if ((next === 'csv' || next === 'xlsx') && path.trim()) {
      setPath(ensureSuffix(path, next))
    }
  }

  const chooseSavePath = async () => {
    if (format === 'google') return
    setError(null)
    // Q-11a: a first save gets a dated name; once a source is connected, keep its plain name so it can be overwritten.
    const defaultName = `${work.project?.name || 'script'}${source ? '' : timestampSuffix()}.${format}`
    // Open where the file is saved now (Q-12b).
    const picked = await scriptExport.chooseSavePath(format, defaultName, path).catch(() => ({ path: null }))
    if (picked.path) setPath(ensureSuffix(picked.path, format))
  }

  const chooseClientSecret = async () => {
    const picked = await files.choose('file', 'json').catch(() => ({ path: null }))
    if (picked.path) setAccount(await google.clientSecret(picked.path).catch(() => account))
  }

  const submit = async (overwrite: boolean) => {
    if (!work.projectId || busy) return
    const finalPath = format === 'google' ? '' : ensureSuffix(path, format)
    if (format !== 'google' && finalPath !== path) setPath(finalPath)
    setBusy(true)
    setError(null)
    setOverwritePath(null)
    try {
      await saveDetail?.current?.()
      const result = await scriptExport.save(work.projectId, {
        format,
        path: finalPath,
        title: format === 'google' ? title.trim() : '',
        connect_as_source: connect,
        overwrite,
      })
      await work.reloadProjects()
      await work.reload()
      onSaved()
      onClose()
      work.showToast({
        key: result.connected ? 'export.done.connected' : 'export.done',
        tone: 'ok',
      })
    } catch (err) {
      if (err instanceof ApiError && err.code === 'file_exists' && !overwrite) {
        setOverwritePath(String(err.params.path ?? finalPath))
      } else if (err instanceof ApiError) {
        setError(t(err.messageKey, err.params as Record<string, string | number>))
      } else {
        setError(String(err))
      }
    } finally {
      setBusy(false)
    }
  }

  const googleReady = Boolean(account?.signed_in && account?.can_write)
  const canSave = Boolean(
    work.projectId
    && !busy
    && (format === 'google' ? (title.trim().length > 0 && googleReady) : path.trim().length > 0),
  )

  return (
    <>
      <Dialog
        open={open}
        onClose={onClose}
        wide
        title={t('export.title')}
        subtitle={t('export.subtitle')}
        footer={
          <>
            <span className="num">{t('export.lines', { n: work.lines.length })}</span>
            <span className="spacer" />
            <button className="btn" type="button" autoFocus onClick={onClose}>{t('common.cancel')}</button>
            <button className="btn primary" type="button" disabled={!canSave} onClick={() => { void submit(false) }}>
              {busy ? t('export.saving') : t('export.save')}
            </button>
          </>
        }
      >
        {choices}

        <section className="box">
          <h3>{t('export.format')}</h3>
          <div className="export-section">
            <div className="choice" role="radiogroup" aria-label={t('export.format')}>
              <label>
                <input type="radio" name="export-fmt" checked={format === 'csv'} onChange={() => changeFormat('csv')} />
                {t('export.format.csv')}
              </label>
              <label>
                <input type="radio" name="export-fmt" checked={format === 'xlsx'} onChange={() => changeFormat('xlsx')} />
                {t('export.format.xlsx')}
              </label>
              <label>
                <input type="radio" name="export-fmt" checked={format === 'google'} onChange={() => changeFormat('google')} />
                {t('export.format.google')}
              </label>
            </div>
            <p className="muted">
              {format === 'csv'
                ? t('export.format.csv.hint')
                : format === 'xlsx'
                  ? t('export.format.xlsx.hint')
                  : t('export.format.google.hint')}
            </p>

            {format !== 'google' ? (
              <div className="formrow">
                <label htmlFor={pathId}>{t('export.path')}</label>
                <div style={{ display: 'flex', gap: '.4rem' }}>
                  <input
                    autoComplete="off"
                    id={pathId}
                    type="text"
                    value={path}
                    placeholder={`C:\\…\\${work.project?.name || '台本'}.${format}`}
                    onChange={(e) => { setPath(e.target.value); setError(null) }}
                  />
                  <button className="btn" type="button" onClick={() => { void chooseSavePath() }}>
                    {t('export.path.choose')}
                  </button>
                </div>
              </div>
            ) : (
              <>
                {account && !account.signed_in && (
                  <div className="note export-warn" role="note">
                    {account.has_client_secret ? t('np.google.signin') : t('np.google.secret')}
                    {account.has_client_secret ? (
                      <button
                        className="btn small"
                        type="button"
                        disabled={account.sign_in === 'pending'}
                        onClick={() => { void google.signIn().then(setAccount) }}
                      >
                        {account.sign_in === 'pending' ? t('np.google.waiting') : t('np.google.button')}
                      </button>
                    ) : (
                      <button className="btn small" type="button" onClick={() => { void chooseClientSecret() }}>
                        {t('np.google.choose')}
                      </button>
                    )}
                    {account.error && <span style={{ color: 'var(--bad)' }}> {account.error}</span>}
                  </div>
                )}
                {account && account.signed_in && !account.can_write && (
                  <div className="note export-warn" role="note">
                    <span className="warning-icon" aria-hidden="true">!</span>
                    <span>{t('export.google.write_needed')}</span>
                  </div>
                )}
                <div className="formrow">
                  <label htmlFor={titleId}>{t('export.google.title')}</label>
                  <input
                    autoComplete="off"
                    id={titleId}
                    type="text"
                    maxLength={200}
                    value={title}
                    onChange={(e) => { setTitle(e.target.value); setError(null) }}
                  />
                </div>
              </>
            )}

            <label className="export-connect">
              <input type="checkbox" checked={connect} onChange={(e) => setConnect(e.target.checked)} />
              <span>{t('export.connect')}</span>
            </label>
            {source && connect && (
              <div className="note export-warn" role="status">
                <span className="warning-icon" aria-hidden="true">!</span>
                <span>{t('export.connect.replace')}</span>
              </div>
            )}
          </div>
        </section>

        {error && <p role="alert" className="error" style={{ margin: '.4rem 0 0' }}>{error}</p>}
      </Dialog>

      <Dialog
        open={Boolean(overwritePath)}
        onClose={() => setOverwritePath(null)}
        title={t('export.overwrite.title')}
        footer={
          <>
            <span className="spacer" />
            <button className="btn" type="button" autoFocus onClick={() => setOverwritePath(null)}>
              {t('common.cancel')}
            </button>
            <button className="btn primary" type="button" disabled={busy} onClick={() => { void submit(true) }}>
              {t('export.overwrite.confirm')}
            </button>
          </>
        }
      >
        <p>{t('export.overwrite.note')}</p>
        {overwritePath && (
          <div className="path-box">
            <code className="path-value">{overwritePath}</code>
          </div>
        )}
      </Dialog>
    </>
  )
}
