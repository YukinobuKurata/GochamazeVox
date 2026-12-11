import { useEffect, useEffectEvent, useId, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type RefObject } from 'react'
import { ApiError } from '../../api/client'
import { getSettings, patchSettings } from '../../api/settings'
import { colab, duplicateLine, duplicateLines, generation, takes as takesApi, type ColabStatus, type Line } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { passthroughColumns, speakersOf, type SortKey, type StatusFilter } from '../../state/filters'
import { useWork } from '../../state/WorkProvider'
import { ComboBox } from '../ui/ComboBox'
import { Dialog } from '../ui/Dialog'
import { Item, Menu, Sep } from '../ui/Menu'
import { showAnchoredPopover } from '../ui/popover'
import { avatarClass, initial, seconds, stars, takeLabel } from './format'
import { SpeakerAvatar } from '../speakers/SpeakerAvatar'
import { usePlayer } from './player'

const ROW = 58 // px, matches .lrow block-size (3.6rem at 16px) plus the border
const STATUSES: StatusFilter[] = ['all', 'stale', 'no_good', 'not_adopted', 'unsynced', 'hide_skip']
const SORTS: SortKey[] = ['script', 'id', 'speaker', 'status', 'duration']
const STATE_WIDTH_KEY = 'work.state-width'
const NO_LORA_KEY = 'work.no-lora'
const LIST_SCROLL_KEY = 'work.list-scroll'
const MIN_STATE_WIDTH = 96
const MAX_STATE_WIDTH = 400
const clampStateWidth = (value: number) => Math.min(MAX_STATE_WIDTH, Math.max(MIN_STATE_WIDTH, Math.round(value)))

function readScrollMap(): Record<string, number> {
  try {
    const raw = sessionStorage.getItem(LIST_SCROLL_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw) as unknown
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? (parsed as Record<string, number>) : {}
  } catch {
    return {}
  }
}

function readProjectScroll(projectId: string): number {
  const top = readScrollMap()[projectId]
  return typeof top === 'number' && Number.isFinite(top) && top >= 0 ? top : 0
}

function writeProjectScroll(projectId: string, top: number) {
  try {
    const map = readScrollMap()
    map[projectId] = Math.max(0, Math.round(top))
    sessionStorage.setItem(LIST_SCROLL_KEY, JSON.stringify(map))
  } catch { /* storage may be blocked */ }
}
type GenerationRequest = Parameters<typeof generation.create>[0]
type Location = 'local' | 'colab'
const COUNT_OPTIONS = ['1', '5', '10', '20'].map((value) => ({ value }))

export function LineList({ onBulkEdit, saveDetail }: {
  onBulkEdit: () => void; saveDetail: RefObject<(() => Promise<boolean>) | null>
}) {
  const { t } = useI18n()
  const work = useWork()
  const player = usePlayer()
  const box = useRef<HTMLDivElement>(null)
  const header = useRef<HTMLDivElement>(null)
  const keyboardTarget = useRef<string | null>(null)
  const resize = useRef<{ x: number; width: number } | null>(null)
  const [stateWidth, setStateWidth] = useState(() => {
    try { return clampStateWidth(Number(localStorage.getItem(STATE_WIDTH_KEY)) || 160) } catch { return 160 }
  })
  const [scroll, setScroll] = useState({ top: 0, height: 600 })
  const projectIdRef = useRef<string | null>(work.projectId)
  projectIdRef.current = work.projectId
  const prevProjectIdRef = useRef<string | null>(null)
  const restoredProjectRef = useRef<string | null>(null)
  const pendingRestoreRef = useRef<{ projectId: string; sinceVersion: number } | null>(null)
  if (work.projectId !== prevProjectIdRef.current) {
    if (work.projectId) {
      const sinceVersion = prevProjectIdRef.current === null && work.loaded && work.takesVersion > 0 ? -1 : work.takesVersion
      pendingRestoreRef.current = { projectId: work.projectId, sinceVersion }
    } else {
      pendingRestoreRef.current = null
      restoredProjectRef.current = null
    }
    prevProjectIdRef.current = work.projectId
  }
  const [drag, setDrag] = useState<{ id: string; over: string | null } | null>(null)
  const dragRef = useRef<typeof drag>(null)
  dragRef.current = drag
  const columns = useMemo(() => passthroughColumns(work.lines), [work.lines])
  const speakers = useMemo(() => speakersOf(work.lines), [work.lines])
  const canReorder = work.filters.sort === 'script'
  const { visible, selected } = work
  const focused = visible.find((line) => line.id === work.focusId)
  const chosen = work.lines.filter((line) => selected.has(line.id))
  const generationIds = chosen.length ? chosen.map((line) => line.id) : focused ? [focused.id] : []
  const [invalidCount, setInvalidCount] = useState<string | null>(null)
  const [location, setLocation] = useState<Location>('local')
  // Q-10b: "without LoRA" is a toggle that stays on until turned off; the button shows it.
  const [noLora, setNoLoraState] = useState<boolean>(() => { try { return localStorage.getItem(NO_LORA_KEY) === '1' } catch { return false } })
  const setNoLora = (value: boolean) => {
    setNoLoraState(value)
    try { localStorage.setItem(NO_LORA_KEY, value ? '1' : '0') } catch { /* storage may be blocked */ }
  }
  const generationTarget = chosen.length ? t('work.gen.target.n', { n: chosen.length })
    : focused ? t('work.gen.target.id', { id: focused.source_id }) : ''
  const generationExtras = [generationTarget, noLora ? t('work.gen.tag.nolora') : ''].filter(Boolean).join(t('work.gen.sep'))
  const generationVerb = location === 'colab' ? t('work.gen.verb.colab') : t('work.gen')
  const generationLabel = generationExtras ? t('work.gen.label', { verb: generationVerb, extras: generationExtras }) : generationVerb
  const rangeAnchor = useRef<string | null>(null)
  const shiftClick = useRef(false)
  const contextMenu = useRef<HTMLDivElement>(null)
  const [contextLineId, setContextLineId] = useState<string | null>(null)
  const [switchingLocation, setSwitchingLocation] = useState(false)
  const [duplicating, setDuplicating] = useState(false)
  const listId = useId()
  useEffect(() => {
    let active = true
    void getSettings().then((settings) => { if (active) setLocation(settings.generation_location ?? 'local') }).catch(() => undefined)
    return () => { active = false }
  }, [])
  useEffect(() => setInvalidCount(null), [work.takeCount])
  const changeCount = (value: string) => {
    const count = Number(value)
    if (!/^\d+$/.test(value) || count < 1 || count > 200) setInvalidCount(value)
    else { setInvalidCount(null); work.setTakeCount(count) }
  }
  const stepCount = (delta: number) => {
    const count = invalidCount && /^\d+$/.test(invalidCount) ? Number(invalidCount) : work.takeCount
    changeCount(String(Math.min(200, Math.max(1, count + delta))))
  }

  useEffect(() => {
    try { localStorage.setItem(STATE_WIDTH_KEY, String(stateWidth)) } catch { /* storage may be blocked */ }
  }, [stateWidth])

  useEffect(() => {
    const element = box.current
    if (!element) return
    const onResize = () => setScroll({ top: element.scrollTop, height: element.clientHeight })
    const onScroll = () => {
      setScroll({ top: element.scrollTop, height: element.clientHeight })
      const pid = projectIdRef.current
      if (pid && restoredProjectRef.current === pid && !pendingRestoreRef.current) {
        writeProjectScroll(pid, element.scrollTop)
      }
    }
    onResize()
    element.addEventListener('scroll', onScroll, { passive: true })
    const observer = new ResizeObserver(onResize)
    observer.observe(element)
    return () => { element.removeEventListener('scroll', onScroll); observer.disconnect() }
  }, [])

  // Q-5: restore the vertical scroll position for the active project once its lines finish loading.
  useLayoutEffect(() => {
    const element = box.current
    const pending = pendingRestoreRef.current
    if (!element || !pending || pending.projectId !== work.projectId) return
    if (!work.loaded || work.takesVersion <= pending.sinceVersion) return
    const savedTop = readProjectScroll(pending.projectId)
    const maxTop = Math.max(0, visible.length * ROW - Math.max(ROW, element.clientHeight))
    const clampedTop = Math.min(savedTop, maxTop)
    element.scrollTop = clampedTop
    setScroll({ top: element.scrollTop, height: element.clientHeight })
    restoredProjectRef.current = pending.projectId
    pendingRestoreRef.current = null
  }, [work.projectId, work.loaded, work.takesVersion, visible.length])

  // Only the rows in view are drawn (docs/ARCHITECTURE.md chapter 7).
  const first = Math.max(0, Math.floor(scroll.top / ROW) - 4)
  const last = Math.min(visible.length, Math.ceil((scroll.top + scroll.height) / ROW) + 4)
  const slice = visible.slice(first, last)
  useLayoutEffect(() => {
    if (keyboardTarget.current !== work.focusId || keyboardTarget.current === null) return
    const row = Array.from(box.current?.querySelectorAll<HTMLElement>('[data-line-id]') ?? [])
      .find((element) => element.dataset.lineId === keyboardTarget.current)
    if (row) { row.focus({ preventScroll: true }); keyboardTarget.current = null }
  }, [first, last, work.focusId])

  const toggle = (id: string, range = false) => {
    const next = new Set(selected)
    const checking = !next.has(id)
    const order = visible.map((line) => line.id)
    const from = range && rangeAnchor.current ? order.indexOf(rangeAnchor.current) : -1
    const to = order.indexOf(id)
    // Q-10b: Shift + click sets every line between the last clicked one and this one (shift-click range selection).
    const ids = from >= 0 && to >= 0 ? order.slice(Math.min(from, to), Math.max(from, to) + 1) : [id]
    for (const lineId of ids) { if (checking) next.add(lineId); else next.delete(lineId) }
    rangeAnchor.current = id
    work.setSelected(next)
  }
  const allSelected = visible.length > 0 && visible.every((l) => selected.has(l.id))
  // Q-13 (like Gmail): some chosen shows a dash, and a click on it or on the full tick clears the choice; none chosen selects all shown.
  const someSelected = selected.size > 0 && !allSelected
  const [colabAsk, setColabAsk] = useState<GenerationRequest | null>(null)
  // The consent dialog also shows the CLI's state and the balance (G-3). Asking the CLI takes a few seconds.
  const [colabCheck, setColabCheck] = useState<ColabStatus | 'checking' | null>(null)
  useEffect(() => {
    if (colabAsk === null) { setColabCheck(null); return }
    let alive = true
    setColabCheck('checking')
    colab.status(true).then((s) => { if (alive) setColabCheck(s) }).catch(() => { if (alive) setColabCheck(null) })
    return () => { alive = false }
  }, [colabAsk])
  const [countAsk, setCountAsk] = useState<GenerationRequest | null>(null)
  const submitGeneration = (request: GenerationRequest) => {
    void (async () => {
      try {
        const result = await generation.create(request)
        if (result.skipped_line_ids.length) work.showToast({ key: 'work.skipped', params: { n: result.skipped_line_ids.length }, tone: 'ok' })
        await work.reload()
      } catch (error) {
        // Colab sends the text and the reference audio to Google: ask once (D-46).
        if (error instanceof ApiError && error.code === 'colab_consent_required') setColabAsk({ ...request, location: 'colab' })
        else if (error instanceof ApiError) work.showToast({ key: error.messageKey, params: error.params as Record<string, string | number>, tone: 'error' })
        else throw error
      }
    })()
  }
  const generate = (ids: string[]) => {
    if (!work.projectId || ids.length === 0 || invalidCount !== null) return
    const request = { project_id: work.projectId, line_ids: ids, count: work.takeCount, no_lora: noLora }
    if (request.count > 50) setCountAsk(request)
    else submitGeneration(request)
  }
  // Q-10b: choosing a place only switches the mode; the blue button starts generation.
  const chooseLocation = async (next: Location) => {
    if (switchingLocation || next === location) return
    setSwitchingLocation(true)
    try {
      if (!await work.run(() => patchSettings({ generation_location: next }))) return
      setLocation(next)
    } finally {
      setSwitchingLocation(false)
    }
  }
  const agreeColab = () => {
    const request = colabAsk
    setColabAsk(null)
    if (request) void work.run(async () => { await patchSettings({ colab_consented: true }); submitGeneration(request) })
  }
  const bulk = (action: 'generate_on' | 'generate_off' | 'ack_stale') =>
    work.run(() => work.bulkLines([...selected], action))

  const duplicate = async (ids: string[], batch = false) => {
    const projectId = work.projectId
    if (!projectId || duplicating || ids.length === 0) return
    setDuplicating(true)
    try {
      await work.run(async () => {
        if (work.focusId && ids.includes(work.focusId) && await saveDetail.current?.() === false) {
          work.showToast({ key: 'work.save.error', tone: 'error' })
          return
        }
        if (batch) await duplicateLines(projectId, ids)
        else await duplicateLine(ids[0])
        await work.reload()
      })
    } finally {
      setDuplicating(false)
    }
  }
  const checkedIds = chosen.map((line) => line.id)
  const duplicateShortcut = useEffectEvent((event: KeyboardEvent) => {
    if (event.defaultPrevented || event.isComposing || !event.ctrlKey || event.altKey || event.shiftKey
      || event.metaKey || event.key.toLowerCase() !== 'd') return
    const target = event.target instanceof HTMLElement ? event.target : null
    if (target?.closest('input:not([type="checkbox"]), textarea, select, [contenteditable], [popover], dialog')) return
    const lineId = target?.closest<HTMLElement>('[data-line-id]')?.dataset.lineId
    const ids = checkedIds.length ? checkedIds : lineId ? [lineId] : focused ? [focused.id] : []
    if (!ids.length) return
    event.preventDefault()
    if (!event.repeat) void duplicate(ids, checkedIds.length > 0)
  })
  useEffect(() => {
    const listener = (event: KeyboardEvent) => duplicateShortcut(event)
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  const pick = (predicate: (l: Line) => boolean) => work.setSelected(new Set(visible.filter(predicate).map((l) => l.id)))

  const move = work.reorderLine
  const afterFor = (targetId: string): string | null => {
    const index = visible.findIndex((l) => l.id === targetId)
    return index > 0 ? visible[index - 1].id : null
  }
  const startDrag = (event: React.PointerEvent, line: Line) => {
    if (!canReorder) return
    event.preventDefault()
    ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
    setDrag({ id: line.id, over: null })
  }
  const dragMove = (event: React.PointerEvent) => {
    if (!dragRef.current) return
    const row = document.elementsFromPoint(event.clientX, event.clientY).find((e) => (e as HTMLElement).dataset?.lineId) as HTMLElement | undefined
    const over = row?.dataset.lineId ?? null
    if (over !== dragRef.current.over) setDrag({ id: dragRef.current.id, over })
    const element = box.current
    if (element) { const rect = element.getBoundingClientRect(); if (event.clientY < rect.top + 30) element.scrollTop -= 12; else if (event.clientY > rect.bottom - 30) element.scrollTop += 12 }
  }
  const dragEnd = () => {
    const current = dragRef.current
    setDrag(null)
    if (!current || !current.over || current.over === current.id) return
    const after = afterFor(current.over)
    if (after === current.id) return
    void move(current.id, after)
  }
  const keyboardMove = (event: React.KeyboardEvent, line: Line) => {
    if (event.defaultPrevented || (event.key !== 'ArrowUp' && event.key !== 'ArrowDown')) return
    const target = event.target as HTMLElement
    if (target.closest('input, textarea, select, [contenteditable], [popover]')) return
    const index = visible.findIndex((l) => l.id === line.id)
    if (event.altKey) {
      if (!canReorder) return
      event.preventDefault()
      if (event.key === 'ArrowUp' && index > 0) void move(line.id, index > 1 ? visible[index - 2].id : null)
      if (event.key === 'ArrowDown' && index < visible.length - 1) void move(line.id, visible[index + 1].id)
      return
    }
    if (event.ctrlKey || event.metaKey || event.shiftKey) return
    event.preventDefault()
    const nextIndex = index + (event.key === 'ArrowUp' ? -1 : 1)
    const next = visible[nextIndex]
    const element = box.current
    if (!next || !element) return
    const rowTop = nextIndex * ROW
    const viewport = element.clientHeight - (header.current?.offsetHeight ?? 0)
    if (viewport > 0 && rowTop < element.scrollTop) element.scrollTop = rowTop
    else if (viewport > 0 && rowTop + ROW > element.scrollTop + viewport) element.scrollTop = rowTop + ROW - viewport
    setScroll({ top: element.scrollTop, height: element.clientHeight })
    if (work.projectId && restoredProjectRef.current === work.projectId && !pendingRestoreRef.current) {
      writeProjectScroll(work.projectId, element.scrollTop)
    }
    keyboardTarget.current = next.id
    work.setFocusId(next.id)
  }

  const openFolder = (line: Line) => { if (line.adopted_take_id) void work.run(() => takesApi.openFolder(line.adopted_take_id!)) }
  const skipCount = work.lines.filter((l) => !l.generate).length
  const waiting = work.status ? work.status.jobs.queued + work.status.jobs.paused : 0
  const ungenerated = work.lines.filter((l) => l.generate && l.takes === 0).map((l) => l.id)
  const generationDisabled = generationIds.length === 0 || invalidCount !== null || switchingLocation

  return (
    <section className="pane list" aria-label={t('work.list')}>
      <div className="toolbar">
        <Menu id="speaker-menu" triggerClassName="select" label={t('work.f.speaker')} title={t('work.f.speaker.hint')}
          trigger={`${t('work.f.speaker')}：${work.filters.speakers.length ? t('work.f.n', { n: work.filters.speakers.length }) : t('work.f.all')} ▾`}>
          {speakers.map((name) => (
            <label key={name || '-'} className="item" role="menuitemcheckbox" aria-checked={work.filters.speakers.includes(name)} data-keep-open>
              <input type="checkbox" checked={work.filters.speakers.includes(name)} onChange={(e) => work.setFilters({ ...work.filters, speakers: e.target.checked ? [...work.filters.speakers, name] : work.filters.speakers.filter((s) => s !== name) })} />
              {' '}{name || t('work.nospeaker')}
            </label>
          ))}
          <Sep />
          <Item onClick={() => work.setFilters({ ...work.filters, speakers: [] })}>{t('work.f.clear')}</Item>
        </Menu>
        <label className="select" title={t('work.f.status')}>{t('work.f.status')}：
          <select aria-label={t('work.f.status')} value={work.filters.status} onChange={(e) => work.setFilters({ ...work.filters, status: e.target.value as StatusFilter })}>
            {STATUSES.map((s) => <option key={s} value={s}>{t(`work.status.${s}` as MessageKey)}</option>)}
          </select>
        </label>
        <Menu id="column-menu" triggerClassName={work.filters.column ? 'select on' : 'select'} label={t('work.f.column')} title={t('work.f.column.hint')}
          trigger={work.filters.column ? `${work.filters.column.name}：${work.filters.column.value || '…'} ▾` : `${t('work.f.column')} ▾`}>
          <div className="cap" aria-hidden="true">{t('work.f.column.pick')}</div>
          {columns.length === 0 && <div className="cap">{t('work.f.column.none')}</div>}
          {columns.map((name) => <Item key={name} checked={work.filters.column?.name === name} onClick={() => work.setFilters({ ...work.filters, column: { name, value: work.filters.column?.value ?? '' } })}>{name}</Item>)}
          {work.filters.column && (
            <div data-keep-open style={{ padding: '.3rem .5rem' }}>
              <input autoComplete="off" type="search" autoFocus value={work.filters.column.value} aria-label={t('work.f.column.value')} placeholder={t('work.f.column.value')}
                onChange={(e) => work.setFilters({ ...work.filters, column: { name: work.filters.column!.name, value: e.target.value } })} onKeyDown={(e) => e.stopPropagation()} />
            </div>
          )}
          <Sep />
          <Item onClick={() => work.setFilters({ ...work.filters, column: null })}>{t('work.f.clear')}</Item>
        </Menu>
        <label className="select">{t('work.f.sort')}：
          <select aria-label={t('work.f.sort')} value={work.filters.sort} onChange={(e) => work.setFilters({ ...work.filters, sort: e.target.value as SortKey })}>
            {SORTS.map((s) => <option key={s} value={s}>{t(`work.sort.${s}` as MessageKey)}</option>)}
          </select>
        </label>
        <span className="spacer" />
        <button className="btn small" type="button" disabled={ungenerated.length === 0 || invalidCount !== null} onClick={() => generate(ungenerated)}>{t('work.genall')}</button>
      </div>
      <div className="band" role="status">
        <span>{t('work.band.shown')} <b>{visible.length}</b> / {work.lines.length} {t('work.band.unit')}</span>
        <span>{t('work.band.skip')} <b>{skipCount}</b> {t('work.band.unit')}</span>
        <span>{t('work.band.selected')} <b>{selected.size}</b> {t('work.band.unit')}</span>
        <span>{t('work.band.waiting')} <b>{waiting}</b> {t('work.band.unit')}</span>
        {!canReorder && <span>{t('work.reorder.script')}</span>}
      </div>
      <div className="lrows" ref={box} style={{ '--state-width': `${stateWidth}px` } as CSSProperties}
        onPointerMove={dragMove} onPointerUp={dragEnd} onPointerCancel={() => setDrag(null)}>
        <div className="lhead" ref={header} role="row">
          <span className="num" title={t('work.reorder.hint')}>{t('work.col.order')}</span>
          <input type="checkbox" aria-label={t('work.col.select')} checked={allSelected}
            ref={(element) => { if (element) element.indeterminate = someSelected }}
            title={t(selected.size > 0 ? 'work.select.clear' : 'work.select.allShown')}
            onChange={() => work.setSelected(selected.size > 0 ? new Set() : new Set(visible.map((l) => l.id)))} />
          <span>ID</span><span>{t('work.col.speaker')}</span><span>{t('work.col.text')}</span><span>{t('work.col.length')}</span>
          <span className="state-head">{t('work.col.state')}
            <span className="state-resize" role="separator" aria-label={t('work.state.resize')} title={t('work.state.resize')}
              aria-orientation="vertical" aria-valuemin={MIN_STATE_WIDTH} aria-valuemax={MAX_STATE_WIDTH} aria-valuenow={stateWidth} tabIndex={0}
              onPointerDown={(event) => {
                if (event.button !== 0) return
                event.preventDefault()
                event.currentTarget.setPointerCapture(event.pointerId)
                resize.current = { x: event.clientX, width: stateWidth }
              }}
              onPointerMove={(event) => {
                if (resize.current) setStateWidth(clampStateWidth(resize.current.width + event.clientX - resize.current.x))
              }}
              onLostPointerCapture={() => { resize.current = null }}
              onKeyDown={(event) => {
                if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
                event.preventDefault()
                setStateWidth((width) => clampStateWidth(width + (event.key === 'ArrowLeft' ? -16 : 16)))
              }} />
          </span><span className="num">{t('work.col.ops')}</span>
        </div>
        <div className="lrow-space" style={{ blockSize: visible.length * ROW }}>
          {visible.length === 0 && <div className="empty-note">{work.lines.length === 0 ? t('work.empty') : t('work.empty.filtered')}</div>}
          {slice.map((line, i) => {
            const top = (first + i) * ROW
            const playback = line.playback
            const playHint = playback ? t(`work.row.play.${playback.kind}`, { take: takeLabel(playback.take_no) }) : t('work.row.noplay')
            const registration = t(line.character ? 'work.speaker.registered' : 'work.speaker.unregistered')
            const cls = ['lrow', selected.has(line.id) ? 'sel' : '', work.focusId === line.id ? 'focus' : '', drag?.over === line.id && drag.id !== line.id ? 'dropline' : '',
              drag?.id === line.id ? 'dragging' : '', line.generate ? '' : 'skipped', line.in_source ? '' : 'gone'].filter(Boolean).join(' ')
            return (
              <div key={line.id} className={cls} role="row" data-line-id={line.id} style={{ top }} tabIndex={work.focusId === line.id ? 0 : -1}
                aria-selected={selected.has(line.id)} onClick={(event) => { work.setFocusId(line.id); event.currentTarget.focus({ preventScroll: true }) }}
                onContextMenu={(event) => {
                  event.preventDefault()
                  const menu = contextMenu.current
                  if (!menu) return
                  setContextLineId(line.id)
                  menu.style.setProperty('--row-menu-x', `${event.clientX}px`)
                  menu.style.setProperty('--row-menu-y', `${event.clientY}px`)
                  event.currentTarget.focus({ preventScroll: true })
                  menu.showPopover?.()
                  menu.querySelector<HTMLElement>('[role="menuitem"]')?.focus()
                }} onKeyDown={(e) => keyboardMove(e, line)}>
                <button className="grip" type="button" disabled={!canReorder} aria-label={t('work.reorder.aria', { id: line.source_id })} title={canReorder ? t('work.reorder.hint') : t('work.reorder.script')}
                  onPointerDown={(e) => startDrag(e, line)}><svg aria-hidden="true"><use href="#i-grip" /></svg></button>
                <input type="checkbox" aria-label={`${t('work.col.select')} ${line.source_id}`} checked={selected.has(line.id)}
                  onClick={(e) => { e.stopPropagation(); shiftClick.current = e.shiftKey }} onChange={() => { toggle(line.id, shiftClick.current); shiftClick.current = false }} />
                <span className="num">{line.source_id}</span>
                <span className="who" title={registration}>
                  <SpeakerAvatar name={line.speaker} registered={Boolean(line.character)} image={line.character?.image_url} label={registration} />
                  <span className={line.character ? 'nm speaker-tag' : 'nm'}>{line.speaker || <span className="num">—</span>}</span>
                </span>
                <span className="text" title={line.text}>{line.text}</span>
                <span className="num">{line.duration != null ? `${seconds(line.duration)}${t('work.sec')}` : '—'}</span>
                <Badges line={line} />
                <span className="rowact">
                  <button className="btn" type="button" disabled={!playback} title={playHint} aria-label={playHint}
                    onClick={(e) => {
                      e.stopPropagation()
                      if (playback) player.play({ takeId: playback.id, lineId: line.id, label: `ID ${line.source_id} ${line.speaker} ${takeLabel(playback.take_no)}` })
                    }}>▶</button>
                  <button className="btn" type="button" disabled={!line.generate || line.generating || invalidCount !== null} title={t('work.row.gen')} onClick={(e) => { e.stopPropagation(); work.setFocusId(line.id); generate([line.id]) }}>{t('work.row.gen')}</button>
                  <button className="btn" type="button" disabled={!line.adopted_take_id} aria-label={t('work.row.folder')} title={t('work.row.folder')} onClick={(e) => { e.stopPropagation(); openFolder(line) }}>
                    <svg className="i" aria-hidden="true"><use href="#i-folder" /></svg></button>
                  <button className="btn" type="button" aria-label={t('work.row.remove')} title={t('work.row.remove.hint')} onClick={(event) => { event.stopPropagation(); void work.removeLine(line.id) }}>
                    <svg className="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16m-10 0V4h4v3m4 0-1 13H7L6 7m4 4v5m4-5v5" /></svg>
                  </button>
                  <button className="btn" type="button" disabled={duplicating} aria-label={t('work.row.duplicate.label', { id: line.source_id })} title={t('work.row.duplicate')}
                    onClick={(event) => { event.stopPropagation(); void duplicate([line.id]) }}>
                    <svg className="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 9h10v10H9zM5 15V5h10" /></svg>
                  </button>
                </span>
              </div>
            )
          })}
        </div>
      </div>
      <div ref={contextMenu} id={`${listId}-context`} className="menu row-context" popover="auto" onClick={(event) => {
        if ((event.target as HTMLElement).closest('button.item')) contextMenu.current?.hidePopover?.()
      }}>
        <div role="menu" aria-label={t('work.row.more', { id: work.lines.find((l) => l.id === contextLineId)?.source_id ?? '' })}>
          <Item disabled={duplicating || !contextLineId} onClick={() => { if (contextLineId) void duplicate([contextLineId]) }}>{t('work.row.duplicate')}</Item>
        </div>
      </div>
      <div className="listfoot">
        <Menu id="sel-menu" label={t('work.select')} trigger={`${t('work.select')} ▾`}>
          <Item onClick={() => work.setSelected(new Set(visible.map((l) => l.id)))}>{t('work.sel.all')}</Item>
          <Item onClick={() => pick((l) => l.generate && l.takes === 0)}>{t('work.sel.ungen')}</Item>
          <Item onClick={() => pick((l) => l.stale.length > 0)}>{t('work.sel.stale')}</Item>
          <Item onClick={() => pick((l) => l.voice.error != null)}>{t('work.sel.failed')}</Item>
          <Sep />
          <Item onClick={() => work.setSelected(new Set())}>{t('work.sel.none')}</Item>
        </Menu>
        <span>{t('work.foot.selected')}</span>
        <span className="split">
          <button className="btn primary" type="button" disabled={generationDisabled} title={generationIds.length === 0 ? t('work.gen.needsel') : undefined} onClick={() => generate(generationIds)}>
            {generationLabel}
          </button>
          <Menu id="genopt-menu" triggerClassName="btn primary" label={t('work.gen.more')} title={generationIds.length === 0 ? t('work.gen.needsel') : t('work.gen.more')} trigger="▾" disabled={generationDisabled}>
            <div className="menu-label" aria-hidden="true">{t('work.gen.where')}</div>
            <Item checked={location === 'local'} hint={t('work.local.gen.hint')} onClick={() => { void chooseLocation('local') }}>{t('work.local.gen')}</Item>
            <Item checked={location === 'colab'} hint={t('work.colab.gen.hint')} onClick={() => { void chooseLocation('colab') }}>{t('work.colab.gen')}</Item>
            <Sep />
            <Item kind="checkbox" checked={noLora} hint={t('work.nolora.hint')} onClick={() => setNoLora(!noLora)}>{t('work.nolora')}</Item>
          </Menu>
          <Dialog open={countAsk !== null} onClose={() => setCountAsk(null)} title={t('work.count.confirm.title')}
            footer={<><span className="spacer" /><button className="btn" type="button" autoFocus onClick={() => setCountAsk(null)}>{t('common.cancel')}</button>
              <button className="btn primary" type="button" onClick={() => {
                if (countAsk) submitGeneration({ ...countAsk, confirm_over_limit: true })
                setCountAsk(null)
              }}>{t('work.gen')}</button></>}>
            <p>{t('work.count.confirm.body', { n: countAsk?.count ?? 0 })}</p>
          </Dialog>
          <Dialog open={colabAsk !== null} onClose={() => setColabAsk(null)} title={t('work.colab.consent.title')}
            footer={<><span className="spacer" /><button className="btn" type="button" autoFocus onClick={() => setColabAsk(null)}>{t('common.cancel')}</button>
              <button className="btn primary" type="button" onClick={agreeColab}>{t('work.colab.consent.ok')}</button></>}>
            <p>{t('work.colab.consent.body1')}</p>
            <ul>
              <li>{t('work.colab.consent.send')}</li>
              <li>{t('work.colab.consent.units')}</li>
              <li>{t('work.colab.consent.wait')}</li>
              <li>{t('work.colab.consent.cli')}</li>
            </ul>
            <p className="muted" role="status">{colabCheck === 'checking' ? t('work.colab.check.checking')
              : colabCheck?.balance != null ? t('work.colab.check.balance', { n: colabCheck.balance })
              : colabCheck?.cli_found === false ? t('work.colab.check.nocli')
              : colabCheck?.logged_in === false ? t('work.colab.check.login') : ''}</p>
          </Dialog>
        </span>
        <div className="take-count">
          <label htmlFor="line-take-count">{t('work.perline')}</label>
          <div className="take-count-field">
            <ComboBox id="line-take-count" label={t('work.perline')} numeric
              toggleLabel={t('work.count.suggestions')} options={COUNT_OPTIONS}
              value={invalidCount ?? String(work.takeCount)} onChange={changeCount} invalid={invalidCount !== null}
              describedBy={invalidCount !== null ? 'line-take-count-error' : undefined}
              actions={<span className="count-step">
                <button className="btn" type="button" aria-label={t('work.count.increase')} onClick={() => stepCount(1)}>▲</button>
                <button className="btn" type="button" aria-label={t('work.count.decrease')} onClick={() => stepCount(-1)}>▼</button>
              </span>} />
            {invalidCount !== null && <span id="line-take-count-error" className="count-error" role="status">{t('work.count.range')}</span>}
          </div>
        </div>
        <span className="sep" aria-hidden="true" />
        <button className="btn" type="button" disabled={chosen.every((l) => l.stale.length === 0)} onClick={() => { void bulk('ack_stale') }}>{t('work.ack')}</button>
        <Menu id="gen-menu" label={t('work.genflag')} trigger={`${t('work.genflag')} ▾`} disabled={selected.size === 0}>
          <Item hint={t('work.genoff.hint')} onClick={() => { void bulk('generate_off') }}>{t('work.genoff')}</Item>
          <Item onClick={() => { void bulk('generate_on') }}>{t('work.genon')}</Item>
        </Menu>
        <button className="btn" type="button" disabled={selected.size === 0} onClick={onBulkEdit}>{t('work.bulk')}</button>
        <button className="btn" type="button" disabled={!checkedIds.length || duplicating}
          onClick={() => { void duplicate(checkedIds, true) }}>{t('work.bulk.duplicate')}</button>
      </div>
    </section>
  )
}

export function Badges({ line }: { line: Line }) {
  const { t } = useI18n()
  const id = useId()
  const cell = useRef<HTMLDivElement>(null)
  const measure = useRef<HTMLDivElement>(null)
  const overflowButton = useRef<HTMLButtonElement>(null)
  const overflowPanel = useRef<HTMLDivElement>(null)
  const hideTimer = useRef<number | undefined>(undefined)
  const pinned = useRef(false)
  const [fit, setFit] = useState(3)
  const badges: { text: string; className: string; detail: string }[] = []
  const add = (key: BadgeKey, className = 'b', params?: Record<string, string | number>) => {
    badges.push({ text: t(`work.b.${key}`, params), className, detail: t(`work.badge.${key}`, params) })
  }
  if (line.stale.length) {
    const reasons = line.stale.map((reason) => t(('work.stale.' + reason) as MessageKey)).join('・')
    add('stale', 'b stale', { reasons })
  }
  if (line.failed || (line.voice.error && line.voice.error !== 'ref_set_not_found')) add('failed', 'b failed')
  if (line.voice.error === 'ref_set_not_found') add('refmissing', 'b vc')
  if (line.voice.warnings.includes('no_voice') && line.generate) add('novoice', 'b vc')
  if (line.takes > 0 && !line.adopted_take_id) add('not_adopted')
  if (line.unsynced.length) add('unsynced', 'b sync')
  if (line.generating) add('running', 'b run')
  if (!line.generate) add('skip', 'b skip')
  else if (line.takes === 0 && !line.generating) add('ungen')
  if (line.adopted_take_id) add('adopted', 'b adopt')
  if (line.takes > 0) add('takes', 'b', { n: line.takes })
  if (line.unrated > 0 && line.takes > 0) add('unrated', 'b', { n: line.unrated })
  if (line.best_rating) badges.push({ text: stars(line.best_rating), className: 'stars', detail: t('work.badge.rating', { n: line.best_rating }) })
  if (Object.keys(line.cfg_override).length) add('cfg', 'b sync')
  if (line.voice.warnings.includes('voice_varies_per_line')) add('vc', 'b vc')
  if (!line.in_source) add('gone')

  useLayoutEffect(() => {
    const element = cell.current
    const ruler = measure.current
    if (!element || !ruler) return
    const update = () => {
      const width = element.getBoundingClientRect().width
      if (!width) return
      const items = Array.from(ruler.children)
      const more = items.pop()
      if (!more) return
      const left = ruler.getBoundingClientRect().left
      const last = items.at(-1)
      if (!last || last.getBoundingClientRect().right - left <= width) {
        setFit(items.length)
        return
      }
      const gap = parseFloat(getComputedStyle(ruler).columnGap) || 0
      const remaining = width - more.getBoundingClientRect().width - gap
      setFit(items.filter((item) => item.getBoundingClientRect().right - left <= remaining).length)
    }
    update()
    const observer = new ResizeObserver(update)
    observer.observe(element)
    observer.observe(ruler)
    return () => observer.disconnect()
  }, [])

  const hidden = badges.slice(fit)
  const moreLabel = t('work.state.more', { n: hidden.length, names: hidden.map(({ text }) => text).join(t('work.badge.separator')) })
  const showBadges = () => {
    window.clearTimeout(hideTimer.current)
    showAnchoredPopover(overflowPanel.current, overflowButton.current)
  }
  const leaveBadges = () => {
    window.clearTimeout(hideTimer.current)
    if (!pinned.current) hideTimer.current = window.setTimeout(() => overflowPanel.current?.hidePopover?.(), 180)
  }
  useEffect(() => () => window.clearTimeout(hideTimer.current), [])
  useEffect(() => {
    if (!overflowPanel.current) pinned.current = false
  }, [hidden.length])

  return <div className="badges line-badges" ref={cell}>
    <div className="badge-measure" ref={measure} aria-hidden="true">
      {badges.map(({ text, className }) => <span key={text} className={className} data-label={text} />)}
      <span className="btn small badge-more" data-label="…" />
    </div>
    {badges.slice(0, fit).map(({ text, className, detail }) =>
      <span key={text} className={className} title={detail} role="img" aria-label={className === 'stars' ? detail : `${text} — ${detail}`}>{text}</span>)}
    {hidden.length > 0 && <>
      <button ref={overflowButton} className="btn small badge-more" type="button" popoverTarget={id} aria-controls={id}
        title={moreLabel} aria-label={moreLabel}
        onMouseEnter={showBadges} onMouseLeave={leaveBadges}
        onClick={(event) => {
          event.preventDefault()
          event.stopPropagation()
          if (pinned.current) {
            pinned.current = false
            overflowPanel.current?.hidePopover?.()
          } else {
            pinned.current = true
            showBadges()
          }
        }}>…</button>
      <div ref={overflowPanel} id={id} className="hint-pop all-line-badges" popover="auto"
        onMouseEnter={() => window.clearTimeout(hideTimer.current)} onMouseLeave={leaveBadges}
        onToggle={(event) => { if (event.newState === 'closed') pinned.current = false }}
        onClick={(event) => event.stopPropagation()}>
        {badges.map(({ text, className, detail }) => <span key={text} className={className} title={detail}>{text}</span>)}
      </div>
    </>}
  </div>
}
type BadgeKey = 'stale' | 'failed' | 'refmissing' | 'novoice' | 'not_adopted' | 'unsynced' | 'running'
  | 'skip' | 'ungen' | 'adopted' | 'takes' | 'unrated' | 'cfg' | 'vc' | 'gone'
export { avatarClass, initial }
