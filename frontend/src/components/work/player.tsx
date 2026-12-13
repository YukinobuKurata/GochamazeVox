import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { takes, type Line } from '../../api/work'
import { takeLabel } from './format'

export type Now = { takeId: string; lineId: string; label: string }
export type QueueItem = Now

export function linePlayback(line: Line): QueueItem | null {
  const take = line.playback
  return take && { takeId: take.id, lineId: line.id, label: `ID ${line.source_id} ${line.speaker} ${takeLabel(take.take_no)}` }
}

type PlaybackQueue = { items: QueueItem[]; kind: 'script' | 'adopted' | 'takes' }
type Phase = 'idle' | 'playing' | 'paused' | 'ended' | 'error'
type Player = {
  now: Now | null; phase: Phase; playing: boolean; position: number; duration: number
  speed: number; setSpeed: (v: number) => void; volume: number; setVolume: (v: number) => void; muted: boolean; setMuted: (v: boolean) => void
  play: (item: Now, queue?: PlaybackQueue) => void
  playTake: (item: Now, queue: QueueItem[], startFraction?: number) => void
  updateTakeQueue: (lineId: string | undefined, queue: QueueItem[]) => void
  toggle: () => void; stop: () => void; seek: (fraction: number, resume?: boolean) => void
  sequence: PlaybackQueue | null
}
const Ctx = createContext<Player | null>(null)
export const usePlayer = (): Player => {
  const value = useContext(Ctx)
  if (!value) throw new Error('usePlayer must be used inside PlayerProvider')
  return value
}

export function PlayerProvider({ children, onNowChange }: { children: ReactNode; onNowChange?: (lineId: string) => void }) {
  const audio = useRef<HTMLAudioElement | null>(null)
  if (audio.current === null && typeof Audio !== 'undefined') audio.current = new Audio()
  const [now, setNow] = useState<Now | null>(null)
  const [phase, setPhase] = useState<Phase>('idle')
  const [position, setPosition] = useState(0)
  const [duration, setDuration] = useState(0)
  const [speed, setSpeedState] = useState(1)
  const [volume, setVolumeState] = useState(0.8)
  const [muted, setMutedState] = useState(false)
  const queue = useRef<PlaybackQueue | null>(null)
  const [sequence, setSequence] = useState<PlaybackQueue | null>(null)
  const nowRef = useRef<Now | null>(null)
  const pendingSeek = useRef<number | null>(null)
  const playRequest = useRef(0)
  const notify = useRef(onNowChange)
  notify.current = onNowChange

  const setQueue = useCallback((next: PlaybackQueue | null) => {
    queue.current = next
    setSequence(next)
  }, [])

  const stop = useCallback(() => {
    playRequest.current++
    audio.current?.pause()
    pendingSeek.current = null
    nowRef.current = null
    setQueue(null)
    setNow(null); setPhase('idle'); setPosition(0); setDuration(0)
  }, [setQueue])

  const fail = useCallback(() => {
    if (!nowRef.current) return
    stop()
    setPhase('error')
  }, [stop])

  const resumeAudio = useCallback((element: HTMLAudioElement) => {
    const request = ++playRequest.current
    setPhase('playing')
    void element.play().catch(() => {
      if (request === playRequest.current) fail()
    })
  }, [fail])

  const start = useCallback((item: Now, startFraction?: number) => {
    const element = audio.current
    if (!element) return
    pendingSeek.current = startFraction === undefined ? null : Math.max(0, Math.min(1, startFraction))
    nowRef.current = item
    setNow(item)
    setPosition(0)
    setDuration(0)
    element.src = takes.audioUrl(item.takeId)
    element.load()
    resumeAudio(element)
    notify.current?.(item.lineId)
  }, [resumeAudio])

  useEffect(() => {
    const element = audio.current
    if (!element) return
    const onTime = () => {
      if (!nowRef.current) return
      setPosition(element.currentTime)
      setDuration(Number.isFinite(element.duration) ? element.duration : 0)
    }
    const onMetadata = () => {
      if (pendingSeek.current !== null && Number.isFinite(element.duration)) {
        element.currentTime = pendingSeek.current * element.duration
        pendingSeek.current = null
      }
      onTime()
    }
    const onEnded = () => {
      // A queued event must not advance a source that is already playing in its place.
      if (!element.ended || !nowRef.current) return
      const current = nowRef.current
      const list = queue.current?.items ?? []
      const index = list.findIndex((q) => q.takeId === current.takeId)
      if (index >= 0 && index + 1 < list.length) start(list[index + 1])
      else {
        // Keep the original script range for replay, even after focus followed the final line.
        if (queue.current?.kind === 'takes') setQueue(null)
        setPhase('ended')
      }
    }
    const onPlay = () => {
      if (nowRef.current && !element.paused) setPhase('playing')
    }
    const onPause = () => {
      if (nowRef.current && element.paused && !element.ended) setPhase('paused')
    }
    element.addEventListener('timeupdate', onTime); element.addEventListener('loadedmetadata', onMetadata)
    element.addEventListener('ended', onEnded); element.addEventListener('error', fail)
    element.addEventListener('play', onPlay); element.addEventListener('pause', onPause)
    return () => {
      playRequest.current++
      element.removeEventListener('timeupdate', onTime); element.removeEventListener('loadedmetadata', onMetadata)
      element.removeEventListener('ended', onEnded); element.removeEventListener('error', fail)
      element.removeEventListener('play', onPlay); element.removeEventListener('pause', onPause)
      element.pause()
    }
  }, [fail, setQueue, start])

  useEffect(() => {
    if (!audio.current) return
    audio.current.defaultPlaybackRate = speed
    audio.current.playbackRate = speed
  }, [speed])
  useEffect(() => { if (audio.current) { audio.current.volume = volume; audio.current.muted = muted } }, [volume, muted])

  const play = useCallback((item: Now, list?: PlaybackQueue) => {
    setQueue(list ?? null)
    start(item)
  }, [setQueue, start])
  const toggle = useCallback(() => {
    const element = audio.current
    if (!element || !nowRef.current) return
    if (element.paused) resumeAudio(element)
    else {
      playRequest.current++
      element.pause()
      setPhase('paused')
    }
  }, [resumeAudio])
  const seek = useCallback((fraction: number, resume = false) => {
    const element = audio.current
    if (!element || !nowRef.current) return
    const target = Math.max(0, Math.min(1, fraction))
    if (element.readyState >= element.HAVE_METADATA && Number.isFinite(element.duration)) {
      element.currentTime = target * element.duration
      setPosition(element.currentTime)
    } else pendingSeek.current = target
    if (resume && element.paused) resumeAudio(element)
  }, [resumeAudio])

  const playTake = useCallback((item: Now, list: QueueItem[], startFraction?: number) => {
    const sameTake = nowRef.current?.takeId === item.takeId
    // A take already loaded by a single-play control can join the comparison
    // queue. Pausing or seeking the current take during a script run keeps its queue.
    if (!sameTake || !queue.current || queue.current.kind === 'takes' || audio.current?.ended) {
      setQueue({ items: list, kind: 'takes' })
    }
    if (!sameTake) start(item, startFraction)
    else if (startFraction !== undefined) seek(startFraction, true)
    else toggle()
  }, [seek, setQueue, start, toggle])

  const updateTakeQueue = useCallback((lineId: string | undefined, list: QueueItem[]) => {
    if (queue.current?.kind !== 'takes') return
    const current = nowRef.current
    if (!current || current.lineId !== lineId) setQueue(null)
    else setQueue({
      items: list.some((item) => item.takeId === current.takeId) ? list : [],
      kind: 'takes',
    })
  }, [setQueue])

  const value = useMemo<Player>(() => ({
    now, phase, playing: phase === 'playing', position, duration, speed, setSpeed: setSpeedState, volume, setVolume: setVolumeState, muted, setMuted: setMutedState,
    play, playTake, updateTakeQueue, toggle, stop, seek, sequence,
  }), [now, phase, position, duration, speed, volume, muted, play, playTake, updateTakeQueue, toggle, stop, seek, sequence])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
