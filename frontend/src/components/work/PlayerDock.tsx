import { useI18n } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { usePlayer, type QueueItem } from './player'
import { TakeWaveform } from './TakeWaveform'

const SPEEDS = [0.75, 1, 1.25, 1.5, 2]

export function PlayerDock() {
  const { t } = useI18n()
  const work = useWork()
  const player = usePlayer()
  const index = work.visible.findIndex((l) => l.id === work.focusId)
  const go = (delta: number) => {
    const next = work.visible[Math.max(0, Math.min(work.visible.length - 1, (index < 0 ? 0 : index) + delta))]
    if (!next) return
    work.setFocusId(next.id)
    if (player.playing && next.adopted_take_id) player.play({ takeId: next.adopted_take_id, lineId: next.id, label: `ID ${next.source_id} ${next.speaker}` })
  }
  const playAll = () => {
    const queue: QueueItem[] = work.visible.filter((l) => l.adopted_take_id).map((l) => ({ takeId: l.adopted_take_id!, lineId: l.id, label: `ID ${l.source_id} ${l.speaker}` }))
    if (queue.length) player.play(queue[0], queue)
  }
  const hasAdopted = work.visible.some((l) => l.adopted_take_id)
  return (
    <div className="dock" role="group" aria-label={t('work.dock')}>
      <button className="btn" type="button" disabled={index <= 0} onClick={() => go(-1)}>◀ {t('work.dock.prev')}</button>
      <button className="btn" type="button" disabled={index < 0 || index >= work.visible.length - 1} onClick={() => go(1)}>{t('work.dock.next')} ▶</button>
      <button className="btn" type="button" disabled={!hasAdopted} onClick={playAll} title={t('work.dock.all.hint')}>{t('work.dock.all')}</button>
      {player.now && <button className="btn dock-toggle" type="button" onClick={player.toggle} aria-label={player.playing ? t('work.pause') : t('work.play')}>{player.playing ? '❚❚' : '▶'}</button>}
      {player.now && <button className="btn" type="button" onClick={player.stop}>{t('work.dock.stop')}</button>}
      <span className="now" role="status">{player.now ? `${t('work.dock.now')}：${player.now.label}${player.queueActive ? `（${t('work.dock.queue')}）` : ''}` : t('work.dock.idle')}</span>
      {player.now ? <TakeWaveform takeId={player.now.takeId} progress={player.duration ? 100 * player.position / player.duration : 0}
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
