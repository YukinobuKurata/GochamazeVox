import { describe, expect, it, vi } from 'vitest'
import type { GenStatus } from '../api/work'
import { createCompletionTracker, dispatchCompletionNotice, playCompletionChime } from './notify'

function makeStatus(overrides: Partial<GenStatus> = {}): GenStatus {
  return {
    paused: false,
    interrupted: false,
    current: null,
    takes: { done: 0, total: 0 },
    lines: { done: 0, total: 0 },
    jobs: { queued: 0, running: 0, paused: 0, failed: 0, done: 0, canceled: 0 },
    eta_sec: null,
    engine: { state: 'idle', model_loaded: false, model_precision: null, chunk_size: 4, gpu: null, last_error: null },
    colab: null,
    ...overrides,
  }
}

describe('createCompletionTracker', () => {
  it('fires once when all requested line jobs finish, with succeeded and failed counts, never per line', () => {
    const tracker = createCompletionTracker()
    // Initial idle snapshot on connect: no notice
    expect(tracker.update(makeStatus())).toBeNull()

    // 13 lines queued and running
    expect(
      tracker.update(
        makeStatus({
          current: { job_id: 'j1', line_id: 'l1', stage: 'generating', step: null },
          jobs: { queued: 12, running: 1, paused: 0, failed: 0, done: 0, canceled: 0 },
        }),
      ),
    ).toBeNull()

    // Mid-batch: 5 done, 1 failed, 7 remaining -> MUST NOT notify per line
    expect(
      tracker.update(
        makeStatus({
          current: { job_id: 'j7', line_id: 'l7', stage: 'generating', step: null },
          jobs: { queued: 6, running: 1, paused: 0, failed: 1, done: 5, canceled: 0 },
        }),
      ),
    ).toBeNull()

    // All finished: 12 done, 1 failed -> fires ONCE
    expect(
      tracker.update(
        makeStatus({
          current: null,
          jobs: { queued: 0, running: 0, paused: 0, failed: 1, done: 12, canceled: 0 },
        }),
      ),
    ).toEqual({
      kind: 'completed',
      reason: 'done',
      done: 12,
      failed: 1,
      canceled: 0,
    })

    // Repeated idle status after completion: MUST NOT fire again
    expect(
      tracker.update(
        makeStatus({
          current: null,
          jobs: { queued: 0, running: 0, paused: 0, failed: 1, done: 12, canceled: 0 },
        }),
      ),
    ).toBeNull()
  })

  it('fires a stopped event when paused, canceled, or stopped by errors', () => {
    // Pause
    const pauseTracker = createCompletionTracker()
    pauseTracker.update(makeStatus())
    pauseTracker.update(
      makeStatus({
        current: { job_id: 'j1', line_id: 'l1', stage: 'generating', step: null },
        jobs: { queued: 2, running: 1, paused: 0, failed: 0, done: 1, canceled: 0 },
      }),
    )
    expect(
      pauseTracker.update(
        makeStatus({
          paused: true,
          current: null,
          jobs: { queued: 2, running: 0, paused: 1, failed: 0, done: 1, canceled: 0 },
        }),
      ),
    ).toEqual({ kind: 'stopped', reason: 'paused', done: 1, failed: 0, canceled: 0 })
    // Canceling while paused does not double-fire
    expect(
      pauseTracker.update(
        makeStatus({
          paused: false,
          current: null,
          jobs: { queued: 0, running: 0, paused: 0, failed: 0, done: 1, canceled: 3 },
        }),
      ),
    ).toBeNull()

    // Cancel while running
    const cancelTracker = createCompletionTracker()
    cancelTracker.update(makeStatus())
    cancelTracker.update(
      makeStatus({
        current: { job_id: 'j1', line_id: 'l1', stage: 'generating', step: null },
        jobs: { queued: 1, running: 1, paused: 0, failed: 0, done: 0, canceled: 0 },
      }),
    )
    expect(
      cancelTracker.update(
        makeStatus({
          current: null,
          jobs: { queued: 0, running: 0, paused: 0, failed: 0, done: 0, canceled: 2 },
        }),
      ),
    ).toEqual({ kind: 'stopped', reason: 'canceled', done: 0, failed: 0, canceled: 2 })

    // Error stop (0 succeeded, 2 failed)
    const errTracker = createCompletionTracker()
    errTracker.update(makeStatus())
    errTracker.update(
      makeStatus({
        current: { job_id: 'j1', line_id: 'l1', stage: 'generating', step: null, location: 'colab' },
        jobs: { queued: 1, running: 1, paused: 0, failed: 0, done: 0, canceled: 0 },
      }),
    )
    expect(
      errTracker.update(
        makeStatus({
          current: null,
          jobs: { queued: 0, running: 0, paused: 0, failed: 2, done: 0, canceled: 0 },
        }),
      ),
    ).toEqual({ kind: 'stopped', reason: 'error', done: 0, failed: 2, canceled: 0 })
  })

  it('ignores trial and try-read jobs (line_id === null)', () => {
    const tracker = createCompletionTracker()
    expect(tracker.update(makeStatus())).toBeNull()
    expect(
      tracker.update(
        makeStatus({
          current: { job_id: 't1', line_id: null as unknown as string, stage: 'generating', step: null },
          jobs: { queued: 0, running: 0, paused: 0, failed: 0, done: 0, canceled: 0 },
        }),
      ),
    ).toBeNull()
    expect(tracker.update(makeStatus())).toBeNull()
  })

  it('does not fire on startup with previously finished or interrupted jobs', () => {
    const tracker1 = createCompletionTracker()
    expect(
      tracker1.update(
        makeStatus({
          jobs: { queued: 0, running: 0, paused: 0, failed: 0, done: 5, canceled: 0 },
        }),
      ),
    ).toBeNull()

    const tracker2 = createCompletionTracker()
    expect(
      tracker2.update(
        makeStatus({
          paused: true,
          interrupted: true,
          jobs: { queued: 2, running: 0, paused: 1, failed: 0, done: 0, canceled: 0 },
        }),
      ),
    ).toBeNull()
  })
})

describe('dispatchCompletionNotice', () => {
  const completedEvent = { kind: 'completed' as const, reason: 'done' as const, done: 12, failed: 1, canceled: 0 }
  const stoppedEvent = { kind: 'stopped' as const, reason: 'paused' as const, done: 3, failed: 0, canceled: 0 }

  it('does not send Windows notifications when the window is focused (NT-3)', () => {
    const playSound = vi.fn()
    const sendWindowsNotification = vi.fn()
    const showBanner = vi.fn()

    const result = dispatchCompletionNotice(
      completedEvent,
      { enabled: true, method: 'both', onStop: true },
      'GochamazeVox',
      '生成が終わりました。成功 12 件、失敗 1 件',
      {
        isFocused: () => true,
        getPermission: () => 'granted',
        playSound,
        sendWindowsNotification,
        showBanner,
      },
    )

    expect(result).toEqual({ sound: true, windows: false, banner: true })
    expect(playSound).toHaveBeenCalledTimes(1)
    expect(sendWindowsNotification).not.toHaveBeenCalled()
    expect(showBanner).toHaveBeenCalledTimes(1)
  })

  it('sends Windows notification and sound when unfocused and permitted', () => {
    const playSound = vi.fn()
    const sendWindowsNotification = vi.fn()

    const result = dispatchCompletionNotice(
      completedEvent,
      { enabled: true, method: 'both', onStop: true },
      'GochamazeVox',
      '生成が終わりました。成功 12 件、失敗 1 件',
      {
        isFocused: () => false,
        getPermission: () => 'granted',
        playSound,
        sendWindowsNotification,
      },
    )

    expect(result).toEqual({ sound: true, windows: true, banner: false })
    expect(playSound).toHaveBeenCalledTimes(1)
    expect(sendWindowsNotification).toHaveBeenCalledWith(
      'GochamazeVox',
      '生成が終わりました。成功 12 件、失敗 1 件',
    )
  })

  it('falls back to sound only when Windows notification permission is not granted (NT-1, NT-4)', () => {
    const playSound = vi.fn()
    const sendWindowsNotification = vi.fn()

    const result = dispatchCompletionNotice(
      completedEvent,
      { enabled: true, method: 'windows', onStop: true },
      'GochamazeVox',
      '生成が終わりました。成功 12 件、失敗 1 件',
      {
        isFocused: () => false,
        getPermission: () => 'denied',
        playSound,
        sendWindowsNotification,
      },
    )

    expect(result).toEqual({ sound: true, windows: false, banner: false })
    expect(playSound).toHaveBeenCalledTimes(1)
    expect(sendWindowsNotification).not.toHaveBeenCalled()
  })

  it('respects notify_enabled and notify_on_stop', () => {
    const playSound = vi.fn()
    const sendWindowsNotification = vi.fn()

    expect(
      dispatchCompletionNotice(
        completedEvent,
        { enabled: false, method: 'both', onStop: true },
        'GochamazeVox',
        'body',
        { isFocused: () => false, getPermission: () => 'granted', playSound, sendWindowsNotification },
      ),
    ).toEqual({ sound: false, windows: false, banner: false })

    expect(
      dispatchCompletionNotice(
        stoppedEvent,
        { enabled: true, method: 'both', onStop: false },
        'GochamazeVox',
        'body',
        { isFocused: () => false, getPermission: () => 'granted', playSound, sendWindowsNotification },
      ),
    ).toEqual({ sound: false, windows: false, banner: false })

    expect(playSound).not.toHaveBeenCalled()
    expect(sendWindowsNotification).not.toHaveBeenCalled()
  })

  it('synthesizes a Web Audio chime without external files (NT-4)', () => {
    const start = vi.fn()
    const stop = vi.fn()
    const connect = vi.fn()
    const close = vi.fn(async () => undefined)
    class FakeAudioContext {
      currentTime = 0
      destination = {}
      createOscillator() {
        return {
          type: 'sine',
          frequency: { setValueAtTime: vi.fn() },
          connect,
          start,
          stop,
        }
      }
      createGain() {
        return {
          gain: {
            setValueAtTime: vi.fn(),
            linearRampToValueAtTime: vi.fn(),
            exponentialRampToValueAtTime: vi.fn(),
          },
          connect,
        }
      }
      close = close
    }
    vi.stubGlobal('AudioContext', FakeAudioContext)
    try {
      playCompletionChime()
      expect(start).toHaveBeenCalledTimes(2)
      expect(stop).toHaveBeenCalledTimes(2)
    } finally {
      vi.unstubAllGlobals()
    }
  })
})
