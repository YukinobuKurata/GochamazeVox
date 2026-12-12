import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Speaker, SpeakerSummary } from '../api/speakers'
import type { Line } from '../api/work'
import { squareSpeakerImage } from '../components/speakers/files'
import { LineDetail } from '../components/work/LineDetail'
import { I18nProvider } from '../i18n'
import { SpeakersScreen } from './SpeakersScreen'

vi.mock('../state/WorkProvider', () => ({
  useWork: () => ({
    projectId: 'test-project',
    lines: [],
    reload: async () => undefined,
    run: async (action: () => Promise<unknown>) => action(),
  }),
}))

const speaker: Speaker = {
  id: 's1', slug: 'akari', display_name: 'あかり', voice_mode: 'reference',
  voice_caption: '', default_style_caption: '', default_speed: null,
  seed_mode: 'random', fixed_seed: null, cfg: {}, image_url: null, si_name: null, lora_name: null,
  ref_sets: [{ id: 'g1', name: '通常', is_default: true, clips: [] }],
}
const summary = (entry: Speaker): SpeakerSummary => ({
  id: entry.id, slug: entry.slug, display_name: entry.display_name, image_url: entry.image_url, voice_mode: entry.voice_mode,
  ref_sets: entry.ref_sets.map((group) => group.name), default_ref_set: entry.ref_sets.find((group) => group.is_default)?.name ?? null,
  speaker_group_id: entry.speaker_group_id ?? null,
})
const line = (fields: Partial<Line> = {}): Line => ({
  id: 'l1', source_id: '1', order: 10, generate: true, speaker: 'あかり', text: 'おはよう', reading: '',
  voice_caption: '', ref_set_name: '', style_caption: '', speed: null, seed: null,
  origin: 'app', in_source: false, passthrough: [], cfg_override: {}, adopted_take_id: null, adopted_take_no: null,
  duration: null, takes: 0, unrated: 0, rejected: 0, best_rating: null, stale: [], unsynced: [],
  generating: false, voice: { mode: 'reference', error: null, warnings: [] }, playback: null, failed: false,
  character: { slug: 'akari', image: false, voice_mode: 'reference' }, dict_enabled: true, dict_on_reading: true,
  ...fields,
})

function mockSpeakers(initial: Speaker[], initialGroups: { id: string; name: string }[] = []) {
  const entries = new Map(initial.map((entry) => [entry.id, entry]))
  let groups = [...initialGroups]
  const fetch = vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    if (url.endsWith('/speaker-groups') && method === 'GET') return Response.json(groups)
    if (url.endsWith('/speaker-groups') && method === 'POST') {
      groups = [...groups, { id: `g${groups.length + 1}`, name: JSON.parse(String(init?.body)).name }]
      return Response.json(groups, { status: 201 })
    }
    if (url.endsWith('/speaker-groups/reorder')) {
      const { ids } = JSON.parse(String(init?.body)) as { ids: string[] }
      groups = ids.map((id) => groups.find((group) => group.id === id)!)
      return Response.json(groups)
    }
    if (url.endsWith('/characters/reorder')) {
      const { ids } = JSON.parse(String(init?.body)) as { ids: string[] }
      const all = new Map(entries)
      entries.clear()
      for (const id of ids) entries.set(id, all.get(id)!)
      return Response.json({ saved: true })
    }
    const groupId = url.match(/\/speaker-groups\/([^/]+)$/)?.[1]
    if (groupId && method === 'DELETE') {
      groups = groups.filter((group) => group.id !== groupId)
      for (const [id, entry] of entries) if (entry.speaker_group_id === groupId) entries.set(id, { ...entry, speaker_group_id: null })
      return Response.json(groups)
    }
    if (url.endsWith('/settings')) return Response.json({ generation_location: 'local' })
    if (url.includes('/trials?')) return Response.json({ trials: [], jobs: [] })
    if (url.endsWith('/characters') && method === 'GET') return Response.json([...entries.values()].map(summary))
    if (url.endsWith('/characters') && method === 'POST') {
      const request = JSON.parse(String(init?.body))
      const added = { ...speaker, id: 'new', slug: 'speaker01', display_name: request.display_name, voice_mode: 'none' as const }
      entries.set(added.id, added)
      return Response.json(added, { status: 201 })
    }
    const groupOrder = url.match(/\/characters\/([^/]+)\/ref-sets\/reorder$/)
    if (groupOrder && method === 'POST') {
      const entry = entries.get(groupOrder[1])!
      const { ids } = JSON.parse(String(init?.body)) as { ids: string[] }
      const updated = { ...entry, ref_sets: ids.map((id) => entry.ref_sets.find((group) => group.id === id)!) }
      entries.set(entry.id, updated)
      return Response.json(updated)
    }
    const id = url.split('/').at(-1) ?? ''
    const entry = entries.get(id)
    if (entry && method === 'PATCH') {
      const patch = JSON.parse(String(init?.body))
      if (patch.slug && [...entries.values()].some((other) => other.id !== id && other.slug === patch.slug)) {
        return Response.json({ error: { code: 'character_slug_taken' } }, { status: 422 })
      }
      const updated = { ...entry, ...patch }
      entries.set(id, updated)
      return Response.json(updated)
    }
    if (entry) return Response.json(entry)
    return Response.json(null, { status: 404 })
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  history.replaceState(null, '', location.pathname)
})

describe('Speakers screen', () => {
  it('shows the three panes, saves settings and restores them on reopening', async () => {
    const fetch = mockSpeakers([speaker])
    const first = render(<SpeakersScreen />)
    expect(screen.getByRole('heading', { name: '話者' })).toBeTruthy()
    expect(await screen.findByLabelText('試す文')).toBeTruthy()
    expect(screen.getAllByRole('separator')).toHaveLength(2)
    const acting = await screen.findByLabelText('既定の演技指示')
    fireEvent.change(acting, { target: { value: 'ゆっくり' } })
    fireEvent.blur(acting)
    await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/v1/characters/s1', expect.objectContaining({
      method: 'PATCH', body: JSON.stringify({ default_style_caption: 'ゆっくり' }),
    })))
    await screen.findByText('✓ 自動保存しました')
    first.unmount()
    render(<SpeakersScreen />)
    expect((await screen.findByLabelText<HTMLTextAreaElement>('既定の演技指示')).value).toBe('ゆっくり')
  })

  it('reserves one live error line under the ID and keeps a duplicate local until corrected', async () => {
    const other = { ...speaker, id: 's2', slug: 'other', display_name: '別の話者' }
    mockSpeakers([speaker, other])
    render(<SpeakersScreen />)
    await screen.findByLabelText('ID')
    fireEvent.click(screen.getByRole('button', { name: /あかり/ }))
    const input = await screen.findByLabelText('ID')
    const errorLine = input.nextElementSibling!
    expect(errorLine.className).toBe('speaker-slug-error')
    expect(errorLine.textContent).toBe('')
    expect(errorLine.getAttribute('aria-live')).toBe('polite')
    expect(input.getAttribute('aria-invalid')).toBe('false')
    fireEvent.change(input, { target: { value: 'other' } })
    fireEvent.blur(input)
    expect(await screen.findByText('使用中か無効な ID です')).toBe(errorLine)
    expect(input.getAttribute('aria-invalid')).toBe('true')
    expect(input.getAttribute('aria-describedby')).toBe(errorLine.id)
    expect(screen.queryByRole('alert')).toBeNull()

    const style = screen.getByLabelText('既定の演技指示')
    fireEvent.change(style, { target: { value: '静かに' } })
    fireEvent.blur(style)
    await screen.findByText('✓ 自動保存しました')
    expect(errorLine.textContent).toBe('使用中か無効な ID です')

    fireEvent.change(input, { target: { value: 'akari2' } })
    expect(errorLine.textContent).toBe('使用中か無効な ID です')
    fireEvent.blur(input)
    await waitFor(() => expect(input.getAttribute('aria-invalid')).toBe('false'))
    expect(input.nextElementSibling).toBe(errorLine)
    expect(errorLine.textContent).toBe('')
  })

  it('moves reference audio groups through their menus and keeps the starred group', async () => {
    const added = { id: 'g2', name: '落ち着いた声', is_default: false, clips: [] }
    const fetch = mockSpeakers([{ ...speaker, ref_sets: [...speaker.ref_sets, added] }])
    render(<SpeakersScreen />)
    const list = await screen.findByRole('list', { name: '参照音声グループ' })
    const names = () => Array.from(list.querySelectorAll('legend'), (legend) => legend.textContent)
    const first = within(list).getByRole('group', { name: '通常' })
    const second = within(list).getByRole('group', { name: '落ち着いた声' })
    expect(names()).toEqual(['通常', '落ち着いた声'])
    expect(within(first).getByRole<HTMLButtonElement>('menuitem', { name: '上へ', hidden: true }).disabled).toBe(true)
    expect(within(second).getByRole<HTMLButtonElement>('menuitem', { name: '下へ', hidden: true }).disabled).toBe(true)
    fireEvent.click(within(second).getByRole('button', { name: '「落ち着いた声」の操作' }))
    fireEvent.click(within(second).getByRole('menuitem', { name: '上へ', hidden: true }))
    await waitFor(() => expect(names()).toEqual(['落ち着いた声', '通常']))
    expect(within(first).getByRole('button', { pressed: true }).textContent).toContain('★')
    fireEvent.click(within(second).getByRole('menuitem', { name: '下へ', hidden: true }))
    await waitFor(() => expect(names()).toEqual(['通常', '落ち着いた声']))
    expect(fetch).toHaveBeenCalledWith('/api/v1/characters/s1/ref-sets/reorder', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ ids: ['g2', 'g1'] }),
    }))
    const dataTransfer = { setData: vi.fn(), effectAllowed: '', dropEffect: '' }
    const grip = within(list).getByRole('button', { name: '参照音声グループ 1 番目を並べ替える' })
    fireEvent.dragStart(grip, { dataTransfer })
    fireEvent.dragOver(second.closest('li')!, { dataTransfer })
    fireEvent.drop(second.closest('li')!, { dataTransfer })
    await waitFor(() => expect(names()).toEqual(['落ち着いた声', '通常']))
  })

  it.each([
    ['ja', (name: string) => `「${name}」をエクスプローラーで表示する`, '参照音声をエクスプローラーで表示できませんでした', '既定の演技指示'],
    ['en', (name: string) => `Show “${name}” in File Explorer`, 'Could not show the reference audio in File Explorer', 'Default acting direction'],
  ] as const)('reveals the selected clip and reports failures in %s', async (locale, label, errorMessage, styleLabel) => {
    const name = `${'long-file-name-'.repeat(6)}.wav`
    const clip = { id: 'c1', name, verified: true, duration_sec: 1 }
    const fetch = mockSpeakers([{ ...speaker, ref_sets: [
      { ...speaker.ref_sets[0], clips: [clip] },
      { id: 'g2', name: 'Alternate', is_default: false, clips: [{ ...clip, id: 'c2', verified: false }] },
    ] }])
    const request = fetch.getMockImplementation()!
    fetch.mockImplementation((url, init) => {
      if (url.endsWith('/ref-sets/g1/clips/c1/reveal')) return Promise.resolve(Response.json({ opened: true }))
      if (url.endsWith('/ref-sets/g2/clips/c2/reveal')) {
        return Promise.resolve(Response.json({ error: { code: 'character_clip_reveal_failed' } }, { status: 404 }))
      }
      return request(url, init)
    })
    render(<I18nProvider locale={locale}><SpeakersScreen /></I18nProvider>)
    const [first, second] = await screen.findAllByRole<HTMLButtonElement>('button', { name: label(name) })
    expect(first.type).toBe('button')
    expect(first.title).toBe(label(name))
    expect(first.querySelector('use')?.getAttribute('href')).toBe('#i-folder')
    expect(document.querySelectorAll('symbol#i-folder')).toHaveLength(1)
    expect(first.nextElementSibling?.textContent).toBe('✕')
    first.focus()
    expect(document.activeElement).toBe(first)
    fireEvent.click(first)
    await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/v1/characters/s1/ref-sets/g1/clips/c1/reveal',
      expect.objectContaining({ method: 'POST' })))
    const style = screen.getByLabelText<HTMLTextAreaElement>(styleLabel)
    fireEvent.change(style, { target: { value: 'unsaved draft' } })
    fireEvent.click(second)
    expect((await screen.findByRole('alert')).textContent).toBe(errorMessage)
    expect(fetch.mock.calls.filter(([, init]) => init?.method && init.method !== 'GET')
      .map(([url, init]) => [url, init?.method, init?.body])).toEqual([
      ['/api/v1/characters/s1/ref-sets/g1/clips/c1/reveal', 'POST', undefined],
      ['/api/v1/characters/s1/ref-sets/g2/clips/c2/reveal', 'POST', undefined],
    ])
    expect(screen.getAllByRole('button', { name: label(name) })).toHaveLength(2)
    expect(style.value).toBe('unsaved draft')
  })

  it('requires the v5 confirmation and disables adapters with the low-memory model', async () => {
    mockSpeakers([speaker])
    const view = render(<SpeakersScreen />)
    const inversion = await screen.findByRole<HTMLButtonElement>('button', { name: 'Speaker Inversion を選ぶ…' })
    expect(inversion.disabled).toBe(true)
    fireEvent.click(screen.getByRole('checkbox', { name: 'v5 用です' }))
    expect(inversion.disabled).toBe(false)
    view.rerender(<SpeakersScreen normalModel={false} />)
    expect(inversion.disabled).toBe(true)
    expect(screen.getByRole<HTMLButtonElement>('button', { name: 'LoRA のフォルダを選ぶ…' }).disabled).toBe(true)
  })

  it('crops the center and scales the selected image to 256 by 256 pixels', async () => {
    const close = vi.fn()
    const bitmap = { width: 800, height: 400, close }
    vi.stubGlobal('createImageBitmap', vi.fn(async () => bitmap))
    const drawImage = vi.fn()
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage } as unknown as CanvasRenderingContext2D)
    const png = new Blob(['image'], { type: 'image/png' })
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (this: HTMLCanvasElement, callback, type) {
      expect([this.width, this.height, type]).toEqual([256, 256, 'image/png'])
      callback(png)
    })
    const file = new File(['input'], 'wide.webp', { type: 'image/webp' })
    await expect(squareSpeakerImage(file)).resolves.toBe(png)
    expect(drawImage).toHaveBeenCalledWith(bitmap, 200, 0, 400, 400, 0, 0, 256, 256)
    expect(close).toHaveBeenCalledOnce()
  })

  it('registers the name on a line and selects the new speaker', async () => {
    const fetch = mockSpeakers([])
    const view = render(<LineDetail line={line({ speaker: '店員', character: null })} />)
    fireEvent.click(await screen.findByRole('button', { name: '＋ 登録' }))
    await waitFor(() => expect(location.hash).toBe('#characters'))
    expect(fetch).toHaveBeenCalledWith('/api/v1/characters', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ display_name: '店員', default_group_name: '通常' }),
    }))
    view.rerender(<SpeakersScreen />)
    expect((await screen.findByLabelText<HTMLInputElement>('表示名')).value).toBe('店員')
  })

  it('shows the default reference group in a blank field and explains a missing default', async () => {
    const image = '/api/v1/characters/s1/image'
    mockSpeakers([{ ...speaker, image_url: image }])
    const detail = render(<LineDetail line={line({ character: { slug: 'akari', image: true, image_url: image, voice_mode: 'reference' } })} />)
    const field = await screen.findByPlaceholderText<HTMLInputElement>('空欄なら「通常」を使います')
    expect(field.value).toBe('')
    expect(screen.queryByRole('button', { name: '＋ 登録' })).toBeNull()
    expect(within(screen.getByRole('heading', { name: /セリフの詳細/ })).getByAltText('').getAttribute('src')).toBe(image)
    detail.unmount()
    mockSpeakers([{ ...speaker, ref_sets: [] }])
    render(<LineDetail line={line()} />)
    expect(await screen.findByText('既定の参照音声グループがありません。生成できません')).toBeTruthy()
  })

  it('puts speakers into speaker groups that open and close, and finds speakers by name (S-3)', async () => {
    localStorage.clear()
    // A section's head shows its count only while it is closed.
    const head = (name: string) => [...document.querySelectorAll<HTMLButtonElement>('.side-section-toggle')].find((button) => button.textContent?.startsWith(name)) ?? null
    mockSpeakers([speaker, { ...speaker, id: 's2', slug: 'uki', display_name: 'うき' }])
    render(<SpeakersScreen />)
    expect(await screen.findByRole('button', { name: /あかり/ })).toBeTruthy()
    // No speaker groups yet: one plain list.
    expect(screen.queryByRole('button', { name: /^話者グループなし/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: '＋ 話者グループを追加' }))
    fireEvent.change(screen.getByRole('textbox', { name: '話者グループの名前' }), { target: { value: 'メイン' } })
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: '話者グループを追加' }))
    await waitFor(() => expect(head('メイン')).toBeTruthy())
    expect(head('話者グループなし')!.textContent).toBe('話者グループなし')
    expect(screen.getByText('まだ話者がいません。話者の設定の「話者グループ」の欄で入れられます')).toBeTruthy()
    // The settings field moves the chosen speaker (あかり) into the group.
    fireEvent.change(await screen.findByRole('combobox', { name: '話者グループ' }), { target: { value: 'g1' } })
    await waitFor(() => expect(within(head('メイン')!.closest('section')!).getByRole('button', { name: /あかり/ })).toBeTruthy())
    // Closing a section is remembered.
    fireEvent.click(head('話者グループなし')!)
    expect(head('話者グループなし')!.getAttribute('aria-expanded')).toBe('false')
    expect(head('話者グループなし')!.textContent).toBe('話者グループなし（1）')
    expect(JSON.parse(localStorage.getItem('speakers.sections') ?? '{}')).toEqual({ none: false })
    expect(screen.queryByRole('button', { name: /うき/ })).toBeNull()
    // A search opens every section it finds something in, and hides the others.
    fireEvent.change(screen.getByRole('searchbox', { name: '話者を探す' }), { target: { value: 'う' } })
    expect(screen.getByRole('button', { name: /うき/ })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /^メイン/ })).toBeNull()
  })

  it('moves a speaker dropped on another speaker group and reorders speaker groups by dragging (S-9, S-10)', async () => {
    localStorage.clear()
    const fetch = mockSpeakers(
      [{ ...speaker, speaker_group_id: 'g1' }, { ...speaker, id: 's2', slug: 'uki', display_name: 'うき' }],
      [{ id: 'g1', name: 'メイン' }, { id: 'g2', name: 'サブ' }],
    )
    const sent = (method: string, end: string) => fetch.mock.calls
      .filter(([url, init]) => (init?.method ?? 'GET') === method && String(url).endsWith(end))
      .map(([, init]) => JSON.parse(String(init?.body)))
    render(<SpeakersScreen />)
    const uki = await screen.findByRole('button', { name: /うき/ })
    const toggle = (name: string) => [...document.querySelectorAll<HTMLButtonElement>('.side-section-toggle')].find((button) => button.textContent?.startsWith(name))!
    const dataTransfer = { setData: vi.fn(), effectAllowed: '', dropEffect: '' }
    // うき (no speaker group) onto the head of 「サブ」: into サブ, at its end.
    fireEvent.dragStart(uki.closest('li')!.querySelector('.speaker-grip')!, { dataTransfer })
    const sub = toggle('サブ').parentElement!
    fireEvent.dragOver(sub, { dataTransfer })
    expect(sub.hasAttribute('data-entry-target')).toBe(true)
    fireEvent.drop(sub, { dataTransfer })
    await waitFor(() => expect(sent('PATCH', '/characters/s2')).toEqual([{ speaker_group_id: 'g2' }]))
    await waitFor(() => expect(sent('POST', '/characters/reorder')).toEqual([{ ids: ['s1', 's2'] }]))
    await waitFor(() => expect(within(toggle('サブ').closest('section')!).getByRole('button', { name: /うき/ })).toBeTruthy())
    // 「サブ」 dragged by its grip onto 「メイン」: before it.
    fireEvent.dragStart(screen.getByRole('button', { name: '話者グループ「サブ」を並べ替える' }), { dataTransfer })
    const main = toggle('メイン').parentElement!
    fireEvent.dragOver(main, { dataTransfer })
    expect(main.getAttribute('data-drop')).toBe('before')
    fireEvent.drop(main, { dataTransfer })
    await waitFor(() => expect(sent('POST', '/speaker-groups/reorder')).toEqual([{ ids: ['g2', 'g1'] }]))
  })
})
