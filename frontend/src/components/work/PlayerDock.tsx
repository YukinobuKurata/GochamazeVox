import { useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { Item, Menu } from '../ui/Menu'
import { linePlayback, usePlayer, type QueueItem } from './player'
import { TakeWaveform } from './TakeWaveform'

const SPEEDS = [0.75, 1, 1.25, 1.5, 2]

export function PlayerDock() {
  const { t } = useI18n()
  const work = useWork()
  const player = usePlayer()
  const { visible, selected, focusId, filters, projectId } = work
  const { phase, sequence, stop } = player
  const statusId = useId()
  const previous = useRef({ projectId, focusId, selected, filters })
  const [scriptScope, setScriptScope] = useState({ selected, filters })
  useLayoutEffect(() => {
    const prev = previous.current
    previous.current = { projectId, focusId, selected, filters }
    // Automatic focus changes happen during playback. Only invalidate a resting player.
    const changed = prev.focusId !== focusId || prev.filters !== filters ||
      prev.selected.size !== selected.size || (selected.size > 0 && prev.selected !== selected)
    if (prev.projectId !== projectId || (changed && phase !== 'playing' && phase !== 'idle')) stop()
  }, [projectId, focusId, selected, filters, phase, stop])
  const index = visible.findIndex((l) => l.id === focusId)
  const go = (delta: number) => {
    const next = work.visible[Math.max(0, Math.min(work.visible.length - 1, (index < 0 ? 0 : index) + delta))]
    if (!next) return
    work.setFocusId(next.id)
    const item = linePlayback(next)
    if (player.playing && item) player.play(item)
  }
  // Keep the start position in the displayed list, including lines without audio.
  const { queue, adopted } = useMemo(() => {
    const queue: QueueItem[] = []
    const adopted: QueueItem[] = []
    const start = index >= 0 && (!selected.size || selected.has(visible[index].id)) ? index : 0
    visible.forEach((line, i) => {
      const item = linePlayback(line)
      if (!item) return
      if (line.playback?.kind === 'adopted') adopted.push(item)
      if (i >= start && (!selected.size || selected.has(line.id))) queue.push(item)
    })
    return { queue, adopted }
  }, [visible, selected, index])
  const play = (items: QueueItem[], kind: 'script' | 'adopted' = 'script') => {
    setScriptScope({ selected, filters })
    if (items.length) player.play(items[0], { items, kind })
  }
  const current = phase === 'playing' || phase === 'paused' ? player.now : null
  // Changes made while listening do not interrupt this run or carry a stale selection into the next.
  const sameScope = scriptScope.selected === selected && scriptScope.filters === filters
  const replay = phase === 'ended' && sameScope && sequence && sequence.kind !== 'takes' ? sequence : null
  const range = replay?.items ?? queue
  const first = range[0]
  const startId = first && visible.find(line => line.id === first.lineId)?.source_id
  const rangeText = !first ? t('work.dock.empty') : t(
    replay?.kind === 'adopted' ? 'work.dock.adoptedRange' : selected.size ? 'work.dock.checked' : 'work.dock.range',
    { id: startId ?? '—', n: range.length })
  const action = player.playing ? t('work.dock.pause') : current ? t('work.dock.resume')
    : replay ? t('work.dock.replay') : t('work.dock.all')
  const activate = () => {
    if (current) player.toggle()
    else if (replay) player.play(replay.items[0], replay)
    else play(queue)
  }
  const mode = sequence?.kind === 'adopted' ? t('work.dock.adoptedOnly')
    : sequence?.kind === 'script' ? t('work.dock.queue')
    : sequence?.items.length ? t('work.dock.compare') : t('work.dock.single')
  return (
    <div className="dock" role="group" aria-label={t('work.dock')}>
      <button className="btn" type="button" disabled={index <= 0} onClick={() => go(-1)}>◀ {t('work.dock.prev')}</button>
      <button className="btn" type="button" disabled={index < 0 || index >= work.visible.length - 1} onClick={() => go(1)}>{t('work.dock.next')} ▶</button>
      <span className="split">
        <button className="btn dock-main" type="button" disabled={!current && !first} onClick={activate}
          aria-describedby={statusId} title={current ? action : rangeText}>
          <svg aria-hidden="true" viewBox="0 0 16 16" width="14" height="14" fill="currentColor">
            <path d={player.playing ? 'M3 2h4v12H3zM9 2h4v12H9z' : 'M3 1.5v13L14 8z'} />
          </svg>
          {action}
        </button>
        <Menu id="script-play-menu" label={t('work.dock.more')} trigger="▾" title={t('work.dock.more')}>
          <Item disabled={!queue.length} onClick={() => play(queue)}>{t('work.dock.restart')}</Item>
          <Item disabled={!adopted.length} onClick={() => play(adopted, 'adopted')}>{t('work.dock.adopted', { n: adopted.length })}</Item>
        </Menu>
      </span>
      <span className="now" id={statusId} role="status">
        {current ? <>{mode} · {player.playing ? t('work.dock.now') : t('work.dock.paused')}　{current.label}</>
          : <>{phase === 'error' && t('work.dock.error')}{rangeText}</>}
      </span>
      {current ? <TakeWaveform takeId={current.takeId} progress={player.duration ? 100 * player.position / player.duration : 0}
        onSeek={player.seek} timeline={{ label: t('work.dock.position'), duration: player.duration, position: player.position, onToggle: player.toggle, hint: t('work.dock.spaceHint') }} />
        : <span className="spacer" />}
      <label className="vol">{t('work.dock.speed')}
        <select className="select" aria-label={t('work.dock.speed')} value={player.speed} onChange={(e) => player.setSpeed(Number(e.target.value))}>{SPEEDS.map((s) => <option key={s} value={s}>{s.toFixed(2).replace(/0$/, '')}×</option>)}</select></label>
      <label className="vol">{t('work.dock.volume')}
        <input type="range" min="0" max="1" step="0.05" value={player.volume} aria-label={t('work.dock.volume')} onChange={(e) => player.setVolume(Number(e.target.value))} /></label>
      <button className="btn small" type="button" aria-pressed={player.muted} onClick={() => player.setMuted(!player.muted)}>{t('work.dock.mute')}</button>
    </div>
  )
}
