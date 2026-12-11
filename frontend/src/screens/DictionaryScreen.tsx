import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { ApiError } from '../api/client'
import { dictionaries, type Catalog, type Dictionary, type Entry, type EntryInput, type FileFormat, type Impact } from '../api/dictionaries'
import { useI18n, type MessageKey } from '../i18n'
import { ChooseDictionaryProjects } from '../components/dictionary/DictionaryChoices'
import { DictionaryImport, downloadDictionary } from '../components/dictionary/DictionaryImport'
import { BLANK_ENTRY, EntryEditor, ImpactPanel } from '../components/dictionary/EntryEditor'
import { TRY_READ_LIMIT, TryReadPanel } from '../components/dictionary/TryReadPanel'
import { TransferEntryDialog } from '../components/dictionary/TransferEntryDialog'
import { Dialog } from '../components/ui/Dialog'
import { Item, Menu, Sep } from '../components/ui/Menu'
import { dropSide } from '../components/speakers/SpeakerControls'
import { SideSearch, SideSection, matchesQuery, normalizeQuery, useSections } from '../components/ui/SideSections'

const KINDS = ['common', 'character', 'project'] as const
const EMPTY_CATALOG: Catalog = { dictionaries: [], projects: [], speaker_groups: [] }
// The dictionary last looked at, kept in this browser so it opens again after the app restarts (Q-11b).
const LAST_DICTIONARY_KEY = 'dict.last'
function readLastDictionary(): string {
  try { return localStorage.getItem(LAST_DICTIONARY_KEY) ?? '' } catch { return '' }
}
function rememberDictionary(id: string) {
  try { localStorage.setItem(LAST_DICTIONARY_KEY, id) } catch { /* storage may be blocked */ }
}
/**
 * Speakers' dictionaries under their speaker group's sub-heading (S-2d): groups in their order, then 「話者グループなし」.
 * With no speaker groups at all, one list without a sub-heading.
 */
function speakerGroupsOf(items: Dictionary[], groups: { id: string; name: string }[]) {
  if (!groups.length) return [{ id: '', name: undefined as string | undefined, items }].filter((group) => group.items.length)
  const known = new Set(groups.map((group) => group.id))
  return [
    ...groups.map((group) => ({ id: group.id, name: group.name as string | undefined, items: items.filter((item) => item.speaker_group_id === group.id) })),
    { id: '', name: undefined, items: items.filter((item) => !item.speaker_group_id || !known.has(item.speaker_group_id)) },
  ].filter((group) => group.items.length)
}
/** Without a remembered one: the first common dictionary, then the first of any kind. */
const firstDictionary = (list: Dictionary[]) => list.find((dictionary) => dictionary.kind === 'common') ?? list[0]

function inputValues({ surface, reading, match_mode, enabled, memo }: EntryInput): EntryInput {
  return { surface, reading, match_mode, enabled, memo }
}

function move<T extends { id: string }>(values: T[], id: string, target: string): T[] {
  const from = values.findIndex((item) => item.id === id)
  const to = values.findIndex((item) => item.id === target)
  if (from < 0 || to < 0 || from === to) return values
  const ordered = [...values]
  const [value] = ordered.splice(from, 1)
  ordered.splice(to, 0, value)
  return ordered
}

function Grip({ name, start, end, step }: { name: string; start: () => void; end: () => void; step: (offset: number) => void }) {
  const { t } = useI18n()
  return <button type="button" className="dict-grip" aria-label={t('dict.handle', { name })} title={t('dict.handle', { name })}
    draggable onDragStart={(e) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', name); start() }}
    onDragEnd={end} onKeyDown={(e) => {
      if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { e.preventDefault(); step(e.key === 'ArrowUp' ? -1 : 1) }
    }}>⠿</button>
}

function ColumnDivider({ side, width, setWidth }: { side: 'left' | 'right'; width: number; setWidth: (value: number) => void }) {
  const { t } = useI18n()
  const drag = useRef<{ x: number; width: number } | undefined>(undefined)
  const sign = side === 'left' ? 1 : -1
  const set = (value: number) => setWidth(Math.min(360, Math.max(160, value)))
  return <div className="dict-divider" role="separator" tabIndex={0} aria-orientation="vertical" aria-label={t(`dict.resize.${side}`)}
    aria-valuemin={160} aria-valuemax={360} aria-valuenow={width}
    onPointerDown={(e) => {
      if (e.button !== 0) return
      drag.current = { x: e.clientX, width }
      e.currentTarget.setPointerCapture(e.pointerId)
    }}
    onPointerMove={(e) => { if (drag.current) set(drag.current.width + sign * (e.clientX - drag.current.x)) }}
    onLostPointerCapture={() => { drag.current = undefined }}
    onKeyDown={(e) => {
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault()
        set(width + sign * (e.key === 'ArrowLeft' ? -16 : 16))
      }
    }} />
}

function NameDialog({ initial, title, onClose, onSave }: {
  initial: string; title: string; onClose: () => void; onSave: (name: string) => Promise<void>
}) {
  const { t } = useI18n()
  const [name, setName] = useState(initial)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageKey>()
  return <Dialog open title={title} onClose={onClose} footer={<>
    <button type="button" className="btn" onClick={onClose}>{t('dict.cancel')}</button>
    <button className="btn primary" form="dict-name-form" type="submit" disabled={busy || !name.trim()}>{t('dict.save')}</button>
  </>}>
    <form id="dict-name-form" onSubmit={(e) => {
      e.preventDefault()
      if (busy || !name.trim()) return
      setBusy(true)
      void onSave(name.trim()).then(onClose).catch((err: unknown) => {
        setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
      }).finally(() => setBusy(false))
    }}>
      <label className="dict-field">{t('dict.name')}
        <input autoFocus autoComplete="off" required value={name} maxLength={200} onChange={(e) => setName(e.target.value)} />
      </label>
      {error && <p role="alert" className="error">{t(error)}</p>}
    </form>
  </Dialog>
}

function ConfirmDelete({ title, children, onClose, onDelete }: {
  title: string; children: ReactNode; onClose: () => void; onDelete: () => Promise<void>
}) {
  const { t } = useI18n()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<MessageKey>()
  return <Dialog open title={title} onClose={onClose} footer={<>
    <button autoFocus type="button" className="btn" onClick={onClose}>{t('dict.cancel')}</button>
    <button type="button" className="btn danger" disabled={busy} onClick={() => {
      setBusy(true)
      void onDelete().then(onClose).catch((err: unknown) => {
        setError(err instanceof ApiError ? err.messageKey : 'error.internal_error')
      }).finally(() => setBusy(false))
    }}>{t('dict.delete')}</button>
  </>}>
    {children}
    {error && <p role="alert" className="error">{t(error)}</p>}
  </Dialog>
}

export function DictionaryScreen() {
  const { t } = useI18n()
  const [catalog, setCatalog] = useState<Catalog>(EMPTY_CATALOG)
  const [selected, setSelected] = useState(readLastDictionary)
  const [trialText, setTrialText] = useState('')
  const trialTextEdited = useRef(false)
  const [dragged, setDragged] = useState('')
  const [over, setOver] = useState('')
  const [adding, setAdding] = useState(false)
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState<MessageKey>()
  const busy = useRef(false)
  const [leftWidth, setLeftWidth] = useState(208)
  const [rightWidth, setRightWidth] = useState(272)
  const item = catalog.dictionaries.find((dictionary) => dictionary.id === selected) ?? firstDictionary(catalog.dictionaries)
  const common = catalog.dictionaries.filter((dictionary) => dictionary.kind === 'common')
  const [search, setSearch] = useState('')
  const query = normalizeQuery(search)
  // S-8: an entry being dragged from the table, a dictionary it is over, and the move/copy dialog.
  const [entryDrag, setEntryDrag] = useState<Entry | null>(null)
  const [dropTarget, setDropTarget] = useState('')
  const [transfer, setTransfer] = useState<{ entry: Entry; from: Dictionary; to?: Dictionary } | null>(null)
  const [revision, setRevision] = useState(0)
  const sections = useSections('dict.sections', query)
  // The section holding the chosen dictionary opens, so the choice is always in view (S-2a).
  const itemKind = item?.kind
  useEffect(() => { if (itemKind) sections.setOpen(itemKind, true) }, [item?.id]) // eslint-disable-line react-hooks/exhaustive-deps
  const setCount = (id: string, n: number) => setCatalog((value) => ({
    ...value, dictionaries: value.dictionaries.map((entry) => entry.id === id && entry.entry_count !== n ? { ...entry, entry_count: n } : entry),
  }))

  useEffect(() => {
    if (item) rememberDictionary(item.id)
  }, [item])

  async function refresh() {
    setCatalog(await dictionaries.catalog())
  }

  async function deleteDictionary(dictionary: Dictionary) {
    const group = catalog.dictionaries.filter((entry) => entry.kind === dictionary.kind)
    const index = group.indexOf(dictionary)
    const next = group[index + 1] ?? group[index - 1]
    await dictionaries.delete(dictionary.id)
    const data = await dictionaries.catalog()
    setSelected(next && data.dictionaries.some((entry) => entry.id === next.id) ? next.id : firstDictionary(data.dictionaries)?.id ?? '')
    setCatalog(data)
  }

  function fillTrialText(example: string) {
    if (!trialTextEdited.current) setTrialText((previous) => previous || Array.from(example).slice(0, TRY_READ_LIMIT).join(''))
  }

  useEffect(() => {
    let active = true
    dictionaries.catalog().then((data) => {
      if (active) setCatalog(data)
    }).catch((err: ApiError) => {
      if (active) setError(err.messageKey)
    }).finally(() => { if (active) setLoaded(true) })
    return () => { active = false }
  }, [])

  function reorder(id: string, target: string) {
    const ordered = move(common, id, target)
    if (ordered === common || busy.current) return
    busy.current = true
    setError(undefined)
    void dictionaries.order(ordered.map((dictionary) => dictionary.id)).then(refresh).catch((err: ApiError) => {
      setError(err.messageKey)
    }).finally(() => { busy.current = false })
  }

  return <div className="dict-screen" style={{ '--dict-left': `${leftWidth}px`, '--dict-right': `${rightWidth}px` } as CSSProperties}>
    <aside className="dict-column" aria-label={t('dict.title')}>
      <h2>{t('dict.title')}</h2>
      <SideSearch label={t('dict.find')} value={search} onChange={setSearch} />
      {KINDS.map((kind) => {
        const all = catalog.dictionaries.filter((entry) => entry.kind === kind)
        const shown = all.filter((entry) => matchesQuery(entry.name, query))
        if (query && !shown.length) return null
        const takesEntry = (entry: Dictionary) => Boolean(entryDrag && item && entry.id !== item.id)
        const row = (entry: Dictionary) => <li key={entry.id}
          data-drop={kind === 'common' && dragged && over === entry.id ? dropSide(common, dragged, common.indexOf(entry)) : undefined}
          data-entry-target={takesEntry(entry) && dropTarget === entry.id ? '' : undefined}
          onDragOver={(e) => {
            if (kind === 'common' && dragged) { e.preventDefault(); setOver(entry.id) }
            else if (takesEntry(entry)) { e.preventDefault(); e.dataTransfer.dropEffect = 'move'; setDropTarget(entry.id) }
          }}
          onDragLeave={() => { if (dropTarget === entry.id) setDropTarget('') }}
          onDrop={(e) => {
            if (kind === 'common' && dragged) { e.preventDefault(); reorder(dragged, entry.id); setDragged(''); setOver('') }
            else if (takesEntry(entry) && entryDrag && item) {
              e.preventDefault()
              setTransfer({ entry: entryDrag, from: item, to: entry })
              setEntryDrag(null)
              setDropTarget('')
            }
          }}>
          {kind === 'common' && !query && <Grip name={entry.name} start={() => setDragged(entry.id)} end={() => { setDragged(''); setOver('') }}
            step={(offset) => { const target = common[common.indexOf(entry) + offset]; if (target) reorder(entry.id, target.id) }} />}
          <button type="button" className={`btn dict-select${entry.entry_count ? '' : ' no-words'}`} aria-pressed={item?.id === entry.id}
            {...({ 'aria-description': t('dict.entryCountLabel', { n: entry.entry_count }) } as object)}
            onClick={() => setSelected(entry.id)}>
            <span className="dict-select-name">{entry.name}</span>
            <span className="dict-entry-count" aria-hidden="true">{entry.entry_count}</span>
          </button>
        </li>
        const open = sections.isOpen(kind)
        return <SideSection key={kind} title={t(`dict.kind.${kind}`)} count={shown.length}
          open={open} onToggle={(value) => sections.setOpen(kind, value)}
          // Holding a dragged entry over a closed list opens it, so its dictionaries can take the entry.
          onDragHold={entryDrag && !open ? () => sections.setOpen(kind, true) : undefined}>
          {kind === 'common' && !query && <button type="button" className="btn" onClick={() => setAdding(true)}>{t('dict.addCommon')}</button>}
          {kind === 'character'
            ? speakerGroupsOf(shown, catalog.speaker_groups ?? []).map(({ id, name, items }) => <div key={id} className="dict-subgroup">
              {(catalog.speaker_groups?.length ?? 0) > 0 && <h4>{name ?? t('speakerGroup.none')}</h4>}
              <ul className="dict-index">{items.map(row)}</ul>
            </div>)
            : <ul className="dict-index">{shown.map(row)}</ul>}
        </SideSection>
      })}
      {query && !catalog.dictionaries.some((entry) => matchesQuery(entry.name, query)) && <p className="speaker-muted">{t('dict.searchNone')}</p>}
      <p>{t('dict.priority')}</p>
      {!loaded && <p role="status">{t('dict.loading')}</p>}
      {error && <p role="alert" className="error">{t(error)}</p>}
    </aside>
    {item && <>
      <ColumnDivider side="left" width={leftWidth} setWidth={setLeftWidth} />
      <DictionaryWorkspace key={`${item.id}-${revision}`} item={item} projects={catalog.projects} refresh={refresh} deleteDictionary={deleteDictionary}
        trialText={trialText} fillTrialText={fillTrialText} onCount={(n) => setCount(item.id, n)}
        onEntryDrag={(entry) => { setEntryDrag(entry); if (!entry) setDropTarget('') }}
        onTransfer={(entry) => setTransfer({ entry, from: item })}
        onTrialTextChange={(text) => { trialTextEdited.current = true; setTrialText(text) }}
        divider={<ColumnDivider side="right" width={rightWidth} setWidth={setRightWidth} />} />
    </>}
    {transfer && <TransferEntryDialog entry={transfer.entry} from={transfer.from} to={transfer.to} all={catalog.dictionaries}
      onClose={() => setTransfer(null)} onDone={() => {
        setTransfer(null)
        setRevision((value) => value + 1)
        void refresh()
      }} />}
    {adding && <NameDialog initial="" title={t('dict.addCommon')} onClose={() => setAdding(false)} onSave={async (name) => {
      const result = await dictionaries.create(name)
      await refresh()
      setSelected(result.id)
    }} />}
  </div>
}

type Selection = { key: number; id?: string; initial: EntryInput }
type Overlay = 'projects' | 'rename' | 'delete' | 'deleteEntry' | FileFormat | 'google'

function DictionaryWorkspace({ item, projects, refresh, deleteDictionary, divider, trialText, fillTrialText, onTrialTextChange, onCount, onEntryDrag, onTransfer }: {
  /** S-8: an entry's drag starts (the entry) or ends (null), so the left column can take it. */
  onEntryDrag?: (entry: Entry | null) => void
  onTransfer?: (entry: Entry) => void
  item: Dictionary; projects: Catalog['projects']; refresh: () => Promise<void>; divider: ReactNode
  /** Keeps the word count in the left column up to date (S-2c). */
  onCount?: (n: number) => void
  deleteDictionary: (item: Dictionary) => Promise<void>
  trialText: string; fillTrialText: (text: string) => void; onTrialTextChange: (text: string) => void
}) {
  const { t } = useI18n()
  const [entries, setEntries] = useState<Entry[]>([])
  const [filter, setFilter] = useState('')
  const [dragged, setDragged] = useState('')
  const [over, setOver] = useState('')
  const [selection, setSelection] = useState<Selection>()
  const [impact, setImpact] = useState<Impact>()
  const [overlay, setOverlay] = useState<Overlay>()
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<MessageKey>()
  const selectedKey = useRef(0)
  const activeOperation = useRef(0)
  const membership = projects.filter((project) => item.project_ids.includes(project.id))
  const noProjects = item.kind === 'common' && membership.length === 0
  useEffect(() => { if (!loading) onCount?.(entries.length) }, [loading, entries.length]) // eslint-disable-line react-hooks/exhaustive-deps
  const shown = entries.filter((entry) => [entry.surface, entry.reading, entry.memo].some((value) => value.toLowerCase().includes(filter.trim().toLowerCase())))

  useEffect(() => {
    let active = true
    dictionaries.entries(item.id).then((data) => { if (active) setEntries(data) })
      .catch((err: ApiError) => { if (active) setError(err.messageKey) })
      .finally(() => { if (active) setLoading(false) })
    return () => { active = false; activeOperation.current += 1 }
  }, [item.id])

  function close() { setOverlay(undefined) }
  function fail(err: unknown) { setError(err instanceof ApiError ? err.messageKey : 'error.internal_error') }

  function select(value: EntryInput, id?: string) {
    if (id && id === selection?.id) return
    const key = ++selectedKey.current
    setSelection({ key, id, initial: inputValues(value) })
    setImpact(undefined)
    setError(undefined)
    void loadImpact(id, value.surface)
  }

  async function loadImpact(id?: string, surface?: string) {
    const sequence = ++activeOperation.current
    if (!id) return
    try {
      const data = await dictionaries.impact(item.id, id)
      if (activeOperation.current !== sequence) return
      setImpact(data)
      if (surface) fillTrialText(data.projects[0]?.lines[0]?.text || surface)
    } catch (err) {
      if (activeOperation.current !== sequence) return
      fail(err)
      if (surface) fillTrialText(surface)
    }
  }

  async function save(current: Selection, value: EntryInput) {
    if (selectedKey.current === current.key) activeOperation.current += 1
    const result = await (current.id ? dictionaries.editEntry(item.id, current.id, value) : dictionaries.addEntry(item.id, value))
    const next = { ...value, id: result.id, usage: result.usage[result.id] ?? 0 }
    setEntries((previous) => {
      const rows = previous.map((entry) => entry.id === result.id ? next : { ...entry, usage: result.usage[entry.id] ?? 0 })
      return current.id ? rows : [...rows, next]
    })
    if (selectedKey.current === current.key) {
      if (!current.id) setSelection({ id: result.id, initial: value, key: ++selectedKey.current })
      setImpact(result.impact)
    }
  }

  async function removeEntry() {
    if (!selection?.id) return
    const result = await dictionaries.deleteEntry(item.id, selection.id)
    setEntries((previous) => previous.filter((entry) => entry.id !== result.id).map((entry) => ({ ...entry, usage: result.usage[entry.id] ?? 0 })))
    selectedKey.current += 1
    activeOperation.current += 1
    setSelection(undefined)
    setImpact(result.impact)
  }

  function reorder(id: string, target: string) {
    const ordered = move(entries, id, target)
    if (ordered === entries) return
    void dictionaries.entryOrder(item.id, ordered.map((entry) => entry.id))
      .then(() => setEntries((previous) => move(previous, id, target))).catch(fail)
  }

  async function reloadEntries() {
    setEntries(await dictionaries.entries(item.id))
    selectedKey.current += 1
    activeOperation.current += 1
    setSelection(undefined)
    setImpact(undefined)
  }

  return <>
    <section className="dict-column" aria-label={item.name}>
      <div className="dict-title">
        <h2>{item.name}</h2><span>{t('dict.entryCount', { n: entries.length })}</span>
        <Menu id="dictionary-menu" triggerClassName="btn" label={t('dict.actions')} trigger="…">
          <Item onClick={() => setOverlay('csv')}>{t('dict.import.csv')}</Item>
          <Item onClick={() => setOverlay('json')}>{t('dict.import.json')}</Item>
          <Item onClick={() => setOverlay('google')}>{t('dict.import.google')}</Item>
          <Sep />
          <Item onClick={() => { void downloadDictionary(item.id, item.name, 'csv').catch(fail) }}>{t('dict.export.csv')}</Item>
          <Item onClick={() => { void downloadDictionary(item.id, item.name, 'json').catch(fail) }}>{t('dict.export.json')}</Item>
          <Sep />
          {item.kind === 'common' && <Item onClick={() => setOverlay('rename')}>{t('dict.rename')}</Item>}
          <Item danger onClick={() => setOverlay('delete')}>{t(item.kind === 'common' ? 'dict.delete' : 'dict.clearEntries')}</Item>
        </Menu>
      </div>
      {item.kind === 'common' && <div className="dict-projects">
        <span>{t('dict.usedBy')} {membership.slice(0, 3).map((project) => project.name).join('、')}
          {' '}{membership.length > 3 ? t('dict.otherProjects', { other: membership.length - 3, total: membership.length }) : t('dict.totalProjects', { total: membership.length })}</span>
        <button className="btn" type="button" onClick={() => setOverlay('projects')}>{t('dict.chooseProjects')}</button>
      </div>}
      <div className="dict-actions">
        <input autoComplete="off" type="search" aria-label={t('dict.search')} placeholder={t('dict.search')} value={filter}
          onChange={(e) => setFilter(e.target.value)} />
        <button className="btn primary" type="button" disabled={loading} onClick={() => select(BLANK_ENTRY)}>{t('dict.addEntry')}</button>
      </div>
      <div className="dict-table-wrap" tabIndex={0} role="region" aria-label={t('dict.entries')}>
        <table className="dict-table">
          <thead><tr><th scope="col" aria-label={t('dict.order')} /><th scope="col">{t('dict.surface')}</th>
            <th scope="col">{t('dict.reading')}</th><th scope="col">{t('dict.mode')}</th>
            <th scope="col">{t('dict.usage')}</th><th scope="col">{t('dict.enabled')}</th></tr></thead>
          <tbody>{shown.map((entry) => <tr key={entry.id} className={entry.enabled ? '' : 'dict-disabled'}
            data-selected={selection?.id === entry.id}
            onClick={(e) => {
              if (e.target instanceof Element && !e.target.closest('button, input, label, select, textarea, a')) select(entry, entry.id)
            }}
            data-drop={dragged && over === entry.id ? dropSide(entries, dragged, entries.indexOf(entry)) : undefined}
            onDragOver={(e) => { if (dragged) { e.preventDefault(); setOver(entry.id) } }}
            onDrop={(e) => { if (dragged) { e.preventDefault(); reorder(dragged, entry.id); setDragged(''); setOver('') } }}>
            <td><Grip name={entry.surface} start={() => { setDragged(entry.id); onEntryDrag?.(entry) }}
              end={() => { setDragged(''); setOver(''); onEntryDrag?.(null) }}
              step={(offset) => { const target = entries[entries.indexOf(entry) + offset]; if (target) reorder(entry.id, target.id) }} /></td>
            <th scope="row"><button className="btn dict-select" aria-pressed={selection?.id === entry.id} type="button"
              onClick={() => select(entry, entry.id)}>{entry.surface}</button></th>
            <td>{entry.reading}</td><td>{t(`dict.mode.${entry.match_mode}`)}</td>
            <td>{entry.usage}</td><td><span className="dict-status">{t(entry.enabled ? 'dict.enabled' : 'dict.disabled')}</span></td>
          </tr>)}</tbody>
        </table>
      </div>
      {!loading && !shown.length && <p>{t(filter ? 'dict.noResults' : 'dict.noEntries')}</p>}
      {loading && <p role="status">{t('dict.loading')}</p>}
      <p>{t('dict.tagsRuby')}</p>
      {error && <p role="alert" className="error">{t(error)}</p>}
    </section>
    {divider}
    <section className="dict-column dict-inspector" aria-label={t('dict.edit')}>
      <div>
        <h2>{t('dict.edit')}</h2>
        {selection ? <EntryEditor key={selection.key} initial={selection.initial} draft={!selection.id} onSave={(value) => save(selection, value)}
          onDuplicate={(value) => select({ ...value, surface: t('dict.copyOf', { name: value.surface }).slice(0, 1000) })}
          onDelete={() => setOverlay('deleteEntry')}
          onTransfer={selection.id ? () => { const found = entries.find((entry) => entry.id === selection.id); if (found) onTransfer?.(found) } : undefined} />
          : <p>{t('dict.selectEntry')}</p>}
      </div>
      {noProjects ? <section className="dict-impact">
        <h3>{t('dict.impact')}</h3><p>{t('dict.impactNoProjects')}</p>
      </section> : impact && <ImpactPanel impact={impact} />}
      <TryReadPanel item={item} text={trialText} onTextChange={onTrialTextChange} entries={entries} />
    </section>
    {overlay === 'projects' && <ChooseDictionaryProjects item={item} projects={projects} onClose={close} onSaved={async () => {
      await refresh()
      setImpact(undefined)
      void loadImpact(selection?.id, selection?.initial.surface)
    }} />}
    {overlay === 'rename' && <NameDialog initial={item.name} title={t('dict.rename')} onClose={close} onSave={async (name) => {
      await dictionaries.rename(item.id, name)
      await refresh()
    }} />}
    {overlay === 'delete' && <ConfirmDelete title={t(item.kind === 'common' ? 'dict.delete' : 'dict.clearEntries')}
      onClose={close} onDelete={async () => {
        if (item.kind === 'common') await deleteDictionary(item)
        else { await dictionaries.delete(item.id); await reloadEntries() }
      }}>
      <p>{t(item.kind === 'common' ? 'dict.confirmDictionary' : 'dict.confirmClear', { name: item.name })}</p>
    </ConfirmDelete>}
    {overlay === 'deleteEntry' && <ConfirmDelete title={t('dict.deleteEntry')} onClose={close} onDelete={removeEntry}>
      <p>{t('dict.confirmEntry', { name: selection?.initial.surface ?? '' })}</p>
    </ConfirmDelete>}
    {(overlay === 'csv' || overlay === 'json' || overlay === 'google') &&
      <DictionaryImport id={item.id} format={overlay} onClose={close} onSaved={reloadEntries} />}
  </>
}
