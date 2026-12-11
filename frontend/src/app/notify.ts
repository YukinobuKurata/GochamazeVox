import type { NotifyMethod, Settings } from '../api/settings'
import type { GenStatus } from '../api/work'

export type NotificationPermissionState = 'granted' | 'denied' | 'default' | 'unsupported'

export type CompletionEvent = {
  kind: 'completed' | 'stopped'
  reason: 'done' | 'paused' | 'canceled' | 'error'
  done: number
  failed: number
  canceled: number
}

export type NotifySettings = {
  enabled: boolean
  method: NotifyMethod
  onStop: boolean
}

export type NotifyDelivery = {
  sound: boolean
  windows: boolean
  banner: boolean
}

export type NotifyDeps = {
  isFocused?: () => boolean
  getPermission?: () => NotificationPermissionState
  playSound?: () => void
  sendWindowsNotification?: (title: string, body: string) => void
  showBanner?: (event: CompletionEvent, message: string) => void
}

export function extractNotifySettings(settings: Settings): NotifySettings {
  return {
    enabled: settings.notify_enabled ?? true,
    method: settings.notify_method ?? 'both',
    onStop: settings.notify_on_stop ?? true,
  }
}

export function getNotificationPermission(): NotificationPermissionState {
  if (typeof Notification === 'undefined') return 'unsupported'
  const perm = Notification.permission
  if (perm === 'granted' || perm === 'denied' || perm === 'default') return perm
  return 'unsupported'
}

export async function requestNotificationPermission(): Promise<NotificationPermissionState> {
  if (typeof Notification === 'undefined' || typeof Notification.requestPermission !== 'function') {
    return 'unsupported'
  }
  try {
    const result = await Notification.requestPermission()
    if (result === 'granted' || result === 'denied' || result === 'default') return result
    return 'unsupported'
  } catch {
    return getNotificationPermission()
  }
}

export function isWindowFocused(): boolean {
  if (typeof document === 'undefined') return true
  if (document.visibilityState !== 'visible') return false
  return typeof document.hasFocus === 'function' ? document.hasFocus() : true
}

/**
 * Play a short, gentle two-tone completion chime synthesized with Web Audio API (C-3).
 * No external audio files are used; loudness follows the OS volume.
 */
export function playCompletionChime(): void {
  if (typeof window === 'undefined') return
  const Ctor =
    window.AudioContext ??
    (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) return
  try {
    const ctx = new Ctor()
    const now = ctx.currentTime
    const notes: [number, number, number][] = [
      [523.25, 0, 0.18], // C5
      [659.25, 0.14, 0.34], // E5
    ]
    for (const [freq, offset, duration] of notes) {
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      osc.type = 'sine'
      osc.frequency.setValueAtTime(freq, now + offset)
      gain.gain.setValueAtTime(0.0001, now + offset)
      gain.gain.linearRampToValueAtTime(0.14, now + offset + 0.015)
      gain.gain.exponentialRampToValueAtTime(0.0001, now + offset + duration)
      osc.connect(gain)
      gain.connect(ctx.destination)
      osc.start(now + offset)
      osc.stop(now + offset + duration + 0.02)
    }
    window.setTimeout(() => {
      void ctx.close().catch(() => undefined)
    }, 650)
  } catch {
    // Ignore audio context restrictions or missing Web Audio in headless environments.
  }
}

function sendBrowserNotification(title: string, body: string): void {
  if (typeof Notification === 'undefined' || Notification.permission !== 'granted') return
  try {
    const notification = new Notification(title, { body })
    notification.onclick = () => {
      try {
        window.focus()
      } catch {
        // ignore
      }
      notification.close()
    }
  } catch {
    // ignore
  }
}

function hasActiveLineJobs(status: GenStatus): boolean {
  const activeCount = (status.jobs?.queued ?? 0) + (status.jobs?.running ?? 0)
  if (activeCount > 0) return true
  return Boolean(status.current && status.current.line_id !== null)
}

function hasAnyPendingLineJobs(status: GenStatus): boolean {
  const count = (status.jobs?.queued ?? 0) + (status.jobs?.running ?? 0) + (status.jobs?.paused ?? 0)
  if (count > 0) return true
  return Boolean(status.current && status.current.line_id !== null)
}

/**
 * Tracks SSE status snapshots and emits at most one CompletionEvent when a batch of
 * requested line generation jobs finishes or stops mid-way (C-1, NT-2).
 * Trial / try-read jobs (line_id === null with no line jobs queued) are ignored.
 */
export function createCompletionTracker() {
  let phase: 'uninitialized' | 'idle' | 'running' | 'paused' = 'uninitialized'

  return {
    update(status: GenStatus | null): CompletionEvent | null {
      if (!status) return null
      const activeUnpaused = !status.paused && hasActiveLineJobs(status)
      const pendingAny = hasAnyPendingLineJobs(status)
      const done = status.jobs?.done ?? 0
      const failed = status.jobs?.failed ?? 0
      const canceled = status.jobs?.canceled ?? 0

      if (phase === 'uninitialized') {
        if (activeUnpaused) phase = 'running'
        else if (status.paused && pendingAny) phase = 'paused'
        else phase = 'idle'
        return null
      }

      if (phase === 'idle') {
        if (activeUnpaused) phase = 'running'
        else if (status.paused && pendingAny) phase = 'paused'
        return null
      }

      if (phase === 'paused') {
        if (activeUnpaused) {
          phase = 'running'
        } else if (!pendingAny) {
          phase = 'idle'
        }
        return null
      }

      // phase === 'running'
      if (status.paused && pendingAny) {
        phase = 'paused'
        return { kind: 'stopped', reason: 'paused', done, failed, canceled }
      }
      if (activeUnpaused) {
        return null
      }
      if (pendingAny) {
        // Transitioning between jobs or paused without status.paused flag
        return null
      }

      phase = 'idle'
      if (canceled > 0) {
        return { kind: 'stopped', reason: 'canceled', done, failed, canceled }
      }
      if (done === 0 && failed > 0) {
        return { kind: 'stopped', reason: 'error', done, failed, canceled }
      }
      if (done > 0) {
        return { kind: 'completed', reason: 'done', done, failed, canceled }
      }
      return null
    },
    reset() {
      phase = 'uninitialized'
    },
  }
}

export function dispatchCompletionNotice(
  event: CompletionEvent,
  settings: NotifySettings,
  title: string,
  body: string,
  deps: NotifyDeps = {},
): NotifyDelivery {
  const none: NotifyDelivery = { sound: false, windows: false, banner: false }
  if (!settings.enabled) return none
  if (event.kind === 'stopped' && !settings.onStop) return none

  const focused = (deps.isFocused ?? isWindowFocused)()
  const permission = (deps.getPermission ?? getNotificationPermission)()
  const canNotify = permission === 'granted'

  const wantsWindows = settings.method === 'windows' || settings.method === 'both'
  const wantsSound = settings.method === 'sound' || settings.method === 'both'
  // NT-1 / NT-4: if Windows notifications are not permitted, fall back to sound only.
  const playSoundNow = wantsSound || (wantsWindows && !canNotify)
  // NT-3: Windows notification only when the user is NOT looking at this app's window.
  const sendWindowsNow = !focused && wantsWindows && canNotify

  if (playSoundNow) (deps.playSound ?? playCompletionChime)()
  if (sendWindowsNow) (deps.sendWindowsNotification ?? sendBrowserNotification)(title, body)
  deps.showBanner?.(event, body)

  return { sound: playSoundNow, windows: sendWindowsNow, banner: Boolean(deps.showBanner) }
}
