import { usePddMode } from '../../app/PddMode'
import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { generation, takes as takesApi, type Line, type Take } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { useWork, type GenerationRequest } from '../../state/WorkProvider'
import { historyChanges } from '../../state/history'
import { Dialog } from '../ui/Dialog'
import { Item, Menu, Sep } from '../ui/Menu'
import { Toggletip } from '../ui/Toggletip'
import { seconds, takeLabel } from './format'
import { usePlayer } from './player'
import { AddVoiceDialog } from '../speakers/AddVoiceDialog'
import { RereadDialog } from './RereadDialog'
import { TakeWaveform } from './TakeWaveform'

type RatingFilter = 'all' | 'unrated' | `min${1 | 2 | 3 | 4}` | `eq${1 | 2 | 3 | 4 | 5}`
const FILTERS: RatingFilter[] = ['all', 'unrated', 'min4', 'min3', 'min2', 'min1', 'eq5', 'eq4', 'eq3', 'eq2', 'eq1']
type TakeSort = 'newest' | 'number' | 'rating'
const SORT_KEY = 'work.take-sort.v2'

function takeSort(value: string | null): TakeSort {
  return value === 'number' || value === 'rating' ? value : 'newest'
}

function readSort(): TakeSort {
  try {
    return takeSort(localStorage.getItem(SORT_KEY))
  } catch {
    return 'newest'
  }
}

function isTakeCount(n: number): boolean {
  return Number.isInteger(n) && n >= 1 && n <= 200
}

function playbackItem(take: Take, lineId: string, label: string) {
  return { takeId: take.id, lineId, label: `${label}・${takeLabel(take.take_no)}` }
}

export function passesRating(take: Take, f: RatingFilter): boolean {
  if (f === 'all') return true
  if (f === 'unrated') return take.rating === null
  if (f.startsWith('min')) return (take.rating ?? 0) >= Number(f.slice(3))
  return take.rating === Number(f.slice(2))
}

export function TakePanel({ line, saveDetail, onLineChanged }: {
  line: Line | null
  saveDetail?: RefObject<(() => Promise<boolean>) | null>
  onLineChanged?: () => void
}) {
  const { t } = useI18n()
  const pdd = usePddMode()
  const work = useWork()
  const player = usePlayer()
  const { updateTakeQueue } = player
  const [loaded, setLoaded] = useState<{ lineId: string; takes: Take[] } | null>(null)
  const currentTakes = useRef(loaded)
  const [filter, setFilter] = useState<RatingFilter>('all')
  const [sort, setSort] = useState<TakeSort>(readSort)
  const [starPreview, setStarPreview] = useState<{ takeId: string; rating: number } | null>(null)
  // Q-10e: a clicked rating is shown at once and kept until the saved value is reloaded (no blink back).
  const [pendingRating, setPendingRating] = useState<{ takeId: string; rating: number | null } | null>(null)
  const [showRejected, setShowRejected] = useState(true)
  const [autoNext, setAutoNext] = useState(false)
  const [focus, setFocus] = useState<string | null>(null)
  const [conditions, setConditions] = useState<Take | null>(null)
  const [reread, setReread] = useState<{ projectId: string; lineId: string; take: Take } | null>(null)
  const [voiceTake, setVoiceTake] = useState<Take | null>(null)
  const [help, setHelp] = useState(false)
  const [invalidCount, setInvalidCount] = useState<{ draft: string; shared: number } | null>(null)
  const [confirmMore, setConfirmMore] = useState<GenerationRequest | null>(null)
  const countId = useId()
  const lineId = line?.id
  useLayoutEffect(() => { setConfirmMore(null); setReread(null) }, [work.projectId, lineId])
  const storeTakes = useCallback((lineId: string, takes: Take[]) => {
    const snapshot = { lineId, takes }
    currentTakes.current = snapshot
    setLoaded(snapshot)
  }, [])

  useEffect(() => {
    if (!lineId) return
    let alive = true
    takesApi.list(lineId).then((rows) => {
      if (alive) storeTakes(lineId, rows.filter((r) => !r.file_deleted))
    }).catch(() => undefined)
    return () => { alive = false }
  }, [lineId, storeTakes, work.takesVersion])
  useEffect(() => { setPendingRating(null) }, [work.detailRevision])

  const list = loaded && loaded.lineId === lineId ? loaded.takes : undefined
  // Q-10e: drop the clicked rating once the reloaded take shows it (or after a safety timeout).
  useEffect(() => {
    if (!pendingRating) return
    if (list?.find((tk) => tk.id === pendingRating.takeId)?.rating === pendingRating.rating) { setPendingRating(null); return }
    const timer = window.setTimeout(() => setPendingRating(null), 5000)
    return () => window.clearTimeout(timer)
  }, [list, pendingRating])
  const shown = useMemo(() => (list ?? [])
    .filter((tk) => (showRejected || !tk.rejected) && passesRating(tk, filter))
    .sort((a, b) => {
      if (sort === 'newest') {
        return Date.parse(b.created_at) - Date.parse(a.created_at) || b.take_no - a.take_no
      }
      if (sort === 'rating') {
        const rejectedOrder = Number(a.rejected) - Number(b.rejected)
        if (rejectedOrder) return rejectedOrder
        if (!a.rejected && a.rating !== b.rating) return (b.rating ?? 0) - (a.rating ?? 0)
      }
      return a.take_no - b.take_no
    }), [list, filter, showRejected, sort])
  const label = line ? `ID ${line.source_id} ${line.speaker}` : ''
  const playbackQueue = useMemo(() => autoNext && lineId
    ? shown.map((take) => playbackItem(take, lineId, label))
    : [], [autoNext, lineId, label, shown])
  useLayoutEffect(() => {
    updateTakeQueue(lineId, playbackQueue)
  }, [lineId, playbackQueue, updateTakeQueue])
  const focusIndex = Math.max(0, shown.findIndex((tk) => tk.id === focus))
  const current = shown[focusIndex]
  const nowTake = player.now?.takeId

  if (!line) return null
  const rejected = list?.filter((tk) => tk.rejected).length ?? 0
  const unrated = list?.filter((tk) => !tk.rejected && tk.rating === null).length ?? 0
  const countValue = invalidCount?.shared === work.takeCount ? invalidCount.draft : String(work.takeCount)
  const canGenerate = Boolean(work.projectId && work.generationLocation && line.generate && !line.generating && !work.generationBusy)
  const confirmingMore = confirmMore?.project_id === work.projectId && confirmMore?.line_ids[0] === line.id
  const rereadTake = reread?.projectId === work.projectId && reread?.lineId === line.id ? reread.take : null
  const playTake = (tk: Take, startFraction?: number) => {
    setFocus(tk.id)
    player.playTake(playbackItem(tk, line.id, label), playbackQueue, startFraction)
  }
  const update = async (tk: Take, changes: { rating?: number | null; rejected?: boolean }) => {
    const project = work.projectId
    if (!project) return
    if (changes.rating !== undefined) setPendingRating({ takeId: tk.id, rating: changes.rating })
    const saved = await work.run(() => work.recording(async () => {
      const rows = currentTakes.current?.lineId === line.id ? currentTakes.current.takes : list
      const before = rows?.find((take) => take.id === tk.id) ?? tk
      await takesApi.patch(tk.id, changes)
      const entry = historyChanges('take', tk.id, before, changes)
      if (changes.rejected && before.adopted) {
        entry.push(...historyChanges('line', line.id, { adopted_take_id: tk.id }, { adopted_take_id: null }))
      }
      if (currentTakes.current?.lineId === line.id) {
        storeTakes(line.id, currentTakes.current.takes.map((take) =>
          take.id === tk.id ? { ...take, ...changes, adopted: changes.rejected ? false : take.adopted } : take))
      }
      work.recordHistory(project, {
        key: changes.rejected === undefined ? 'work.history.action.rate'
          : changes.rejected ? 'work.history.action.reject' : 'work.history.action.unreject',
        params: { id: line.source_id, take: takeLabel(tk.take_no) },
      }, entry)
      await work.reload()
      return true
    }))
    if (!saved && changes.rating !== undefined) setPendingRating((p) => (p?.takeId === tk.id ? null : p))
  }
  const adopt = (tk: Take | null) => work.run(() => work.recording(async () => {
    const project = work.projectId
    if (!project) return
    const next = tk?.id ?? null
    const rows = currentTakes.current?.lineId === line.id ? currentTakes.current.takes : list
    const before = rows ? rows.find((take) => take.adopted)?.id ?? null : line.adopted_take_id
    await takesApi.adopt(line.id, next)
    if (currentTakes.current?.lineId === line.id) {
      storeTakes(line.id, currentTakes.current.takes.map((take) => ({ ...take, adopted: take.id === next })))
    }
    work.recordHistory(project, {
      key: tk ? 'work.history.action.adopt' : 'work.history.action.unadopt',
      params: { id: line.source_id, take: tk ? takeLabel(tk.take_no) : '' },
    }, historyChanges('line', line.id, { adopted_take_id: before }, { adopted_take_id: next }))
    await work.reload()
  }))
  const more = (request: GenerationRequest) =>
    work.withSavedLines(request.project_id, request.line_ids, async (isCurrent) => {
      await generation.create(request)
      if (isCurrent()) await work.reload()
    })
  // The same seed gives the same sound only in the same place (D-43): remake where the take was made.
  const regenerate = (tk: Take) => {
    const projectId = work.projectId
    if (!projectId) return
    return work.withSavedLines(projectId, [line.id], async (isCurrent) => {
      await generation.create({ project_id: projectId, line_ids: [line.id], count: 1, base_seed: tk.seed, location: tk.location === 'colab' ? 'colab' : 'local' })
      if (isCurrent()) await work.reload()
    })
  }
  const applyConditions = (tk: Take) => {
    const project = work.projectId
    if (!project) return
    const detail = tk.conditions.line_detail ?? null
    let next: Record<string, unknown>
    if (detail) {
      next = {
        reading: detail.reading ?? '',
        style_caption: detail.style_caption ?? '',
        ref_set_name: detail.ref_set_name ?? '',
        voice_caption: detail.voice_caption ?? '',
        speed: detail.speed ?? null,
        seed: detail.seed ?? null,
        cfg_override_json: detail.cfg_override ?? {},
      }
    } else {
      const defaults: Record<string, number> = { text: 3, speaker: 5, voice: 3, style: 5, tag: 5 }
      const cfgOverride: Record<string, number> = {}
      for (const [k, v] of Object.entries(tk.conditions.cfg ?? {})) {
        const shortKey = k.replace(/^cfg_scale_/, '')
        if (shortKey in defaults && typeof v === 'number' && v !== defaults[shortKey]) {
          cfgOverride[shortKey] = v
        }
      }
      const voiceRefSet = typeof tk.conditions.voice?.ref_set === 'string' ? tk.conditions.voice.ref_set : ''
      next = {
        style_caption: tk.conditions.style_caption ?? '',
        ref_set_name: voiceRefSet,
        voice_caption: tk.conditions.voice_caption ?? '',
        speed: tk.conditions.speed ?? null,
        seed: tk.seed,
        cfg_override_json: cfgOverride,
      }
    }
    if (pdd || tk.conditions.model === 'pdd4') delete next.cfg_override_json
    void work.run(async () => {
      if (await saveDetail?.current?.() === false) return
      const entry = await work.patchLine(project, line, next, {
        key: 'work.history.action.conditions', params: { id: line.source_id, take: takeLabel(tk.take_no) },
      })
      onLineChanged?.()
      work.showToast({
        key: detail ? 'work.take.apply_cond.done' : 'work.take.apply_cond.no_reading',
        params: { take: takeLabel(tk.take_no) },
        tone: 'ok',
        historyProjectId: project,
        ...(entry && { historyEntry: entry, undo: () => work.applyHistory('undo', entry, project) }),
      })
    })
  }
  const copyPath = (tk: Take) => { void navigator.clipboard?.writeText(tk.path).then(() => work.showToast({ key: 'work.take.copied', tone: 'ok' })) }

  const onKey = (event: React.KeyboardEvent) => {
    const target = event.target as HTMLElement
    if (event.defaultPrevented || target.closest('dialog, [role="menu"], select, input, textarea')) return
    if ((event.key === 'Enter' || event.key === ' ') && target.closest('button, a')) return
    const step = (d: number) => {
      const next = shown[Math.max(0, Math.min(shown.length - 1, focusIndex + d))]
      if (!next) return
      setFocus(next.id)
      target.closest<HTMLElement>('.take-list')?.focus({ preventScroll: true })
    }
    const lineStep = (d: number) => {
      const i = work.visible.findIndex((l) => l.id === line.id)
      const next = work.visible[i + d]
      if (next) work.setFocusId(next.id)
    }
    const handled = (() => {
      switch (event.key) {
        case ' ': if (current) playTake(current); return true
        case 'ArrowDown': step(1); return true
        case 'ArrowUp': step(-1); return true
        case 'j': case 'J': lineStep(1); return true
        case 'k': case 'K': lineStep(-1); return true
        case '1': case '2': case '3': case '4': case '5': if (current) void update(current, { rating: Number(event.key) }); return true
        case '0': case 'x': case 'X': if (current) void update(current, { rejected: !current.rejected }); return true
        case 'Enter': if (!event.repeat && current && !current.rejected) void adopt(current.adopted ? null : current); return true
        case '?': setHelp(true); return true
        default: return false
      }
    })()
    if (handled) event.preventDefault()
  }

  return (
    <div className="card takes" onKeyDown={onKey}>
      <h2>{t('work.takes')}<Toggletip label={t('work.takes.what')}>{t('work.takes.help')}</Toggletip>
        <span className="meta">{t('work.takes.count', { n: list?.length ?? 0 })}・{t('work.takes.unrated', { n: unrated })}・✕ {rejected}</span></h2>
      <div className="filters">
        <label>{t('work.rating')} <select className="select" aria-label={t('work.rating.filter')} value={filter} onChange={(e) => setFilter(e.target.value as RatingFilter)}>
          <option value="all">{t('work.rating.all')}</option><option value="unrated">{t('work.rating.unrated')}</option>
          <optgroup label={t('work.rating.min')}>{FILTERS.filter((f) => f.startsWith('min')).map((f) => <option key={f} value={f}>★{f.slice(3)} {t('work.rating.up')}</option>)}</optgroup>
          <optgroup label={t('work.rating.eq')}>{FILTERS.filter((f) => f.startsWith('eq')).map((f) => <option key={f} value={f}>★{f.slice(2)}</option>)}</optgroup>
        </select></label>
        <label>{t('work.take.sort')} <select className="select" value={sort} onChange={(e) => {
          const value = takeSort(e.target.value)
          setSort(value)
          try { localStorage.setItem(SORT_KEY, value) } catch { /* storage may be blocked */ }
        }}>
          <option value="newest">{t('work.take.sort.newest')}</option>
          <option value="number">{t('work.take.sort.number')}</option>
          <option value="rating">{t('work.take.sort.rating')}</option>
        </select></label>
        <label><input type="checkbox" checked={showRejected} onChange={(e) => setShowRejected(e.target.checked)} /> {t('work.rejected.show')}</label>
        <label><input type="checkbox" checked={autoNext} onChange={(e) => setAutoNext(e.target.checked)} /> {t('work.autonext')}</label>
      </div>
      {shown.length === 0 && <div className="empty-note">{list?.length ? t('work.takes.nonefiltered') : t('work.takes.none')}</div>}
      <ul className="take-list" role="list" aria-label={t('work.takes')} tabIndex={0}>
        {shown.map((tk) => {
          const isNow = nowTake === tk.id
          const isCurrent = current?.id === tk.id
          const progress = isNow && player.duration ? (player.position / player.duration) * 100 : 0
          const preview = starPreview?.takeId === tk.id ? starPreview.rating : null
          return (
            <li key={tk.id} aria-current={isCurrent ? 'true' : undefined} className={`take${isCurrent ? ' focus' : ''}${tk.rejected ? ' rejected' : ''}`}
              onFocus={() => setFocus(tk.id)} onClick={(event) => {
                setFocus(tk.id)
                if (!(event.target as HTMLElement).closest('button, [role="menu"]')) event.currentTarget.parentElement?.focus({ preventScroll: true })
              }}>
              <button className="play" type="button" aria-label={`${isNow && player.playing ? t('work.pause') : t('work.play')} ${takeLabel(tk.take_no)}`} onClick={(e) => { e.stopPropagation(); playTake(tk) }}>{isNow && player.playing ? '❚❚' : '▶'}</button>
              <span className="tn">{takeLabel(tk.take_no)}</span>
              <span className="num">{seconds(tk.duration)}{t('work.sec')}</span>
              <div className="take-rating">
                <div className="take-stars" role="group" aria-label={`${takeLabel(tk.take_no)} ${t('work.rating')}`}
                  onPointerLeave={(event) => { if (event.pointerType === 'mouse') setStarPreview(null) }}>
                  {[1, 2, 3, 4, 5].map((n) => {
                    // Q-10c: while hovering, keep the current rating visible and show the change on top of it:
                    // kept stars stay solid, stars to add are pale, stars to drop become hollow in the star color.
                    // Hovering the current rating previews clearing it (a click on the same star clears).
                    const shownRating = pendingRating?.takeId === tk.id ? pendingRating.rating : tk.rating
                    const current = shownRating ?? 0
                    let state: '' | 'filled' | 'preview' | 'removing' = n <= current ? 'filled' : ''
                    if (preview !== null) {
                      if (preview === current) state = n <= current ? 'removing' : ''
                      else if (n <= Math.min(preview, current)) state = 'filled'
                      else if (n <= preview) state = 'preview'
                      else if (n <= current) state = 'removing'
                      else state = ''
                    }
                    const filled = state === 'filled' || state === 'preview'
                    const appearance = state ? ` ${state}` : ''
                    return <button key={n} className={`btn take-star${appearance}`}
                      type="button" aria-label={t('work.take.star', { n })} aria-pressed={shownRating === n}
                      onPointerEnter={(event) => { if (event.pointerType === 'mouse') setStarPreview({ takeId: tk.id, rating: n }) }}
                      onClick={() => {
                        setStarPreview(null)
                        void update(tk, { rating: shownRating === n ? null : n })
                      }}>{filled ? '★' : '☆'}</button>
                  })}
                </div>
                <button className="btn take-reject" type="button" aria-label={t('work.take.reject')} title={t('work.take.reject')}
                  aria-pressed={tk.rejected} onClick={() => { void update(tk, { rejected: !tk.rejected }) }}>✕</button>
              </div>
              <TakeWaveform takeId={tk.id} progress={progress} onSeek={(fraction) => playTake(tk, fraction)} />
              <div className="take-adoption">
                {tk.adopted && <span className="adopted">● {t('work.adopted')}</span>}
                <button className="btn small" type="button" disabled={tk.rejected}
                  aria-label={tk.adopted ? t('work.take.unadopt') : undefined} title={tk.adopted ? t('work.take.unadopt') : undefined}
                  onClick={() => { void adopt(tk.adopted ? null : tk) }}>{tk.adopted ? '×' : t('work.adopt')}</button>
              </div>
              <Menu id={`take-menu-${tk.id}`} triggerClassName="btn icon" label={t('work.take.ops')} trigger={<svg className="i" aria-hidden="true"><use href="#i-more" /></svg>}>
                <Item disabled={work.generationBusy} onClick={() => { void regenerate(tk) }}>{t('work.take.same')}</Item>
                <Item onClick={() => {
                  if (work.projectId) setReread({ projectId: work.projectId, lineId: line.id, take: tk })
                }}>{t('work.take.reread')}</Item>
                <Item onClick={() => applyConditions(tk)}>{t('work.take.apply_cond')}</Item>
                {tk.adopted && <Item onClick={() => { void adopt(null) }}>{t('work.take.unadopt')}</Item>}
                <Sep />
                <Item onClick={() => copyPath(tk)}>{t('work.take.copy')}</Item>
                <Item onClick={() => { void work.run(() => takesApi.openFolder(tk.id)) }}>{t('work.take.folder')}</Item>
                <Item hint={t('work.take.cond.hint')} onClick={() => setConditions(tk)}>{t('work.take.cond')}</Item>
                <Sep />
                <Item onClick={() => setVoiceTake(tk)}>{t('voice.add.open')}</Item>
              </Menu>
            </li>
          )
        })}
      </ul>
      <div className="foot">
        <form className="take-more" onSubmit={(event) => {
          event.preventDefault()
          const count = Number(countValue)
          if (!canGenerate || !work.projectId || !work.generationLocation || !isTakeCount(count)) return
          const request = { project_id: work.projectId, line_ids: [line.id], count, location: work.generationLocation }
          if (count > 50) setConfirmMore(request)
          else void more(request)
        }}>
          <label htmlFor={countId}>{t('work.more.gen')}</label>
          <input autoComplete="off" className="select" id={countId} type="number" required min={1} max={200} step={1} value={countValue}
            aria-describedby={`${countId}-range`} onChange={(event) => {
              const { value, valueAsNumber } = event.currentTarget
              if (isTakeCount(valueAsNumber)) {
                setInvalidCount(null)
                work.setTakeCount(valueAsNumber)
              } else setInvalidCount({ draft: value, shared: work.takeCount })
            }} />
          <small id={`${countId}-range`}>1–200</small>
          <button className="btn small" type="submit" disabled={!canGenerate}>{t('work.generate')}</button>
        </form>
        <span className="spacer" />
        <button className="btn small" type="button" disabled={rejected === 0} onClick={() => { void work.run(async () => { const r = await takesApi.deleteRejected(line.id); work.showToast({ key: 'work.removed', params: { n: r.removed }, tone: 'ok' }); await work.reload() }) }}>{t('work.rejected.delete')}</button>
      </div>
      <div className="kbd" role="group" aria-label={t('work.kbd.label')}><kbd>Space</kbd> {t('work.kbd.play')} <kbd>↑</kbd><kbd>↓</kbd> {t('work.kbd.move')} <kbd>J</kbd><kbd>K</kbd> {t('work.kbd.line')} <kbd>1</kbd>–<kbd>5</kbd> {t('work.kbd.star')} <kbd>0</kbd>/<kbd>X</kbd> ✕ <kbd>Enter</kbd> {t('work.kbd.adopt')}
        {' '}<button className="btn take-help" type="button" title={t('work.kbd.title')} aria-label={t('work.kbd.title')} aria-haspopup="dialog" onClick={() => setHelp(true)}>?</button>
      </div>
      <Dialog open={Boolean(conditions)} onClose={() => setConditions(null)} title={t('work.cond.title')} subtitle={conditions ? `ID ${line.source_id} ${takeLabel(conditions.take_no)}` : undefined}
        footer={<><span className="spacer" /><button className="btn" type="button" onClick={() => setConditions(null)}>{t('common.close')}</button></>}>
        {conditions && <dl className="kv">
          <dt>{t('work.cond.model')}</dt><dd>{conditions.conditions.model === 'pdd4' ? t('settings.engine.modelKind.pdd4') : conditions.conditions.model} ／ v5 {conditions.conditions.irodori_commit?.slice(0, 7)}</dd>
          <dt>{t('work.cond.text')}</dt><dd>{conditions.conditions.text}</dd>
          <dt>{t('work.style')}</dt><dd>{conditions.conditions.style_caption ?? '—'}</dd>
          <dt>{t('work.cond.voice')}</dt><dd>{JSON.stringify(conditions.conditions.voice)}</dd>
          <dt>{t('work.speed')}</dt><dd>{conditions.conditions.speed}</dd>
          <dt>{t('work.cfg')}</dt><dd>{conditions.conditions.model === 'pdd4' ? '—' : Object.entries(conditions.conditions.cfg).map(([k, v]) => `${k.replace('cfg_scale_', '')} ${v}`).join(' ／ ')}</dd>
          <dt>{t('work.seed')}</dt><dd>{conditions.seed}（{t('work.cond.base')} {conditions.base_seed} ＋ {conditions.candidate_index}）</dd>
          <dt>{t('work.cond.place')}</dt><dd>{t(`work.place.${conditions.location}` as MessageKey)}{conditions.gpu_name ? `（${conditions.gpu_name}）` : ''}</dd>
          <dt>{t('work.cond.path')}</dt><dd>{conditions.path}</dd>
          {conditions.conditions.warnings?.length ? <><dt>{t('work.cond.warn')}</dt><dd>{conditions.conditions.warnings.join(', ')}</dd></> : null}
        </dl>}
      </Dialog>
      <Dialog open={help} onClose={() => setHelp(false)} title={t('work.kbd.title')} footer={<><span className="spacer" /><button className="btn" type="button" onClick={() => setHelp(false)}>{t('common.close')}</button></>}>
        <h3>{t('work.kbd.take_panel')}</h3>
        <dl className="kv"><dt>Space</dt><dd>{t('work.kbd.play')}</dd><dt>↑ ↓</dt><dd>{t('work.kbd.move')}</dd><dt>J / K</dt><dd>{t('work.kbd.line')}</dd><dt>1–5</dt><dd>{t('work.kbd.star')}</dd>
          <dt>0 / X</dt><dd>{t('work.take.reject')}</dd><dt>Enter</dt><dd>{t('work.kbd.adopt')}</dd><dt>?</dt><dd>{t('work.kbd.title')}</dd></dl>
        <h3>{t('work.kbd.line_list')}</h3>
        <dl className="kv"><dt>Space</dt><dd>{t('work.kbd.line_play')}</dd><dt>↑ ↓</dt><dd>{t('work.kbd.line')}</dd><dt>Alt + ↑ ↓</dt><dd>{t('work.kbd.reorder_script')}</dd></dl>
      </Dialog>
      <Dialog open={confirmingMore} onClose={() => setConfirmMore(null)} title={t('work.take.confirm_title')}
        footer={<><span className="spacer" /><button className="btn" type="button" onClick={() => setConfirmMore(null)}>{t('common.cancel')}</button>
          <button className="btn primary" type="button" disabled={!canGenerate} onClick={() => {
            if (!confirmingMore || !confirmMore) return
            setConfirmMore(null)
            void more({ ...confirmMore, confirm_over_limit: true })
          }}>{t('work.generate')}</button></>}>
        {confirmMore && <p>{t('work.take.confirm_count', { n: confirmMore.count })}</p>}
      </Dialog>
      {voiceTake && <AddVoiceDialog source={{ take_id: voiceTake.id }} speakerName={line.speaker} onClose={() => setVoiceTake(null)} />}
      <RereadDialog
        open={Boolean(rereadTake)}
        line={line}
        take={rereadTake}
        onClose={() => setReread(null)}
        onLineChanged={onLineChanged}
      />
    </div>
  )
}
export type { MessageKey }
