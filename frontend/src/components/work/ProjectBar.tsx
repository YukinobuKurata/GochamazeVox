import { useMemo, useState } from 'react'
import { projectLocations, type SourceInfo } from '../../api/work'
import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { ChooseProjectDictionaries } from '../dictionary/DictionaryChoices'
import { Item, Menu, Sep } from '../ui/Menu'
import type { ProjectBackupMode } from './ProjectBackupDialogs'

export type DialogName = 'new' | 'edit' | 'import' | 'writeback' | 'paste' | 'source' | 'delete' | 'export' | 'activity' | ProjectBackupMode | null

const FolderIcon = () => <svg className="i lg" aria-hidden="true"><use href="#i-folder" /></svg>
const MoreIcon = () => <svg className="i" aria-hidden="true"><use href="#i-more" /></svg>
export const IconSprite = () => (
  <svg width="0" height="0" style={{ position: 'absolute' }} aria-hidden="true">
    <symbol id="i-folder" viewBox="0 0 24 24"><path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></symbol>
    <symbol id="i-chev" viewBox="0 0 24 24"><path d="m6 9 6 6 6-6" /></symbol>
    <symbol id="i-grip" viewBox="0 0 12 18"><circle cx="3.5" cy="3.5" r="1.6" /><circle cx="8.5" cy="3.5" r="1.6" /><circle cx="3.5" cy="9" r="1.6" /><circle cx="8.5" cy="9" r="1.6" /><circle cx="3.5" cy="14.5" r="1.6" /><circle cx="8.5" cy="14.5" r="1.6" /></symbol>
    <symbol id="i-more" viewBox="0 0 24 24"><circle cx="5" cy="12" r="1.2" /><circle cx="12" cy="12" r="1.2" /><circle cx="19" cy="12" r="1.2" /></symbol>
  </svg>
)

export function ProjectBar({ source, onOpen, onAddLine }: { source: SourceInfo | null; onOpen: (name: DialogName) => void; onAddLine: () => void }) {
  const { t } = useI18n()
  const work = useWork()
  const [query, setQuery] = useState('')
  const [dictionaryProject, setDictionaryProject] = useState<string>()
  const unsynced = useMemo(() => work.lines.filter((l) => l.unsynced.length > 0).length, [work.lines])
  const shown = work.projects.filter((p) => p.name.toLowerCase().includes(query.trim().toLowerCase()))
  const canWrite = Boolean(source?.can_write)
  const writeTitle = !source ? t('work.src.none') : source.write_blocker ? t(`work.writeblock.${source.write_blocker}` as never) : t('work.writeback.hint')
  const openSourceLocation = () => {
    if (work.projectId) void work.run(() => projectLocations.revealSource(work.projectId!))
  }
  const openProjectFolder = () => {
    if (work.projectId) void work.run(() => projectLocations.openFolder(work.projectId!))
  }
  return (
    <section className="projbar" aria-label={t('work.projectbar')}>
      <IconSprite />
      <Menu id="proj-switch-menu" triggerClassName="switcher" label={`${t('work.switch')}：${work.project?.name ?? ''}`} title={t('work.switch')}
        trigger={<><span className="sw-main"><FolderIcon /><span className="name">{work.project?.name ?? t('work.noproject')}</span></span><span className="chev" aria-hidden="true"><svg className="i"><use href="#i-chev" /></svg></span></>}>
        <input autoComplete="off" className="menusearch" type="search" value={query} placeholder={t('work.search')} aria-label={t('work.search')} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.stopPropagation()} />
        <div className="cap" aria-hidden="true">{t('work.recent')}</div>
        <div className="projlist">
          {shown.map((p) => (
            <Item key={p.id} checked={p.id === work.projectId} onClick={() => { void work.selectProject(p.id) }}>{p.name}</Item>
          ))}
          {shown.length === 0 && <div className="cap">{t('work.search.none')}</div>}
        </div>
        <div className="cap" aria-hidden="true">{t('work.total', { n: work.projects.length })}</div>
        <Sep />
        <Item onClick={() => onOpen('new')}>{t('work.newproject')}</Item>
      </Menu>
      <Menu id="proj-menu" triggerClassName="btn icon" label={t('work.ops')} title={t('work.ops')} trigger={<MoreIcon />}>
        <Item onClick={() => onOpen('new')} hint={t('work.newproject.hint')}>{t('work.newproject')}</Item>
        <Item onClick={() => onOpen('edit')} disabled={!work.project}>{t('work.rename')}</Item>
        <Item onClick={() => setDictionaryProject(work.projectId ?? undefined)} disabled={!work.project}>{t('dict.chooseCommon')}</Item>
        <Sep />
        <Item onClick={() => onOpen('source')} disabled={!work.project}>{t('work.source.connect')}</Item>
        <Item onClick={openSourceLocation} disabled={!work.project || !source}>{t('work.source.open')}</Item>
        <Item onClick={() => onOpen('activity')} disabled={!work.project}>{t('activity.open')}</Item>
        <Item onClick={openProjectFolder} disabled={!work.project}>{t('work.project.openFolder')}</Item>
        <Item onClick={() => onOpen('duplicate')} disabled={!work.project} hint={!work.project ? t('work.noproject') : undefined}>{t('backup.project.duplicate')}</Item>
        <Item onClick={() => onOpen('archive')} disabled={!work.project} hint={!work.project ? t('work.noproject') : undefined}>{t('backup.project.archive')}</Item>
        <Sep />
        <Item danger onClick={() => onOpen('delete')} disabled={!work.project}>
          <span className="item-stack">
            <span>{t('work.delete')}</span>
            <span className="item-desc">{t('work.delete.desc')}</span>
          </span>
        </Item>
      </Menu>
      {dictionaryProject && <ChooseProjectDictionaries key={dictionaryProject} projectId={dictionaryProject}
        onClose={() => setDictionaryProject(undefined)} onSaved={work.reload} />}
      <span className="src">{source ? `${t('work.src.label')}：${t(`work.kind.${source.kind}` as never)}「${source.display_name}」` : t('work.src.none')}</span>
      <div className="history-controls" role="group" aria-label={t('work.history.controls')}>
        {(['undo', 'redo'] as const).map((direction) => {
          const entry = work.historyTop[direction]
          const title = work.historyBusy ? t('work.history.busy') : entry
            ? t(`work.history.${direction}.action`, { action: t(entry.label.key, entry.label.params) })
            : t(`work.history.${direction}.empty`)
          return <button key={direction} className="btn" type="button" title={title} aria-label={t(`work.history.${direction}.shortcut`)}
            aria-keyshortcuts={direction === 'undo' ? 'Control+Z' : 'Control+Shift+Z Control+Y'}
            disabled={!entry || work.historyBusy} onClick={() => { void work.applyHistory(direction) }}>
            <span aria-hidden="true">{direction === 'undo' ? '↶' : '↷'}</span>
          </button>
        })}
      </div>
      <span className="spacer" />
      <span className="btngroup" role="group" aria-label={t('work.src.group')}>
        <button className="btn" type="button" disabled={!canWrite} title={writeTitle} onClick={() => onOpen('writeback')}>
          {t('work.writeback')}{unsynced > 0 && <span className="count">{t('work.unsynced', { n: unsynced })}</span>}
        </button>
        <button className="btn" type="button" disabled={!source} title={t('work.import.hint')} onClick={() => onOpen('import')}>{t('work.import')}</button>
      </span>
      <span className="vsep" aria-hidden="true" />
      <button className="btn" type="button" disabled={!work.project} onClick={() => onOpen('export')}>{t('work.export')}</button>
      <span className="vsep" aria-hidden="true" />
      <span className="btngroup" role="group" aria-label={t('work.addgroup')}>
        <button className="btn" type="button" disabled={!work.project} onClick={() => onOpen('paste')}>{t('work.paste')}</button>
        <button className="btn primary" type="button" disabled={!work.project} onClick={onAddLine}>{t('work.addline')}</button>
      </span>
    </section>
  )
}
