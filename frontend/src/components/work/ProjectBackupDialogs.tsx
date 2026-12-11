import { useEffect, useState } from 'react'
import { backups, projectArchives } from '../../api/backups'
import { ApiError } from '../../api/client'
import { system } from '../../api/work'
import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { Dialog } from '../ui/Dialog'

export type ProjectBackupMode = 'duplicate' | 'archive' | 'read-archive'

const titles = {
  duplicate: 'backup.project.duplicate',
  archive: 'backup.project.archive',
  'read-archive': 'backup.project.read',
} as const

export function ProjectBackupDialogs({ mode, onClose }: { mode: ProjectBackupMode; onClose: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const [copyTakes, setCopyTakes] = useState(false)
  const [directory, setDirectory] = useState('')
  const [path, setPath] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [savedPath, setSavedPath] = useState<string | null>(null)
  const reading = mode === 'read-archive'
  const saving = mode === 'archive'

  useEffect(() => {
    if (!saving) return
    let active = true
    backups.list().then((result) => {
      if (active) setDirectory((current) => current || result.directory)
    }).catch((e) => {
      if (active) setError(t(e instanceof ApiError ? e.messageKey : 'error.internal_error'))
    })
    return () => { active = false }
  }, [saving, t])

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError(null)
    try { await action() }
    catch (e) { setError(t(e instanceof ApiError ? e.messageKey : 'error.internal_error')) }
    finally { setBusy(false) }
  }

  function choose() {
    void run(async () => {
      // Open where the dialog already points (Q-12b).
      const result = await backups.choose(reading ? 'zip' : 'folder', reading ? path : directory)
      if (result.path) (reading ? setPath : setDirectory)(result.path)
    })
  }

  function apply() {
    void run(async () => {
      if (saving && work.projectId) {
        const result = await projectArchives.save(work.projectId, directory)
        setSavedPath(result.path)
        return
      }
      if (!reading && !work.projectId) return
      const result = reading ? await projectArchives.read(path) : await projectArchives.duplicate(work.projectId!, copyTakes)
      await work.reloadProjects()
      await work.selectProject(result.id)
      onClose()
    })
  }

  const unavailable = !reading && !work.projectId ? t('work.noproject')
    : busy ? t('backup.working')
    : reading && !path ? t('backup.project.pickZip')
    : saving && !directory ? t('backup.pickFolder')
    : undefined

  return (
    <Dialog open onClose={onClose} title={t(titles[mode])}
      subtitle={reading ? undefined : work.project?.name}
      footer={<>
        <span className="spacer" />
        <button className="btn" type="button" autoFocus onClick={onClose}>{t(savedPath ? 'common.close' : 'common.cancel')}</button>
        {!savedPath && <button className="btn primary" type="button" title={unavailable} disabled={Boolean(unavailable)} onClick={apply}>
          {t(reading ? 'backup.read' : saving ? 'common.save' : 'backup.copy')}
        </button>}
      </>}>
      {savedPath ? <>
        <p role="status" className="backup-ok">✓ {t('backup.project.savedShort')}</p>
        <div className="path-box">
          <code className="path-value">{savedPath}</code>
          <button className="btn small" type="button" onClick={() => { void system.reveal(savedPath).catch(() => undefined) }}>{t('common.openFolder')}</button>
        </div>
      </> : <>
        <p>{t(reading ? 'backup.project.readNote' : saving ? 'backup.project.archiveNote' : 'backup.project.copyNote')}</p>
        {mode === 'duplicate' && <label className="paste-option">
          <input type="checkbox" checked={copyTakes} disabled={busy} title={busy ? t('backup.working') : undefined}
            onChange={(event) => setCopyTakes(event.target.checked)} />
          {t('backup.project.copyTakes')}
        </label>}
        {(reading || saving) && <div className="path-box">
          <div className="path-label">{t(reading ? 'backup.project.zipFile' : 'backup.directory')}</div>
          <code className="path-value">{reading ? path : directory}</code>
          <button className="btn small" type="button" disabled={busy} title={busy ? t('backup.working') : undefined} onClick={choose}>
            {t(reading ? 'backup.project.pickZip' : 'backup.changeFolder')}
          </button>
        </div>}
        {busy && <p role="status">{t('backup.working')}</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </>}
    </Dialog>
  )
}
