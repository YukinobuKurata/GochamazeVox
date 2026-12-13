import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { lines as linesApi, projects as projectsApi, type SourceInfo } from '../api/work'
import { useI18n } from '../i18n'
import { LineDetail } from '../components/work/LineDetail'
import { LineList } from '../components/work/LineList'
import { PlayerDock } from '../components/work/PlayerDock'
import { PlayerProvider } from '../components/work/player'
import { ProgressBar } from '../components/work/ProgressBar'
import { BulkEditDialog, DeleteDialog, EditProjectDialog, NewProjectDialog, PasteDialog, SourceDialog, type PendingProject } from '../components/work/ProjectDialogs'
import { ProjectBar, type DialogName } from '../components/work/ProjectBar'
import { ProjectBackupDialogs } from '../components/work/ProjectBackupDialogs'
import { ImportDialog, WritebackDialog } from '../components/work/SyncDialogs'
import { TakePanel } from '../components/work/TakePanel'
import { DEFAULT_FILTERS } from '../state/filters'
import { useWork, WorkProvider } from '../state/WorkProvider'
import { useHistoryShortcuts, type HistoryStore } from '../state/history'

// The export dialog is large (audio export, subtitles) and opened rarely: load it on first use (UI_RULES 8).
const ExportDialog = lazy(() => import('../components/work/ExportDialog').then((m) => ({ default: m.ExportDialog })))

const ActivityDialog = lazy(() => import('../components/work/ActivityDialog'))

const STORE_LEFT = 'work.left'

function WorkBody() {
  const { t } = useI18n()
  const work = useWork()
  const [dialog, setDialog] = useState<DialogName | 'bulk'>(null)
  const [pendingProject, setPendingProject] = useState<PendingProject | null>(null)
  const [source, setSource] = useState<SourceInfo | null>(null)
  const [undoing, setUndoing] = useState(false)
  const [detailRevision, setDetailRevision] = useState(0)
  const [left, setLeft] = useState(() => { try { return Number(localStorage.getItem(STORE_LEFT)) || 54 } catch { return 54 } })
  const split = useRef<HTMLDivElement>(null)
  const saveDetail = work.saveDetail
  const jumpTo = useRef<string | null>(null)
  useHistoryShortcuts(work.projectId !== null, work.applyHistory, dialog !== null)
  const focus = work.lines.find((l) => l.id === work.focusId) ?? null

  const loadSource = useCallback(() => {
    if (!work.projectId) { setSource(null); return }
    projectsApi.get(work.projectId).then((p) => setSource(p.source)).catch(() => setSource(null))
  }, [work.projectId])
  useEffect(loadSource, [loadSource, work.takesVersion, dialog === null])
  useEffect(() => { try { localStorage.setItem(STORE_LEFT, String(left)) } catch { /* ignore */ } }, [left])
  useEffect(() => { if (!work.focusId && work.visible[0]) work.setFocusId(work.visible[0].id) }, [work.visible, work.focusId]) // eslint-disable-line react-hooks/exhaustive-deps

  const drag = (event: React.PointerEvent) => {
    const element = split.current
    if (!element) return
    event.preventDefault()
    const rect = element.getBoundingClientRect()
    const move = (e: PointerEvent) => setLeft(Math.round(Math.max(15, Math.min(75, ((e.clientX - rect.left) / rect.width) * 100))))
    const up = () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up) }
    window.addEventListener('pointermove', move); window.addEventListener('pointerup', up)
  }
  const keySplit = (event: React.KeyboardEvent) => {
    if (event.key === 'ArrowLeft') setLeft((v) => Math.max(15, v - 2))
    else if (event.key === 'ArrowRight') setLeft((v) => Math.min(75, v + 2))
  }
  const close = () => setDialog(null)
  const addLine = () => { if (work.projectId) void work.run(async () => { const r = await linesApi.add(work.projectId!, { after_id: work.focusId }); await work.reload(); work.setFocusId(r.id) }) }
  const style = useMemo(() => ({ '--left': `${left}%` }) as React.CSSProperties, [left])

  const empty = work.loaded && work.projects.length === 0
  return (
    <div className="screen">
      <ProjectBar source={source} onOpen={setDialog} onAddLine={addLine} />
      {empty ? (
        <div className="first-run"><h2>{t('first.title')}</h2><ol><li>{t('first.1')}</li><li>{t('first.2')}</li></ol>
          <button className="btn primary" type="button" onClick={() => setDialog('new')}>{t('work.newproject')}</button></div>
      ) : (
        <div className="worksplit" ref={split} style={style}>
          <LineList jumpTo={jumpTo} onBulkEdit={() => setDialog('bulk')} saveDetail={saveDetail} />
          <div className="splitter" role="separator" aria-orientation="vertical" aria-label={t('work.splitter')} aria-valuemin={15} aria-valuemax={75} aria-valuenow={left} tabIndex={0}
            title={t('work.splitter.hint')} onPointerDown={drag} onKeyDown={keySplit} onDoubleClick={() => setLeft(54)} />
          <section className="pane detail" aria-label={t('work.detail.pane')}>
            <LineDetail revision={`${detailRevision}:${work.detailRevision}`} line={focus} saveRef={saveDetail} />
            <TakePanel line={focus} saveDetail={saveDetail} onLineChanged={() => setDetailRevision((v) => v + 1)} />
          </section>
        </div>
      )}
      <div>
        <PlayerDock />
        <ProgressBar />
      </div>
      {work.toast && <div className={`toast ${work.toast.actionLabel ? 'ok history-success' : work.toast.undo ? 'undo-warning' : work.toast.tone}`}
        onMouseEnter={() => work.holdToast('hover', true)} onMouseLeave={() => work.holdToast('hover', false)}
        onFocus={() => work.holdToast('focus', true)}
        onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) work.holdToast('focus', false) }}>
        <span role="status">
          {work.toast.undo && !work.toast.actionLabel && <span className="warning-icon" aria-hidden="true">!</span>}
          {(!work.toast.undo || work.toast.actionLabel) && work.toast.tone === 'ok' && <span className="toast-icon" aria-hidden="true">✓</span>}
          {t(work.toast.key, work.toast.params)}
        </span>
        {work.toast.undo && <>
          <button className="btn small" type="button" disabled={undoing || Boolean(work.toast.historyProjectId && work.historyBusy)}
            title={undoing || Boolean(work.toast.historyProjectId && work.historyBusy) ? t('work.history.busy') : undefined} onClick={async () => {
            const undo = work.toast?.undo
            if (!undo) return
            setUndoing(true)
            try { await work.run(undo, work.toast?.historyProjectId ? undefined : work.toast?.undoMessage ?? 'work.undo.done') } finally { setUndoing(false) }
          }}>{t(work.toast.actionLabel ?? 'work.line.undo')}</button>
          <button className="btn small" type="button" aria-label={t('work.line.dismiss')} onClick={() => work.showToast(null)}>×</button>
        </>}
      </div>}
      <NewProjectDialog open={dialog === 'new'} onClose={close} onReadZip={() => setDialog('read-archive')}
        onPendingImport={(draft) => { setPendingProject(draft); setDialog('import') }} />
      {(dialog === 'duplicate' || dialog === 'archive' || dialog === 'read-archive') &&
        <ProjectBackupDialogs key={dialog} mode={dialog} onClose={() => setDialog((current) => current === dialog ? null : current)} />}
      <EditProjectDialog open={dialog === 'edit'} onClose={close} />
      <DeleteDialog open={dialog === 'delete'} onClose={close} />
      <SourceDialog open={dialog === 'source'} onClose={close} onOpen={setDialog} />
      <PasteDialog open={dialog === 'paste'} onClose={close} />
      <BulkEditDialog open={dialog === 'bulk'} onClose={close} />
      <ImportDialog open={dialog === 'import'} pendingProject={pendingProject} onClose={() => { setPendingProject(null); close(); loadSource() }} />
      <WritebackDialog open={dialog === 'writeback'} onClose={() => { close(); loadSource() }} />
      {dialog === 'activity' && work.projectId && <Suspense fallback={null}>
        <ActivityDialog key={work.projectId} projectId={work.projectId} onClose={() => {
          close()
          requestAnimationFrame(() => document.getElementById('proj-menu-btn')?.focus())
        }} onShow={(id) => {
          if (!work.visible.some((line) => line.id === id)) work.setFilters(DEFAULT_FILTERS)
          jumpTo.current = id
          work.setFocusId(id)
          close()
        }} />
      </Suspense>}
      {dialog === 'export' && <Suspense fallback={null}>
        <ExportDialog key={work.projectId} open source={source} saveDetail={saveDetail}
          onClose={close} onSaved={loadSource} onWriteback={() => setDialog('writeback')} />
      </Suspense>}
    </div>
  )
}

export function WorkScreen({ historyStore }: { historyStore?: HistoryStore }) {
  return (
    <WorkProvider historyStore={historyStore}>
      <WorkWithPlayer />
    </WorkProvider>
  )
}
function WorkWithPlayer() {
  const work = useWork()
  return <PlayerProvider onNowChange={work.setFocusId}><WorkBody /></PlayerProvider>
}
