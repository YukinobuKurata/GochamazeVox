import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { takes, type Line, type Take } from '../../api/work'
import { PlayerDock } from './PlayerDock'
import { PlayerProvider } from './player'
import { TakePanel } from './TakePanel'
import { TakeWaveform } from './TakeWaveform'

vi.mock('../../state/WorkProvider', () => ({
  useWork: () => ({ projectId: 'project', visible: [], selected: new Set(), focusId: null, takeCount: 1, takesVersion: 0 }),
}))

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function mockVisibility() {
  const observers = new Map<Element, IntersectionObserverCallback>()
  vi.stubGlobal('IntersectionObserver', class {
    constructor(private callback: IntersectionObserverCallback) {}
    observe(target: Element) { observers.set(target, this.callback) }
    disconnect() {}
  })
  return (target: Element, isIntersecting = true) => {
    act(() => observers.get(target)?.([{ target, isIntersecting } as IntersectionObserverEntry], {} as IntersectionObserver))
  }
}

it('loads visible takes only, shares in-flight and completed data, and keeps the same track while loading', async () => {
  const show = mockVisibility()
  let resolve!: (value: Awaited<ReturnType<typeof takes.waveform>>) => void
  const get = vi.spyOn(takes, 'waveform').mockReturnValue(new Promise((done) => { resolve = done }))
  const props = { takeId: 'visible-take', progress: 25, onSeek: vi.fn() }
  const first = render(<TakeWaveform {...props} />)
  const second = render(<TakeWaveform {...props} timeline={{ label: 'Seek', duration: 10, position: 2.5 }} />)
  const track = first.container.querySelector('.take-waveform')!
  const dock = second.container.querySelector('.take-waveform')!
  expect(track.querySelector('.bar')).not.toBeNull()
  show(track, false)
  expect(get).not.toHaveBeenCalled()
  show(track)
  show(dock)
  expect(get).toHaveBeenCalledExactlyOnceWith('visible-take')
  expect(track.querySelector('.bar')).not.toBeNull()

  await act(async () => resolve({ duration_sec: 10, peaks: [0, 0.5, 1, 0] }))
  expect(first.container.querySelector('.take-waveform')).toBe(track)
  expect(second.container.querySelector('.take-waveform')).toBe(dock)
  expect(track.querySelector('.bar')).toBeNull()
  expect(track.querySelector('clipPath rect')?.getAttribute('width')).toBe('1')
  expect(track.querySelector('.take-waveform-plot')).not.toBeNull()
  expect(dock.querySelector('.take-waveform-plot')).not.toBeNull()

  first.unmount()
  const remounted = render(<TakeWaveform {...props} />)
  show(remounted.container.querySelector('.take-waveform')!)
  await waitFor(() => expect(remounted.container.querySelector('svg')).not.toBeNull())
  expect(get).toHaveBeenCalledTimes(1)
})

it('keeps the progress bar and click seeking when the waveform cannot be read', async () => {
  const show = mockVisibility()
  const get = vi.spyOn(takes, 'waveform').mockRejectedValue(new Error('unsupported'))
  const seek = vi.fn()
  const { container } = render(<TakeWaveform takeId="unsupported-take" progress={35} onSeek={seek} />)
  const track = container.querySelector('.take-waveform')!
  const bar = track.querySelector('.bar')
  vi.spyOn(track, 'getBoundingClientRect').mockReturnValue(new DOMRect(20, 0, 200, 6))
  show(track)
  await act(async () => { await expect(get.mock.results[0].value).rejects.toThrow('unsupported') })
  expect(track.querySelector('.bar')).toBe(bar)
  fireEvent.click(track, { clientX: 70 })
  expect(seek).toHaveBeenCalledWith(0.25)
})

const line: Line = {
  id: 'line', source_id: '1', order: 1, generate: true, speaker: '', text: 'sample', reading: '', voice_caption: '',
  ref_set_name: '', style_caption: '', speed: null, seed: null, origin: 'app', in_source: false, passthrough: [],
  cfg_override: {}, adopted_take_id: null, adopted_take_no: null, duration: null, takes: 1, unrated: 1, rejected: 0,
  best_rating: null, stale: [], unsynced: [], generating: false, voice: { mode: 'none', error: null, warnings: [] },
  character: null, dict_enabled: false, dict_on_reading: false, playback: null, failed: false,
}
const take: Take = {
  id: 'audio-take', take_no: 1, duration: 10, rating: null, rejected: false, adopted: false, seed: 1, base_seed: 1,
  candidate_index: 0, created_at: '2026-12-11', file_deleted: false, path: 'sample.wav', location: 'local', gpu_name: null,
  conditions: { model: null, text: null, style_caption: null, voice: null, speed: null, warnings: [], irodori_commit: null, messages: [], cfg: {} },
}

it('starts an inactive take at the click, seeks while playing, and moves the dock slider in seconds', async () => {
  mockVisibility()
  vi.spyOn(takes, 'list').mockResolvedValue([take])
  const audio = document.createElement('audio')
  vi.stubGlobal('Audio', vi.fn(function () { return audio }))
  let metadata = false
  let paused = true
  vi.spyOn(audio, 'duration', 'get').mockImplementation(() => metadata ? take.duration : NaN)
  vi.spyOn(audio, 'readyState', 'get').mockImplementation(() => metadata ? audio.HAVE_METADATA : audio.HAVE_NOTHING)
  vi.spyOn(audio, 'paused', 'get').mockImplementation(() => paused)
  const load = vi.spyOn(audio, 'load')
  const play = vi.spyOn(audio, 'play').mockImplementation(async () => {
    paused = false
    audio.dispatchEvent(new Event('play'))
  })
  vi.spyOn(audio, 'pause').mockImplementation(() => {
    paused = true
    audio.dispatchEvent(new Event('pause'))
  })

  const { container } = render(<PlayerProvider><TakePanel line={line} /><PlayerDock /></PlayerProvider>)
  const track = await waitFor(() => {
    const element = container.querySelector('.take .take-waveform')
    expect(element).not.toBeNull()
    return element!
  })
  expect(track.querySelector('[role="slider"]')).toBeNull()
  vi.spyOn(track, 'getBoundingClientRect').mockReturnValue(new DOMRect(20, 10, 200, 6))
  fireEvent.click(track, { clientX: 70 })
  expect(audio.getAttribute('src')).toBe(takes.audioUrl(take.id))
  expect(play).toHaveBeenCalledTimes(1)
  expect(audio.currentTime).toBe(0)
  metadata = true
  fireEvent.loadedMetadata(audio)
  expect(audio.currentTime).toBe(2.5)

  fireEvent.click(track, { clientX: 140 })
  expect(audio.currentTime).toBe(6)
  expect(load).toHaveBeenCalledTimes(1)
  expect(play).toHaveBeenCalledTimes(1)

  const slider = screen.getByRole('slider', { name: '再生位置（秒）' }) as HTMLInputElement
  expect(slider.valueAsNumber).toBe(6)
  fireEvent.keyDown(slider, { key: 'ArrowLeft' })
  expect(audio.currentTime).toBe(5)
  fireEvent.keyDown(slider, { key: 'ArrowRight' })
  expect(audio.currentTime).toBe(6)
  fireEvent.keyDown(slider, { key: 'Home' })
  expect(audio.currentTime).toBe(0)
  fireEvent.keyDown(slider, { key: 'End' })
  expect(audio.currentTime).toBe(10)
  fireEvent.change(slider, { target: { value: '3' } })
  expect(audio.currentTime).toBe(3)

  act(() => audio.pause())
  fireEvent.click(track, { clientX: 120 })
  expect(audio.currentTime).toBe(5)
  expect(play).toHaveBeenCalledTimes(2)
  expect(load).toHaveBeenCalledTimes(1)

  // Q-13: Space on the bottom bar's waveform plays or pauses.
  fireEvent.keyDown(slider, { key: ' ' })
  expect(audio.paused).toBe(true)
  fireEvent.keyDown(slider, { key: ' ' })
  expect(play).toHaveBeenCalledTimes(3)
})
