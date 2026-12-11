import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Speaker } from '../../api/speakers'
import type { Trial, TrialRequest } from '../../api/trials'
import { TrialPanel } from './TrialPanel'

const verifiedClip = { id: 'clip', name: 'voice.wav', verified: true, duration_sec: 1 }
const speaker: Speaker = {
  id: 's1', slug: 'akari', display_name: 'あかり', voice_mode: 'reference',
  voice_caption: '', default_style_caption: '穏やかに', default_speed: 1.1,
  seed_mode: 'fixed', fixed_seed: 19, cfg: { tag: 6 }, image_url: null, si_name: null, lora_name: null,
  ref_sets: [
    { id: 'alt', name: 'ささやき', is_default: false, clips: [verifiedClip] },
    { id: 'default', name: '通常', is_default: true, clips: [verifiedClip] },
  ],
}

function mockTrials(location: 'local' | 'colab' = 'local', beforeCreate: () => Promise<void> = async () => {}) {
  const requests: TrialRequest[] = []
  const items: Trial[] = []
  const fetch = vi.fn(async (path: string, init?: RequestInit) => {
    const url = new URL(path, 'http://localhost')
    if (url.pathname === '/api/v1/settings') return Response.json({ generation_location: location })
    if (url.pathname === '/api/v1/trials' && init?.method === 'POST') {
      const request = JSON.parse(String(init.body)) as TrialRequest
      requests.push(request)
      await beforeCreate()
      const id = String(requests.length)
      items.unshift({
        id, job_id: id, kind: 'trial', character_id: request.character_id ?? null,
        dictionary_id: null, project_id: null, input: request, sent_text: request.reading || request.text,
        duration: 1.5, sample_rate: 44100, seed: request.seed ?? 19, created_at: '2026-12-10',
      })
      return Response.json({ job_id: id }, { status: 201 })
    }
    if (url.pathname === '/api/v1/trials') {
      const character = url.searchParams.get('character_id')
      const kind = url.searchParams.get('kind')
      return Response.json({ trials: items.filter((trial) => trial.character_id === character && trial.kind === kind), jobs: [] })
    }
    return Response.json(null, { status: 404 })
  })
  vi.stubGlobal('fetch', fetch)
  return { requests, fetch }
}

const field = (name: string) => screen.getByLabelText<HTMLInputElement>(name)
const button = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name })

afterEach(() => vi.unstubAllGlobals())

describe('Speaker trial panel', () => {
  it('shows the eight sample choices and inserts the specified sample text', async () => {
    mockTrials()
    render(<TrialPanel speaker={speaker} normalModel />)
    expect(await screen.findByText('この PC で生成します')).toBeTruthy()
    const samples = screen.getByRole('menuitem', { name: '問いかけ', hidden: true }).closest<HTMLElement>('[role="menu"]')!
    expect(within(samples).getAllByRole('menuitem', { hidden: true })).toHaveLength(8)
    expect(screen.getAllByRole('button', { name: /タグ/ }).length).toBeGreaterThan(0) // K-1: the shared tag parts sit on the reading field
    fireEvent.click(button('例文'))
    fireEvent.click(screen.getByRole('menuitem', { name: '問いかけ', hidden: true }))
    expect(field('試す文').value).toBe('えっ、本当に？それって、昨日の話とは違うんじゃないの？')
    expect(field('試す文').getAttribute('maxlength')).toBe('500')
    expect(field('個数').value).toBe('3')
    expect(field('参照音声グループ').value).toBe('default')
    expect(screen.getByText('この話者の辞書を適用します')).toBeTruthy()
  })

  it('keeps text and reading across selections and restores each speaker’s default style and group', async () => {
    const { fetch } = mockTrials()
    const next: Speaker = {
      ...speaker, id: 's2', default_style_caption: '明るく',
      ref_sets: [{ id: 'next-default', name: '通常', is_default: true, clips: [verifiedClip] }],
    }
    const view = render(<TrialPanel speaker={speaker} normalModel />)
    await screen.findByText('この PC で生成します')
    fireEvent.change(field('試す文'), { target: { value: '元の文' } })
    fireEvent.change(field('読み上げ'), { target: { value: '読み方' } })
    fireEvent.change(field('演技指示'), { target: { value: '低い声で' } })
    fireEvent.change(field('参照音声グループ'), { target: { value: 'alt' } })
    view.rerender(<TrialPanel speaker={null} normalModel />)
    view.rerender(<TrialPanel speaker={next} normalModel />)
    await screen.findByText('まだありません')
    expect(field('試す文').value).toBe('元の文')
    expect(field('読み上げ').value).toBe('読み方')
    expect(field('演技指示').value).toBe('明るく')
    expect(field('参照音声グループ').value).toBe('next-default')
    view.rerender(<TrialPanel speaker={speaker} normalModel />)
    await screen.findByText('まだありません')
    expect(field('演技指示').value).toBe('穏やかに')
    expect(field('参照音声グループ').value).toBe('default')
    expect(fetch.mock.calls.some(([, options]) => options?.method === 'PATCH')).toBe(false)
  })

  it('explains disabled generation, sends the selected settings once, and shows only that speaker’s results', async () => {
    let accept = () => {}
    const pending = new Promise<void>((resolve) => { accept = resolve })
    const { requests, fetch } = mockTrials('colab', () => pending)
    const noDefault = { ...speaker, ref_sets: [speaker.ref_sets[0]] }
    const view = render(<TrialPanel speaker={noDefault} normalModel />)
    expect(button('試し生成する').disabled).toBe(true)
    expect(screen.getByText('試す文を入力してください')).toBeTruthy()
    fireEvent.change(field('試す文'), { target: { value: ' こんにちは ' } })
    expect(button('試し生成する').disabled).toBe(true)
    expect(screen.getByText('参照音声グループを選んでください', { selector: 'p' })).toBeTruthy()
    view.rerender(<TrialPanel speaker={speaker} normalModel />)
    expect(await screen.findByText('Google Colab で生成します（準備に数分かかることがあります）')).toBeTruthy()
    fireEvent.change(field('読み上げ'), { target: { value: 'こんにちわ' } })
    fireEvent.change(field('演技指示'), { target: { value: 'やさしく' } })
    fireEvent.change(field('個数'), { target: { value: '2' } })
    fireEvent.click(button('試し生成する'))
    fireEvent.click(button('試し生成する'))
    expect(button('試し生成する').disabled).toBe(true)
    expect(requests).toEqual([{
      kind: 'trial', character_id: 's1', text: 'こんにちは', reading: 'こんにちわ',
      style_caption: 'やさしく', ref_set_name: '通常', count: 2,
    }])
    accept()
    expect(await screen.findByText('試し 1（通常・強さ 既定）')).toBeTruthy()
    expect(screen.getByText('試し 1（通常・強さ 既定）').closest('li')?.querySelector('.trial-action')?.textContent).toBe('')
    view.rerender(<TrialPanel speaker={{ ...speaker, id: 's2', voice_mode: 'none' }} normalModel />)
    expect(screen.queryByLabelText('参照音声グループ')).toBeNull()
    expect(screen.queryByText('試し 1（通常・強さ 既定）')).toBeNull()
    await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/v1/trials?kind=trial&character_id=s2', expect.anything()))
  })

  it('sends two takes with one seed and only the changed strengths in B, then labels both results', async () => {
    const { requests } = mockTrials()
    render(<TrialPanel speaker={speaker} normalModel />)
    await screen.findByText('この PC で生成します')
    fireEvent.change(field('試す文'), { target: { value: 'こんにちは' } })
    fireEvent.click(button('強さだけ変えて2本で比べる'))
    const strengths = within(screen.getByRole('group', { name: '比べる強さ' }))
    expect(strengths.getAllByRole('spinbutton')).toHaveLength(5)
    expect(strengths.getByLabelText<HTMLInputElement>('タグへの従い具合').value).toBe('6')
    expect(button('比べる').disabled).toBe(true)
    fireEvent.change(strengths.getByLabelText('参照音声への似せ具合'), { target: { value: '21' } })
    expect(button('比べる').disabled).toBe(true)
    fireEvent.change(strengths.getByLabelText('参照音声への似せ具合'), { target: { value: '7' } })
    fireEvent.click(button('比べる'))
    expect(await screen.findByText('比べる A（今の強さ）')).toBeTruthy()
    expect(await screen.findByText('比べる B（参照音声への似せ具合 7）')).toBeTruthy()
    expect(requests).toHaveLength(2)
    expect(requests[0]).toMatchObject({ count: 1, seed: expect.any(Number) })
    expect(requests[0]).not.toHaveProperty('cfg_override')
    expect(requests[1]).toEqual({ ...requests[0], cfg_override: { speaker: 7 } })
  })
})
