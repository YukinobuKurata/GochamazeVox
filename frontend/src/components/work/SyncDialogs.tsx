import { useEffect, useState } from 'react'
import { newSourceApi, projectLocations, sync, type ImportPreview, type WritebackPreview } from '../../api/work'
import { ApiError } from '../../api/client'
import { formatLocalDateTime } from '../../app/dateTime'
import { useI18n, type MessageKey } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { Dialog } from '../ui/Dialog'
import type { PendingProject } from './ProjectDialogs'

const COLUMN_KEY: Record<string, MessageKey> = {
  order: 'col.order', generate: 'col.generate', speaker: 'col.speaker', voice_caption: 'col.voice_caption', text: 'col.text', reading: 'col.reading',
  ref_set_name: 'col.ref_set_name', style_caption: 'col.style_caption', speed: 'col.speed', seed: 'col.seed',
  result_adopted: 'col.result_adopted', result_exported: 'col.result_exported', result_duration: 'col.result_duration',
}
const OK_CODES = new Set(['next_id'])

function Issues({ issues, onFix }: { issues: ImportPreview['issues']; onFix?: () => void }) {
  const { t } = useI18n()
  if (issues.length === 0) return <p className="muted">{t('sync.issues.none')}</p>
  const shown = issues.slice(0, 60)
  return (
    <div className="checklist">
      {shown.map((issue, i) => (
        <div className="c" key={i} style={{ display: 'flex', gap: '.5rem', padding: '.2rem 0' }}>
          <span className="wm" style={{ color: 'var(--warn)' }}>!</span>
          <span>{issue.id ? `ID ${issue.id}：` : issue.row ? `${t('sync.row')} ${issue.row}：` : ''}{t(`issue.${issue.code}` as MessageKey, issue.params as Record<string, string | number>)}</span>
        </div>
      ))}
      {issues.length > shown.length && <p className="muted">{t('sync.issues.more', { n: issues.length - shown.length })}</p>}
      {onFix && <button className="btn small" type="button" onClick={onFix}>{t('sync.issues.chars')}</button>}
    </div>
  )
}

function useErrorText() {
  const { t } = useI18n()
  return (error: unknown): string => (error instanceof ApiError ? t(error.messageKey, error.params as Record<string, string | number>) : String(error))
}

export function ImportDialog({ open, onClose, pendingProject }: { open: boolean; onClose: () => void; pendingProject?: PendingProject | null }) {
  const { t } = useI18n()
  const work = useWork()
  const errorText = useErrorText()
  const [preview, setPreview] = useState<ImportPreview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [choices, setChoices] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open) return
    if (!pendingProject && !work.projectId) return
    setPreview(null); setError(null); setChoices({})
    const load = pendingProject ? newSourceApi.preview(pendingProject.source) : sync.importPreview(work.projectId!)
    load.then((p) => { setPreview(p); setChoices(Object.fromEntries(p.conflicts.map((c) => [c.conflict_id, 'source']))) }).catch((e) => setError(errorText(e)))
  }, [open, work.projectId, pendingProject]) // eslint-disable-line react-hooks/exhaustive-deps
  const apply = async () => {
    if (!preview) return
    setBusy(true)
    try {
      if (pendingProject) {
        const created = await newSourceApi.createProject(pendingProject.name, preview.preview_id)
        work.showToast({ key: 'sync.import.done', tone: 'ok' })
        await work.selectProject(created.project.id)
        onClose()
      } else if (work.projectId) {
        await sync.importApply(work.projectId, preview.preview_id, choices)
        work.showToast({ key: 'sync.import.done', tone: 'ok' })
        await work.reload()
        onClose()
      }
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const openSourceLocation = () => {
    if (!work.projectId) return
    setError(null)
    void projectLocations.revealSource(work.projectId).catch((e) => setError(errorText(e)))
  }
  const openProjectFolder = () => {
    if (!work.projectId) return
    setError(null)
    void projectLocations.openFolder(work.projectId).catch((e) => setError(errorText(e)))
  }
  const p = preview
  const stale = p ? p.changes.filter((c) => c.columns.some((x) => x.key !== 'order')).length : 0
  const nothing = p && !(p.new.length || p.changes.length || p.passthrough_only.length || p.gone.length || p.conflicts.length || p.restored.length)
  return (
    <Dialog open={open} onClose={onClose} wide title={t('sync.import.title')} subtitle={p ? `${p.source.display_name}${p.source.last_imported_at ? ` ／ ${t('sync.last')}：${formatLocalDateTime(p.source.last_imported_at)}` : ''}` : undefined}
      footer={<><span className="num" style={{ fontSize: 12 }}>{p ? t('sync.import.summary', { a: p.new.length, b: stale, c: p.gone.length }) : ''}</span><span className="spacer" />
        <button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" disabled={!p || busy || (!pendingProject && Boolean(nothing && !p.issues.length))} onClick={() => { void apply() }}>{t('sync.apply')}</button></>}>
      {!pendingProject && work.projectId && (
        <div className="dialog-locations">
          <button className="btn small" type="button" onClick={openSourceLocation}>{t('work.source.open')}</button>
          <button className="btn small" type="button" onClick={openProjectFolder}>{t('work.project.openFolder')}</button>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {!p && !error && <p className="muted">{t('work.loading')}</p>}
      {p && <>
        <div className="chips">
          {p.conflicts.length > 0 && <span className="chip warn">{t('sync.conflict')} {p.conflicts.length}</span>}
          <span className="chip">{t('sync.new')} {p.new.length}</span><span className="chip">{t('sync.voice')} {stale}</span>
          <span className="chip">{t('sync.pass')} {p.passthrough_only.length}</span><span className="chip">{t('sync.gone')} {p.gone.length}</span>
          {p.issues.length > 0 && <span className="chip warn">{t('sync.issues')} {p.issues.length}</span>}
        </div>
        {nothing && <p>{t('sync.import.nothing')}</p>}
        {p.conflicts.length > 0 && <section className="box bad"><h3>{t('sync.conflict.title')}</h3>
          <table><thead><tr><th>ID</th><th>{t('sync.column')}</th><th>{t('sync.app.value')}</th><th>{t('sync.source.value')}</th><th>{t('sync.keep')}</th></tr></thead><tbody>
            {p.conflicts.map((c) => <tr key={c.conflict_id}><td className="num">{c.id}</td><td>{t(COLUMN_KEY[c.key])}</td><td>{c.app}</td><td>{c.source}</td>
              <td><div className="choice"><label><input type="radio" name={c.conflict_id} checked={choices[c.conflict_id] === 'source'} onChange={() => setChoices({ ...choices, [c.conflict_id]: 'source' })} />{t('sync.source.value')}</label>
                <label><input type="radio" name={c.conflict_id} checked={choices[c.conflict_id] === 'app'} onChange={() => setChoices({ ...choices, [c.conflict_id]: 'app' })} />{t('sync.app.value')}</label></div></td></tr>)}
          </tbody></table></section>}
        {p.new.length > 0 && <section className="box"><h3>{t('sync.new')} <span className="muted">{p.new.length}</span></h3>
          <table><thead><tr><th>ID</th><th>{t('work.detail.order')}</th><th>{t('work.col.speaker')}</th><th>{t('work.col.text')}</th></tr></thead><tbody>
            {p.new.slice(0, 50).map((n) => <tr key={n.id}><td className="num">{n.id}</td><td className="num">{n.order}</td><td>{n.speaker}</td><td>{n.text}</td></tr>)}</tbody></table>
          {p.new.length > 50 && <p className="muted" style={{ padding: '0 .7rem' }}>{t('sync.issues.more', { n: p.new.length - 50 })}</p>}</section>}
        {p.changes.length > 0 && <section className="box"><h3>{t('sync.voice')} <span className="muted">{t('sync.voice.note')}</span></h3>
          <table><thead><tr><th>ID</th><th>{t('sync.column')}</th><th>{t('sync.before')}</th><th>{t('sync.after')}</th></tr></thead><tbody>
            {p.changes.flatMap((c) => c.columns.map((x) => <tr key={`${c.line_id}${x.key}`}><td className="num">{c.id}</td><td>{t(COLUMN_KEY[x.key])}</td><td>{x.before || t('sync.empty')}</td><td style={{ color: 'var(--accent)' }}>{x.after || t('sync.empty')}</td></tr>))}</tbody></table></section>}
        {p.passthrough_only.length > 0 && <details className="box"><summary style={{ padding: '.45rem .7rem', cursor: 'pointer', fontWeight: 700 }}>{t('sync.pass')} <span className="muted">{p.passthrough_only.length}</span></summary>
          <div style={{ padding: '.4rem .7rem' }}>{p.passthrough_only.map((x) => `ID ${x.id}：${x.columns.join('、')}`).join(' ／ ')}</div></details>}
        {(p.gone.length > 0 || p.restored.length > 0) && <section className="box"><h3>{t('sync.gone')} <span className="muted">{p.gone.length}</span></h3>
          {p.gone.length > 0 && <><p style={{ padding: '0 .7rem' }}>{t('sync.gone.note')}</p>
            <table><thead><tr><th>ID</th><th>{t('work.col.speaker')}</th><th>{t('work.col.text')}</th><th>{t('work.takes')}</th></tr></thead><tbody>
              {p.gone.map((g) => <tr key={g.line_id}><td className="num">{g.id}</td><td>{g.speaker || '—'}</td><td>{g.text}</td><td className="num">{g.takes ? t('sync.gone.takes', { n: g.takes }) : '—'}</td></tr>)}</tbody></table></>}
          {p.restored.length > 0 && <p style={{ padding: '0 .7rem' }}>{t('sync.restored', { ids: p.restored.map((r) => r.id).join('、') })}</p>}</section>}
        <section className="box"><h3>{t('sync.columns')}</h3><div style={{ padding: '.4rem .7rem', fontSize: 13 }}>
          <div><b>{t('sync.columns.known')}</b>（{p.columns.known.length}）：{p.columns.known.join('、')}</div>
          <div><b>{t('sync.columns.pass')}</b>（{p.columns.passthrough.length}）：{p.columns.passthrough.join('、') || '—'}</div>
          <div className="muted">{t('sync.nextid', { n: p.next_id })}</div></div></section>
        <section className="box"><h3>{t('sync.check')}</h3><div style={{ padding: '.4rem .7rem' }}><Issues issues={p.issues.filter((i) => !OK_CODES.has(i.code))} /></div></section>
      </>}
    </Dialog>
  )
}

export function WritebackDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const errorText = useErrorText()
  const [reorder, setReorder] = useState(true)
  const [preview, setPreview] = useState<WritebackPreview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [choices, setChoices] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!open || !work.projectId) return
    setPreview(null); setError(null)
    sync.writebackPreview(work.projectId, reorder).then((p) => { setPreview(p); setChoices(Object.fromEntries(p.conflicts.map((c) => [c.conflict_id, 'app']))) }).catch((e) => setError(errorText(e)))
  }, [open, work.projectId, reorder]) // eslint-disable-line react-hooks/exhaustive-deps
  const apply = async () => {
    if (!preview || !work.projectId) return
    setBusy(true)
    try { await sync.writebackApply(work.projectId, preview.preview_id, choices, reorder); work.showToast({ key: 'sync.writeback.done', tone: 'ok' }); await work.reload(); onClose() }
    catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const openSourceLocation = () => {
    if (!work.projectId) return
    setError(null)
    void projectLocations.revealSource(work.projectId).catch((e) => setError(errorText(e)))
  }
  const openProjectFolder = () => {
    if (!work.projectId) return
    setError(null)
    void projectLocations.openFolder(work.projectId).catch((e) => setError(errorText(e)))
  }
  const p = preview
  const cellRows = p ? [...p.writes, ...p.result_writes] : []
  const blocked = p?.warnings.includes('source_open_in_excel')
  return (
    <Dialog open={open} onClose={onClose} wide title={t('sync.writeback.title')} subtitle={p ? p.source.display_name : undefined}
      footer={<><span className="num" style={{ fontSize: 12 }}>{p ? t('sync.writeback.summary', { a: cellRows.length, b: p.appended.length, c: p.conflicts.length }) : ''}</span><span className="spacer" />
        <button className="btn" type="button" onClick={onClose}>{t('common.cancel')}</button>
        <button className="btn primary" type="button" disabled={!p || busy || p.nothing_to_write || Boolean(blocked)} onClick={() => { void apply() }}>{t('sync.writeback.apply')}</button></>}>
      {work.projectId && (
        <div className="dialog-locations">
          <button className="btn small" type="button" onClick={openSourceLocation}>{t('work.source.open')}</button>
          <button className="btn small" type="button" onClick={openProjectFolder}>{t('work.project.openFolder')}</button>
        </div>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {!p && !error && <p className="muted">{t('work.loading')}</p>}
      {p && <>
        <p className="muted">{t('sync.writeback.values')}</p>
        {p.warnings.map((w) => <div key={w} className="note" role="note">{t(`sync.warn.${w}` as MessageKey)}</div>)}
        {p.source_changed > 0 && <div className="note" role="note">{t('sync.writeback.srcchanged', { n: p.source_changed })}</div>}
        {p.nothing_to_write && <p>{t('sync.writeback.nothing')}</p>}
        {p.conflicts.length > 0 && <section className="box bad"><h3>{t('sync.conflict.title')}</h3>
          <table><thead><tr><th>ID</th><th>{t('sync.column')}</th><th>{t('sync.app.value')}</th><th>{t('sync.source.now')}</th><th>{t('sync.keep')}</th></tr></thead><tbody>
            {p.conflicts.map((c) => <tr key={c.conflict_id}><td className="num">{c.id}</td><td>{t(COLUMN_KEY[c.key])}</td><td>{c.app}</td><td>{c.source}</td>
              <td><div className="choice"><label><input type="radio" name={c.conflict_id} checked={choices[c.conflict_id] === 'app'} onChange={() => setChoices({ ...choices, [c.conflict_id]: 'app' })} />{t('sync.app.value')}</label>
                <label><input type="radio" name={c.conflict_id} checked={choices[c.conflict_id] === 'source'} onChange={() => setChoices({ ...choices, [c.conflict_id]: 'source' })} />{t('sync.source.value')}</label></div></td></tr>)}</tbody></table></section>}
        {cellRows.length > 0 && <section className="box"><h3>{t('sync.cells')} <span className="muted">{cellRows.length}</span></h3>
          <table><thead><tr><th>ID</th><th>{t('sync.column')}</th><th>{t('sync.source.now')}</th><th>{t('sync.after')}</th></tr></thead><tbody>
            {cellRows.slice(0, 80).map((w, i) => <tr key={i}><td className="num">{w.id}</td><td>{t(COLUMN_KEY[w.key])}</td><td>{w.source || t('sync.empty')}</td><td style={{ color: 'var(--accent)' }}>{w.app || t('sync.empty')}</td></tr>)}</tbody></table></section>}
        {p.new_columns.length > 0 && <div className="note" role="note">{t('sync.newcolumns', { names: p.new_columns.join('、') })}</div>}
        {p.appended.length > 0 && <section className="box"><h3>{t('sync.appended')} <span className="muted">{p.appended.length}</span></h3>
          <table><thead><tr><th>ID</th><th>{t('work.col.speaker')}</th><th>{t('work.col.text')}</th></tr></thead><tbody>
            {p.appended.map((a) => <tr key={a.id}><td className="num">{a.id}</td><td>{a.speaker}</td><td>{a.text}</td></tr>)}</tbody></table><p className="muted" style={{ padding: '0 .7rem' }}>{t('sync.appended.note')}</p></section>}
        {p.unwritable.length > 0 && <section className="box bad"><h3>{t('sync.unwritable')}</h3><p style={{ padding: '0 .7rem' }}>{t('sync.unwritable.note')}</p>
          <p style={{ padding: '0 .7rem' }}>{p.unwritable.map((u) => `ID ${u.id}：${t(COLUMN_KEY[u.key])}`).join(' ／ ')}</p></section>}
        {p.reorder.available && <section className="box"><h3>{t('sync.reorder')}</h3><div style={{ padding: '.4rem .7rem' }}>
          <label className="inline"><input type="checkbox" checked={reorder} onChange={(e) => setReorder(e.target.checked)} /> {t('sync.reorder.check')}</label>
          {reorder && p.reorder.blocked_by.length > 0 && <p style={{ color: 'var(--warn)' }}>{t('sync.reorder.blocked', { why: p.reorder.blocked_by.map((b) => t(`sync.blocked.${b}` as MessageKey)).join('、') })}</p>}
          {reorder && p.reorder.blocked_by.length === 0 && (p.reorder.moved_ids?.length ?? 0) > 0 && <p>{t('sync.reorder.moves', { n: p.reorder.moves.length, ids: p.reorder.moved_ids!.join('、') })}</p>}
          {reorder && p.reorder.blocked_by.length === 0 && (p.reorder.moved_ids?.length ?? 0) === 0 && <p className="muted">{t('sync.reorder.none')}</p>}
          <p className="muted">{t('sync.reorder.note')}</p></div></section>}
        {p.reorder.guide && <div className="note" role="note">{t('sync.excel.sort')}</div>}
        {p.backup_folder && <p className="muted">{t('sync.backup', { folder: p.backup_folder })}</p>}
      </>}
    </Dialog>
  )
}
