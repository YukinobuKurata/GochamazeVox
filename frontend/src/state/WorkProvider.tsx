import { createContext, useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode, type RefObject } from 'react'
import { ApiError } from '../api/client'
import { getSettings, patchSettings, type GenerationLocation } from '../api/settings'
import { applyProjectHistory, generation, lines as linesApi, projects as projectsApi, type GenStatus, type HistoryValues, type Line, type Project } from '../api/work'
import { useI18n, type MessageKey } from '../i18n'
import { DEFAULT_FILTERS, visibleLines, type Filters } from './filters'
import { createHistoryStore, historyChanges, lineHistoryChanges, savedLineValues, type HistoryDirection, type HistoryEntry, type HistoryLabel, type HistoryStore } from './history'

const STORE_PROJECT = 'work.project'
const STORE_COUNT = 'work.take-count'

type Toast = {
  key: MessageKey; params?: Record<string, string | number>; tone: 'ok' | 'error'
  undo?: () => Promise<void>; undoMessage?: MessageKey
  historyProjectId?: string; historyEntry?: HistoryEntry; actionLabel?: MessageKey
} | null
export type DetailSaver = (ids?: readonly string[]) => Promise<boolean>
export type GenerationRequest = Parameters<typeof generation.create>[0]
type WorkData = { projectId: string | null; lines: Line[]; modelLabel: string }
const EMPTY_DATA: WorkData = { projectId: null, lines: [], modelLabel: '' }
export type Work = {
  projects: Project[]; projectId: string | null; project: Project | null
  lines: Line[]; visible: Line[]; modelLabel: string; loaded: boolean
  status: GenStatus | null; filters: Filters; setFilters: (f: Filters) => void
  focusId: string | null; setFocusId: (id: string | null) => void
  selected: Set<string>; setSelected: (s: Set<string>) => void
  takeCount: number; setTakeCount: (n: number) => void
  toast: Toast; showToast: (t: Toast) => void; holdToast: (reason: 'hover' | 'focus', hold: boolean) => void
  selectProject: (id: string) => Promise<void>
  reloadProjects: () => Promise<void>; reload: () => Promise<void>
  removeLine: (id: string) => Promise<void>
  reorderLine: (id: string, afterId: string | null) => Promise<void>
  bulkLines: (ids: string[], action: 'set' | 'generate_on' | 'generate_off' | 'ack_stale', values?: HistoryValues) => Promise<void>
  bulkAdoption: (lines: Line[], adopt: boolean) => Promise<void>
  patchLine: (projectId: string, line: Line, changes: HistoryValues, label: HistoryLabel) => Promise<HistoryEntry | undefined>
  recordHistory: HistoryStore['record']
  recording: <T>(action: () => Promise<T>) => Promise<T>
  historyTop: Record<HistoryDirection, HistoryEntry | undefined>
  historyBusy: boolean
  applyHistory: (direction: HistoryDirection, entry?: HistoryEntry, project?: string) => Promise<void>
  saveDetail: RefObject<DetailSaver | null>
  generationLocation: GenerationLocation | null
  changeGenerationLocation: (location: GenerationLocation) => Promise<void>
  generationBusy: boolean
  withSavedLines: <T>(projectId: string, ids: string[], action: (isCurrent: () => boolean) => Promise<T>,
    beforeSave?: () => Promise<unknown>) => Promise<T | undefined>
  detailRevision: number
  run: <T>(action: () => Promise<T>, okMessage?: MessageKey) => Promise<T | undefined>
  takesVersion: number
}
const Ctx = createContext<Work | null>(null)
export const useWork = (): Work => {
  const value = useContext(Ctx)
  if (!value) throw new Error('useWork must be used inside WorkProvider')
  return value
}

const read = (key: string): string | null => { try { return localStorage.getItem(key) } catch { return null } }
const write = (key: string, value: string) => { try { localStorage.setItem(key, value) } catch { /* storage may be blocked */ } }

export function WorkProvider({ children, historyStore }: { children: ReactNode; historyStore?: HistoryStore }) {
  const { t } = useI18n()
  const [history] = useState(() => historyStore ?? createHistoryStore())
  const { stacks, applying } = useSyncExternalStore(history.subscribe, history.getSnapshot)
  const saveDetail = useRef<DetailSaver | null>(null)
  const [generationLocation, setGenerationLocation] = useState<GenerationLocation | null>(null)
  const generationLock = useRef(false)
  const [generationBusy, setGenerationBusy] = useState(false)
  const [detailRevision, setDetailRevision] = useState(0)
  const editQueue = useRef<Promise<unknown>>(Promise.resolve())
  const pendingEditCount = useRef(0)
  const [pendingEdits, setPendingEdits] = useState(0)
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState<string | null>(null)
  const [data, setData] = useState<WorkData>(EMPTY_DATA)
  const dataRef = useRef(data)
  const [loaded, setLoaded] = useState(false)
  const [status, setStatus] = useState<GenStatus | null>(null)
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS)
  const [focusId, setFocusId] = useState<string | null>(null)
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [takeCount, setTakeCountState] = useState(() => Number(read(STORE_COUNT)) || 5)
  const [toast, showToast] = useState<Toast>(null)
  const [toastHover, setToastHover] = useState(false)
  const [toastFocus, setToastFocus] = useState(false)
  const toastClock = useRef<{ toast: Toast; remaining: number }>({ toast: null, remaining: 0 })
  const [takesVersion, setTakesVersion] = useState(0)
  const idRef = useRef<string | null>(null)
  const projectRevision = useRef(0)
  const loadRevision = useRef(0)
  idRef.current = projectId

  useLayoutEffect(() => () => { projectRevision.current++ }, [projectId])

  useEffect(() => {
    let active = true
    void getSettings().then((settings) => {
      if (active) setGenerationLocation((current) => current ?? settings?.generation_location ?? 'local')
    }).catch(() => undefined)
    return () => { active = false }
  }, [])

  const replaceData = useCallback((next: WorkData) => {
    dataRef.current = next
    setData(next)
  }, [])
  const recording = useCallback(async <T,>(action: () => Promise<T>) => {
    setPendingEdits(++pendingEditCount.current)
    const result = editQueue.current.then(action)
    editQueue.current = result.catch(() => undefined)
    try { return await result }
    finally { setPendingEdits(--pendingEditCount.current) }
  }, [])

  const run = useCallback(async <T,>(action: () => Promise<T>, okMessage?: MessageKey) => {
    try {
      const result = await action()
      if (okMessage) showToast({ key: okMessage, tone: 'ok' })
      return result
    } catch (error) {
      if (error instanceof ApiError) showToast({ key: error.messageKey, params: error.params as Record<string, string | number>, tone: 'error' })
      else throw error
      return undefined
    }
  }, [])

  const changeGenerationLocation = async (location: GenerationLocation) => {
    if (generationLock.current || location === generationLocation) return
    generationLock.current = true
    setGenerationBusy(true)
    try {
      await run(async () => {
        await patchSettings({ generation_location: location })
        setGenerationLocation(location)
      })
    } finally {
      generationLock.current = false
      setGenerationBusy(false)
    }
  }

  const withSavedLines: Work['withSavedLines'] = async (project, ids, action, beforeSave) => {
    if (generationLock.current || ids.length === 0) return
    const targets = new Set(ids)
    const revision = projectRevision.current
    const isCurrent = () => projectRevision.current === revision && idRef.current === project && dataRef.current.projectId === project
      && dataRef.current.lines.filter((line) => targets.has(line.id)).length === targets.size
    if (!isCurrent()) return
    generationLock.current = true
    setGenerationBusy(true)
    try {
      return await run(async () => {
        if (beforeSave) await beforeSave()
        if (!isCurrent()) return
        if (await saveDetail.current?.(ids) === false) {
          showToast({ key: 'work.save.error', tone: 'error', historyProjectId: project })
          return
        }
        if (isCurrent()) return action(isCurrent)
      })
    } finally {
      generationLock.current = false
      setGenerationBusy(false)
    }
  }

  const reload = useCallback(async () => {
    const id = idRef.current
    const revision = ++loadRevision.current
    const current = () => idRef.current === id && loadRevision.current === revision
    if (!id) { replaceData(EMPTY_DATA); setLoaded(true); return }
    try {
      const response = await linesApi.list(id)
      if (current()) { replaceData({ projectId: id, lines: response.lines, modelLabel: response.model.label }); setTakesVersion((v) => v + 1) }
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      if (current() && error.status === 404) setProjectId(null)
    } finally { if (current()) setLoaded(true) }
  }, [replaceData])

  const reloadProjects = useCallback(async () => {
    const list = await projectsApi.list()
    setProjects(list)
    setProjectId((current) => {
      if (current && list.some((p) => p.id === current)) return current
      const saved = read(STORE_PROJECT)
      return list.find((p) => p.id === saved)?.id ?? list[0]?.id ?? null
    })
  }, [])

  useEffect(() => { reloadProjects().catch(() => setLoaded(true)) }, [reloadProjects])
  useEffect(() => {
    if (projectId) write(STORE_PROJECT, projectId)
    setSelected(new Set()); setFocusId(null); setFilters(DEFAULT_FILTERS); setLoaded(false)
    reload().catch(() => undefined)
  }, [projectId, reload])

  // Progress and new takes arrive as server-sent events (docs/ARCHITECTURE.md chapter 4).
  useEffect(() => {
    // ?sse=0 turns the live updates off (for screenshots by a headless browser, which waits for open connections).
    if (typeof EventSource === 'undefined' || new URLSearchParams(window.location.search).get('sse') === '0') { generation.status().then(setStatus).catch(() => undefined); return }
    let timer: number | undefined
    const source = new EventSource('/api/v1/events')
    const onStatus = (event: MessageEvent) => setStatus((JSON.parse(event.data) as { status: GenStatus }).status)
    const refresh = () => { window.clearTimeout(timer); timer = window.setTimeout(() => { reload().catch(() => undefined) }, 300) }
    source.addEventListener('status', onStatus)
    source.addEventListener('take', refresh)
    source.addEventListener('job', refresh)
    generation.status().then(setStatus).catch(() => undefined)
    return () => { window.clearTimeout(timer); source.close() }
  }, [reload])

  useEffect(() => {
    if (!toast?.undo) {
      setToastHover(false)
      setToastFocus(false)
    }
    if (!toast) return
    const clock = toastClock.current
    if (clock.toast !== toast) {
      clock.toast = toast
      clock.remaining = toast.undo ? 10_000 : toast.tone === 'error' ? 8000 : 3500
    }
    if (toast.undo && (toastHover || toastFocus)) return
    const start = performance.now()
    const timer = window.setTimeout(() => showToast(null), clock.remaining)
    return () => {
      window.clearTimeout(timer)
      clock.remaining = Math.max(0, clock.remaining - (performance.now() - start))
    }
  }, [toast, toastHover, toastFocus])

  const applyHistory = useCallback(async (direction: HistoryDirection, requested?: HistoryEntry, project = idRef.current ?? undefined) => {
    if (!project || idRef.current !== project || pendingEditCount.current) return
    if (!history.get(project)[direction].length && direction === 'redo') return
    if (!history.startApply()) return
    try {
      if (await saveDetail.current?.() === false || idRef.current !== project) return
      await run(() => recording(async () => {
        const entries = history.get(project)[direction]
        const entry = requested ?? entries.at(-1)
        if (idRef.current !== project || !entry || !entries.includes(entry)) return
        try {
          await applyProjectHistory(project, entry[direction])
        } catch (error) {
          if (!(error instanceof ApiError) || error.code !== 'undo_conflict') throw error
          history.settle(project, direction, entry, false)
          if (idRef.current === project) {
            await reload()
            setDetailRevision((v) => v + 1)
            showToast({ key: 'error.undo_conflict', tone: 'error', historyProjectId: project })
          }
          return
        }
        history.settle(project, direction, entry, true)
        if (idRef.current !== project) return
        await reload()
        setDetailRevision((v) => v + 1)
        showToast({
          key: direction === 'undo' ? 'work.history.undone' : 'work.history.redone',
          params: { action: t(entry.label.key, entry.label.params) }, tone: 'ok', historyProjectId: project,
          ...(direction === 'undo' && { historyEntry: entry, undo: () => applyHistory('redo', entry, project), actionLabel: 'work.history.redo' }),
        })
      }))
    } finally {
      history.finishApply()
    }
  }, [history, recording, reload, run, t])

  const removeLine = async (id: string) => {
    const project = idRef.current
    const initial = dataRef.current
    if (!project) return
    await run(() => recording(async () => {
      const current = dataRef.current.projectId === project ? dataRef.current : initial
      const line = current.projectId === project ? current.lines.find((item) => item.id === id) : undefined
      if (!line) return
      await linesApi.remove(id)
      const entry = history.record(project, { key: 'work.history.action.remove', params: { id: line.source_id } },
        historyChanges('line', id, { removed: false }, { removed: true }))
      if (idRef.current === project) {
        replaceData({ ...dataRef.current, lines: dataRef.current.lines.filter((item) => item.id !== id) })
        setFocusId((current) => current === id ? null : current)
        setSelected((current) => new Set([...current].filter((selectedId) => selectedId !== id)))
        showToast({ key: 'work.line.removed', tone: 'ok', historyProjectId: project,
          ...(entry && { historyEntry: entry, undo: () => applyHistory('undo', entry, project) }) })
        await reload()
      }
    }))
  }

  const reorderLine = async (id: string, afterId: string | null) => {
    const project = idRef.current
    const initial = dataRef.current
    if (!project) return
    await run(() => recording(async () => {
      const current = dataRef.current.projectId === project ? dataRef.current : initial
      const line = current.projectId === project ? current.lines.find((item) => item.id === id) : undefined
      if (!line) return
      const { order } = await linesApi.reorder(project, id, afterId)
      history.record(project, { key: 'work.history.action.reorder', params: { id: line.source_id } },
        historyChanges('line', id, { order_value: line.order }, { order_value: order }))
      if (idRef.current === project) await reload()
    }))
  }

  const bulkLines: Work['bulkLines'] = async (ids, action, values) => {
    const project = idRef.current
    const initial = dataRef.current
    if (!project) return
    await recording(async () => {
      const current = dataRef.current.projectId === project ? dataRef.current : initial
      if (project !== current.projectId) return
      const result = await linesApi.bulk(project, ids, action, values)
      if (action !== 'ack_stale' && result.changed > 0) {
        const wanted = new Set(ids)
        const after = action === 'set' ? savedLineValues(values ?? {}) : { generate: action === 'generate_on' }
        const changes = current.lines.filter((line) => wanted.has(line.id)).flatMap((line) => lineHistoryChanges(line, after))
        history.record(project, { key: 'work.history.action.bulk', params: { n: result.changed } }, changes)
      }
      if (idRef.current === project) await reload()
    })
  }

  const bulkAdoption: Work['bulkAdoption'] = async (lines, adopt) => {
    const project = projectId
    if (!project || !lines.length) return
    const changes = lines.flatMap((line) => {
      if (!adopt) return lineHistoryChanges(line, { adopted_take_id: null })
      if (line.adopted_take_id || !line.playback || line.playback.rejected) return []
      return lineHistoryChanges(line, { adopted_take_id: line.playback.id })
    })
    if (changes.length > 5000) {
      showToast({ key: 'work.batch.limit', tone: 'error' })
      return
    }
    await run(() => recording(async () => {
      if (idRef.current !== project || !changes.length) return
      // Check the displayed adoption on every line and apply the whole group atomically.
      try {
        await applyProjectHistory(project, changes)
      } catch (error) {
        if (!(error instanceof ApiError && error.code === 'undo_conflict')) throw error
        await reload()
        showToast({ key: 'work.batch.conflict', tone: 'error', historyProjectId: project })
        return
      }
      const params = { n: changes.length }
      history.record(project, { key: adopt ? 'work.history.action.batchAdopt' : 'work.history.action.batchClear', params }, changes)
      if (idRef.current !== project) return
      await reload()
      showToast({ key: adopt ? 'work.batch.adopted' : 'work.batch.cleared', params, tone: 'ok', historyProjectId: project })
    }))
  }

  const patchLine: Work['patchLine'] = (project, fallback, changes, label) => recording(async () => {
    const current = dataRef.current
    const id = fallback.id
    const line = (current.projectId === project ? current.lines.find((item) => item.id === id) : undefined) ?? fallback
    await linesApi.patch(id, changes)
    const saved = savedLineValues(changes)
    const entry = history.record(project, label, lineHistoryChanges(line, saved))
    if (idRef.current === project) {
      // A queued autosave can start before the previous reload has rendered in React.
      const { cfg_override_json, ...fields } = saved
      if (cfg_override_json !== undefined) fields.cfg_override = cfg_override_json
      const newest = dataRef.current
      if (newest.projectId === project) {
        replaceData({ ...newest, lines: newest.lines.map((item) => item.id === id ? { ...item, ...fields } : item) })
      }
      await reload()
    }
    return entry
  })

  const selectProject = useCallback(async (id: string) => {
    setProjectId(id)
    await projectsApi.open(id).catch(() => undefined)
    await reloadProjects()
  }, [reloadProjects])

  const setTakeCount = useCallback((n: number) => { setTakeCountState(n); write(STORE_COUNT, String(n)) }, [])
  const holdToast = (reason: 'hover' | 'focus', hold: boolean) => {
    if (reason === 'hover') setToastHover(hold)
    else setToastFocus(hold)
  }
  const projectData = data.projectId === projectId ? data : EMPTY_DATA
  const visible = useMemo(() => visibleLines(projectData.lines, filters), [projectData.lines, filters])
  const project = useMemo(() => projects.find((p) => p.id === projectId) ?? null, [projects, projectId])
  const projectHistory = projectId ? stacks.get(projectId) : undefined
  const toastIsCurrent = !toast?.historyEntry || projectHistory?.[toast.actionLabel ? 'redo' : 'undo'].includes(toast.historyEntry)
  const shownToast = (!toast?.historyProjectId || toast.historyProjectId === projectId) && toastIsCurrent ? toast : null

  const value: Work = {
    projects, projectId, project, lines: projectData.lines, visible, modelLabel: projectData.modelLabel, loaded, status, filters, setFilters,
    focusId, setFocusId, selected, setSelected, takeCount, setTakeCount, toast: shownToast, showToast, holdToast, selectProject, reloadProjects, reload,
    removeLine, reorderLine, bulkLines, bulkAdoption, patchLine, recordHistory: history.record, recording, run, takesVersion,
    historyTop: { undo: projectHistory?.undo.at(-1), redo: projectHistory?.redo.at(-1) },
    historyBusy: applying || pendingEdits > 0, applyHistory, saveDetail, detailRevision,
    generationLocation, changeGenerationLocation, generationBusy, withSavedLines,
  }
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
