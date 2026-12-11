import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { takes } from '../../api/work'

type Waveform = Awaited<ReturnType<typeof takes.waveform>>
const requests = new Map<string, Promise<Waveform>>()

type Props = {
  takeId: string
  progress: number
  onSeek: (fraction: number) => void
  /** The bottom bar's waveform: a keyboard slider. onToggle plays or pauses with Space (Q-13). */
  timeline?: { label: string; position: number; duration: number; onToggle?: () => void; hint?: string }
}

export function TakeWaveform({ takeId, progress, onSeek, timeline }: Props) {
  const track = useRef<HTMLDivElement>(null)
  const [loaded, setLoaded] = useState<{ takeId: string; data: Waveform }>()
  const waveform = loaded?.takeId === takeId ? loaded.data : undefined
  const pathId = useId()
  const playedId = useId()

  useEffect(() => {
    const element = track.current
    if (!element || typeof IntersectionObserver === 'undefined') return
    let active = true
    const observer = new IntersectionObserver((entries) => {
      if (!active || !entries.some((entry) => entry.isIntersecting)) return
      observer.disconnect()
      let request = requests.get(takeId)
      if (!request) {
        request = takes.waveform(takeId).catch((error: unknown) => {
          requests.delete(takeId)
          throw error
        })
        requests.set(takeId, request)
      }
      void request.then((data) => {
        if (active) setLoaded({ takeId, data })
      }, () => { /* The progress bar stays available for seeking. */ })
    })
    observer.observe(element)
    return () => { active = false; observer.disconnect() }
  }, [takeId])

  const path = useMemo(() => waveform?.peaks.map((peak, index) =>
    peak ? `M${index} ${1 - peak}h1v${2 * peak}h-1Z` : '',
  ).join(''), [waveform])
  const played = Math.max(0, Math.min(100, progress))
  const duration = timeline?.duration || waveform?.duration_sec || 0
  const position = Math.min(timeline?.position ?? 0, duration)
  const seekWithKey = (event: KeyboardEvent<HTMLInputElement>) => {
    const offsets = { ArrowLeft: -1, ArrowRight: 1, ArrowDown: -1, ArrowUp: 1 }
    let seconds: number
    if (event.key === ' ' && timeline?.onToggle) {
      event.preventDefault()
      if (!event.repeat) timeline.onToggle()
      return
    }
    if (event.key === 'Home') seconds = 0
    else if (event.key === 'End') seconds = duration
    else if (Object.hasOwn(offsets, event.key)) seconds = position + offsets[event.key as keyof typeof offsets]
    else return
    event.preventDefault()
    onSeek(Math.max(0, Math.min(1, seconds / duration)))
  }

  return (
    <div ref={track} className={`player-bar take-waveform${timeline ? ' take-waveform-dock' : ''}`}
      onClick={timeline ? undefined : (event) => {
        const rect = event.currentTarget.getBoundingClientRect()
        if (rect.width) onSeek(Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width)))
      }}>
      {waveform ? (
        <svg className="take-waveform-plot" aria-hidden="true" viewBox={`0 0 ${waveform.peaks.length} 2`} preserveAspectRatio="none">
          <defs>
            <path id={pathId} d={path} />
            <clipPath id={playedId}><rect width={waveform.peaks.length * played / 100} height="2" /></clipPath>
          </defs>
          <use href={`#${pathId}`} className="take-waveform-peaks" />
          <use href={`#${pathId}`} className="take-waveform-played" clipPath={`url(#${playedId})`} />
        </svg>
      ) : <div className="bar" aria-hidden="true"><i style={{ width: `${played}%` }} /></div>}
      {timeline && (
        <input type="range" role="slider" className="take-waveform-slider"
          aria-label={timeline.label} title={timeline.hint} aria-keyshortcuts={timeline.onToggle ? 'Space' : undefined} min={0} max={duration} step="any" value={position} disabled={!duration}
          onChange={(event) => onSeek(event.currentTarget.valueAsNumber / duration)} onKeyDown={seekWithKey} />
      )}
    </div>
  )
}
