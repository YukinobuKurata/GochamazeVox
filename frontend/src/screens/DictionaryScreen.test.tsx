import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ChooseProjectDictionaries } from '../components/dictionary/DictionaryChoices'
import type { Catalog, Entry, Impact } from '../api/dictionaries'
import { DictionaryScreen } from './DictionaryScreen'

const catalog: Catalog = {
  dictionaries: [
    { id: 'common', name: '植物', kind: 'common', owner_id: null, project_ids: ['p'], use_for_new_projects: false, entry_count: 0 },
    { id: 'other', name: '道具', kind: 'common', owner_id: null, project_ids: [], use_for_new_projects: false, entry_count: 0 },
  ],
  projects: [{ id: 'p', name: '公園' }],
}
const entry: Entry = { id: 'e1', surface: '赤い花', reading: 'あかいはな', match_mode: 'exact', memo: '', enabled: true, usage: 1 }
const impact: Impact = {
  count: 1, projects: [{ id: 'p', name: '公園', lines: [{ id: 'l1', source_id: '1', text: '赤い花が咲く', before: '赤い花が咲く', after: 'アカイハナが咲く' }] }],
}

afterEach(() => vi.unstubAllGlobals())

describe('dictionary workspace', () => {
  it('adds a dictionary entry, shows affected lines and auto-saves an edit (D-3)', async () => {
    const disabled = { ...entry, id: 'e0', surface: '雨', enabled: false, usage: 0 }
    const saveCalls: unknown[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/dictionaries')) return Response.json(catalog)
      if (url.endsWith('/entries/e1') && init?.method === 'PUT') {
        saveCalls.push(JSON.parse(String(init.body)))
        return Response.json({ id: 'e1', impact, usage: { e1: 1 } })
      }
      if (url.endsWith('/entries') && init?.method === 'POST') {
        saveCalls.push(JSON.parse(String(init.body)))
        return Response.json({ id: 'e1', impact, usage: { e1: 1 } })
      }
      if (url.endsWith('/entries')) return Response.json([disabled])
      return Response.json(null, { status: 404 })
    }))
    render(<DictionaryScreen />)
    const table = await screen.findByRole('table')
    const disabledRow = await within(table).findByRole('row', { name: /雨/ })
    expect(within(disabledRow).getByText('無効')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '＋ 項目を追加' }))
    fireEvent.change(screen.getByLabelText('言葉'), { target: { value: '赤い花' } })
    fireEvent.change(screen.getByLabelText('読み方'), { target: { value: 'あかいはな' } })
    fireEvent.click(screen.getByRole('button', { name: '項目を追加する' }))
    expect(await screen.findByText('赤い花が咲く')).toBeTruthy()
    expect(screen.getByText('アカイハナが咲く')).toBeTruthy()
    expect(within(table).getByRole('button', { name: '赤い花' }).getAttribute('aria-pressed')).toBe('true')
    const reading = screen.getByLabelText('読み方')
    fireEvent.change(reading, { target: { value: 'アカイハナ' } })
    fireEvent.blur(reading)
    await waitFor(() => expect(saveCalls).toEqual([
      { surface: '赤い花', reading: 'あかいはな', match_mode: 'exact', enabled: true, memo: '' },
      { surface: '赤い花', reading: 'アカイハナ', match_mode: 'exact', enabled: true, memo: '' },
    ]))
  })

  it('stores the common dictionaries in the order selected by a project (D-4)', async () => {
    const onClose = vi.fn()
    const onSaved = vi.fn(async () => undefined)
    const updates: unknown[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/projects/p/dictionaries') && init?.method === 'PUT') {
        updates.push(JSON.parse(String(init.body)))
        return Response.json(['other', 'common'])
      }
      if (url.endsWith('/projects/p/dictionaries')) return Response.json(['common'])
      return Response.json(catalog)
    }))
    render(<ChooseProjectDictionaries projectId="p" onClose={onClose} onSaved={onSaved} />)
    fireEvent.click(await screen.findByRole('checkbox', { name: '道具' }))
    fireEvent.click(screen.getByRole('button', { name: '「道具」を上へ' }))
    fireEvent.click(screen.getByRole('button', { name: '保存' }))
    await waitFor(() => expect(onClose).toHaveBeenCalledOnce())
    expect(onSaved).toHaveBeenCalledOnce()
    expect(updates).toEqual([{ ids: ['other', 'common'] }])
  })

  it('selects from the row, preserves the enabled and reorder controls, and recounts impact after project changes (Q-8, Q-9)', async () => {
    let links: string[] = []
    const calls: string[] = []
    const rain = { ...entry, id: 'e2', surface: '雨', reading: 'あめ', enabled: false }
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/dictionaries')) return Response.json({
        ...catalog, dictionaries: [{ ...catalog.dictionaries[0], project_ids: links }],
      })
      if (url.endsWith('/common/entries')) return Response.json([entry, rain])
      if (url.includes('/common/impact?')) {
        calls.push(url)
        return Response.json(links.length ? impact : { count: 0, projects: [] })
      }
      if (url.endsWith('/common/projects')) {
        links = JSON.parse(String(init?.body)).project_ids
        return Response.json(null)
      }
      if (url.endsWith('/entries/e1')) return Response.json({ id: 'e1', impact, usage: {} })
      if (url.endsWith('/settings')) return Response.json({})
      if (url.endsWith('/characters')) return Response.json([])
      if (url.includes('/trials?')) return Response.json({ trials: [], jobs: [] })
      if (url.endsWith('/apply-text')) return Response.json({ text: '赤い花', spans: [] })
      throw new Error(url)
    }))
    render(<DictionaryScreen />)
    const notice = 'この辞書を使うプロジェクトがまだありません。「使うプロジェクトを選ぶ…」で選ぶと、読みが変わるセリフがここに出ます'
    expect(await screen.findByText(notice)).toBeTruthy()
    const table = await screen.findByRole('table')
    const first = await within(table).findByRole('row', { name: /赤い花/ })
    const firstButton = within(first).getByRole('button', { name: '赤い花' })
    fireEvent.click(within(first).getByRole('cell', { name: entry.reading }))
    expect(firstButton.getAttribute('aria-pressed')).toBe('true')
    await waitFor(() => expect(calls).toHaveLength(1))
    const second = within(table).getByRole('row', { name: /雨/ })
    fireEvent.click(within(second).getByRole('button', { name: /並べ替え/ }))
    fireEvent.click(screen.getByRole('checkbox', { name: '有効' }))
    expect(firstButton.getAttribute('aria-pressed')).toBe('true')
    expect(within(second).getByRole('button', { name: '雨' }).getAttribute('aria-pressed')).toBe('false')
    await waitFor(() => expect(first.classList.contains('dict-disabled')).toBe(true))
    expect(calls).toHaveLength(1)

    fireEvent.click(screen.getByRole('button', { name: '使うプロジェクトを選ぶ…' }))
    const dialog = screen.getByRole('dialog')
    fireEvent.click(within(dialog).getByRole('checkbox', { name: '公園' }))
    fireEvent.click(within(dialog).getByRole('button', { name: '保存' }))
    expect(await screen.findByText('赤い花が咲く')).toBeTruthy()
    expect(screen.queryByText(notice)).toBeNull()
    expect(calls).toEqual(Array(2).fill('/api/v1/dictionaries/common/impact?entry_id=e1'))
  })

  it('remembers the viewed dictionary and selects the next or previous one after deletion (Q-12)', async () => {
    const last = { ...catalog.dictionaries[0], id: 'last', name: '地名' }
    let rows = [...catalog.dictionaries, last]
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/dictionaries')) return Response.json({ ...catalog, dictionaries: rows })
      if (init?.method === 'DELETE') {
        rows = rows.filter((item) => !url.endsWith(`/${item.id}`))
        return Response.json(null)
      }
      if (url.endsWith('/settings')) return Response.json({})
      if (url.includes('/trials?')) return Response.json({ trials: [], jobs: [] })
      return Response.json([])
    }))
    const view = render(<DictionaryScreen />)
    fireEvent.click(await screen.findByRole('button', { name: '道具' }))
    view.unmount()
    render(<DictionaryScreen />)
    expect((await screen.findByRole('button', { name: '道具' })).getAttribute('aria-pressed')).toBe('true')

    async function removeCurrent(next: string) {
      fireEvent.click(screen.getByRole('menuitem', { name: '削除する' }))
      fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: '削除する' }))
      await waitFor(() => expect(screen.getByRole('button', { name: next }).getAttribute('aria-pressed')).toBe('true'))
    }
    await removeCurrent('地名')
    await removeCurrent('植物')
  })

  it('opens the first common dictionary on a first visit and keeps the last one across restarts (Q-11b)', async () => {
    const speakerFirst = { id: 'akari', name: 'あかり', kind: 'character' as const, owner_id: 's1', project_ids: [], use_for_new_projects: false, entry_count: 0 }
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.endsWith('/dictionaries')) return Response.json({ ...catalog, dictionaries: [speakerFirst, ...catalog.dictionaries] })
      if (url.endsWith('/settings')) return Response.json({})
      if (url.includes('/trials?')) return Response.json({ trials: [], jobs: [] })
      return Response.json([])
    }))
    const view = render(<DictionaryScreen />)
    expect((await screen.findByRole('button', { name: '植物' })).getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: '道具' }))
    await waitFor(() => expect(localStorage.getItem('dict.last')).toBe('other'))
    view.unmount()
    render(<DictionaryScreen />)
    expect((await screen.findByRole('button', { name: '道具' })).getAttribute('aria-pressed')).toBe('true')
  })

  it('opens and closes the three lists, finds dictionaries by name, and shows word counts and speaker groups (S-2)', async () => {
    localStorage.clear()
    const own = (id: string, kind: 'character' | 'project', name: string, entry_count: number, speaker_group_id: string | null = null) =>
      ({ id, kind, name, owner_id: id, project_ids: [], use_for_new_projects: false, entry_count, speaker_group_id })
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.endsWith('/dictionaries')) return Response.json({
        ...catalog,
        dictionaries: [
          { ...catalog.dictionaries[0], entry_count: 3 }, catalog.dictionaries[1],
          own('akari', 'character', 'あかり', 2, 'g1'), own('uki', 'character', 'うき', 0), own('park', 'project', '公園', 1),
        ],
        speaker_groups: [{ id: 'g1', name: 'メイン' }],
      })
      if (url.endsWith('/settings')) return Response.json({})
      if (url.includes('/trials?')) return Response.json({ trials: [], jobs: [] })
      return Response.json([])
    }))
    // A section's head shows its count only while it is closed.
    const head = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}`), expanded: undefined })
    render(<DictionaryScreen />)
    expect(await screen.findByRole('button', { name: '植物' })).toBeTruthy()
    expect(head('共通辞書').textContent).toBe('共通辞書')
    expect(head('プロジェクトの辞書').getAttribute('aria-expanded')).toBe('true')
    // Word counts: read out as a description, and an empty dictionary looks lighter.
    expect(screen.getByRole('button', { name: '植物' }).getAttribute('aria-description')).toBe('言葉 3 件')
    expect(screen.getByRole('button', { name: 'うき' }).classList.contains('no-words')).toBe(true)
    // Speakers' dictionaries under their speaker group, then 「話者グループなし」.
    expect([...document.querySelectorAll('.dict-subgroup h4')].map((heading) => heading.textContent)).toEqual(['メイン', '話者グループなし'])
    // Closing a list hides it and is remembered.
    fireEvent.click(head('話者の辞書'))
    expect(head('話者の辞書').textContent).toBe('話者の辞書（2）')
    expect(screen.queryByRole('button', { name: 'あかり' })).toBeNull()
    expect(JSON.parse(localStorage.getItem('dict.sections') ?? '{}')).toEqual({ character: false })
    // A search covers all three lists, opens the ones it finds something in and hides the others.
    fireEvent.change(screen.getByRole('searchbox', { name: '辞書を探す' }), { target: { value: 'う' } })
    expect(screen.getByRole('button', { name: 'うき' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /^共通辞書/ })).toBeNull()
    fireEvent.change(screen.getByRole('searchbox', { name: '辞書を探す' }), { target: { value: 'ない名前' } })
    expect(screen.getByText('当てはまる辞書はありません')).toBeTruthy()
  })

  it('moves an entry dragged onto another dictionary after showing what changes, or copies it from the editor (S-8)', async () => {
    const calls: { url: string; body: Record<string, unknown> }[] = []
    let conflict = false
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/dictionaries')) return Response.json(catalog)
      if (url.endsWith('/transfer')) {
        const body = JSON.parse(String(init?.body))
        calls.push({ url, body })
        const count = body.mode === 'move' ? 2 : 0
        return Response.json({ conflict, impact: { count, projects: [] }, id: body.apply ? 'new' : null })
      }
      if (url.endsWith('/common/entries')) return Response.json([entry])
      if (url.endsWith('/entries')) return Response.json([])
      if (url.endsWith('/settings')) return Response.json({})
      if (url.includes('/trials?')) return Response.json({ trials: [], jobs: [] })
      return Response.json(null, { status: 404 })
    }))
    render(<DictionaryScreen />)
    const table = await screen.findByRole('table')
    await within(table).findByRole('button', { name: '赤い花' })
    const dataTransfer = { setData: vi.fn(), effectAllowed: '', dropEffect: '' }
    // A closed list opens when the dragged entry stays over its head, even as the pointer moves onto the button inside (Q-11d).
    const head = [...document.querySelectorAll<HTMLButtonElement>('.side-section-toggle')].find((button) => button.textContent?.startsWith('共通辞書'))!
    fireEvent.click(head)
    expect(head.getAttribute('aria-expanded')).toBe('false')
    fireEvent.dragStart(table.querySelector('.dict-grip')!, { dataTransfer })
    vi.useFakeTimers()
    fireEvent.dragEnter(head.parentElement!, { dataTransfer })
    fireEvent.dragEnter(head, { dataTransfer })
    fireEvent.dragLeave(head.parentElement!, { dataTransfer })
    act(() => { vi.advanceTimersByTime(700) })
    vi.useRealTimers()
    expect(head.getAttribute('aria-expanded')).toBe('true')
    const target = screen.getByRole('button', { name: '道具' }).closest('li')!
    fireEvent.dragOver(target, { dataTransfer })
    expect(target.hasAttribute('data-entry-target')).toBe(true)
    fireEvent.drop(target, { dataTransfer })
    const dialog = await screen.findByRole('dialog', { name: '言葉を別の辞書へ移す・コピーする' })
    expect(within(dialog).getByText('移す先：「道具」')).toBeTruthy()
    expect(await within(dialog).findByText('移すと、読み方が変わるセリフ：2 件')).toBeTruthy()
    expect(within(dialog).getByText('コピーすると、読み方が変わるセリフ：0 件')).toBeTruthy()
    expect(calls.map((call) => call.body)).toEqual([{ target_id: 'other', mode: 'move' }, { target_id: 'other', mode: 'copy' }])
    fireEvent.click(within(dialog).getByRole('button', { name: '移す' }))
    await waitFor(() => expect(calls.at(-1)?.body).toEqual({ target_id: 'other', mode: 'move', overwrite: false, apply: true }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    // From the editor, with the same word in the target: overwriting must be chosen first.
    conflict = true
    fireEvent.click(await within(await screen.findByRole('table')).findByRole('button', { name: '赤い花' }))
    fireEvent.click(await screen.findByRole('button', { name: '別の辞書へ移す・コピーする…' }))
    const chooser = await screen.findByRole('dialog', { name: '言葉を別の辞書へ移す・コピーする' })
    fireEvent.change(within(chooser).getByRole('combobox', { name: '移す先の辞書' }), { target: { value: 'other' } })
    expect(await within(chooser).findByText('「道具」には、同じ言葉「赤い花」がすでにあります。')).toBeTruthy()
    const copy = within(chooser).getByRole<HTMLButtonElement>('button', { name: 'コピーする' })
    expect(copy.disabled).toBe(true)
    fireEvent.click(within(chooser).getByRole('checkbox', { name: '「道具」の「赤い花」を、この項目の内容で上書きする' }))
    fireEvent.click(copy)
    await waitFor(() => expect(calls.at(-1)?.body).toEqual({ target_id: 'other', mode: 'copy', overwrite: true, apply: true }))
  })

  it('seeds the original line, highlights the preview, and requests a single try-read (R-1, R-2, R-3, R-4, R-5)', async () => {
    const request = vi.fn()
    const rows = [entry, { ...entry, id: 'e2', surface: '雨' }]
    const speaker = {
      id: 'uki', display_name: 'うき', slug: 'uki', voice_mode: 'reference',
      ref_sets: ['通常', 'ささやき'], default_ref_set: '通常', image_url: null,
    }
    const trial = {
      id: 'trial-1', kind: 'try_read', dictionary_id: 'common', character_id: speaker.id,
      input: { speaker: speaker.display_name }, sent_text: '😀あかいはな', duration: 1,
    }
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/dictionaries')) return Response.json(catalog)
      if (url.endsWith('/entries')) return Response.json(rows)
      if (url.includes('/impact?')) return Response.json({
        ...impact, projects: [{ ...impact.projects[0], lines: [{ ...impact.projects[0].lines[0], text: '😀赤い花' }] }],
      })
      if (url.endsWith('/common/apply-text')) {
        const text = JSON.parse(String(init?.body)).text
        return Response.json(text === '😀赤い花' ? { text: '😀あかいはな', spans: [[1, 6]] } : { text, spans: [] })
      }
      if (url.endsWith('/characters')) return Response.json([speaker])
      if (url.endsWith('/settings')) return Response.json({ generation_location: 'colab' })
      if (url.endsWith('/trials') && init?.method === 'POST') {
        request(JSON.parse(String(init.body)))
        return Response.json({ job_id: 'job' })
      }
      if (url.includes('/trials?')) return Response.json({
        trials: url.includes('dictionary_id=common') && request.mock.calls.length ? [trial] : [], jobs: [],
      })
      if (url.endsWith('/other/apply-text')) return Response.json({ text: '', spans: [] })
      throw new Error(url)
    }))
    render(<DictionaryScreen />)
    fireEvent.click(await screen.findByRole('button', { name: '植物' }))
    fireEvent.click(await screen.findByRole('button', { name: '赤い花' }))
    const text = screen.getByLabelText<HTMLTextAreaElement>('試す文')
    await waitFor(() => expect(text.value).toBe('😀赤い花'))
    expect((await screen.findByText('あかいはな', { selector: 'mark' })).parentElement?.textContent).toBe('😀あかいはな')
    expect(await screen.findByText(/Google Colab で生成します/)).toBeTruthy()
    const voice = screen.getByLabelText<HTMLSelectElement>('声')
    const whisper = within(voice).getByRole<HTMLOptionElement>('option', { name: 'うき（ささやき）' })
    fireEvent.change(voice, { target: { value: whisper.value } })
    fireEvent.change(text, { target: { value: '自分の文' } })
    fireEvent.click(screen.getByRole('button', { name: '雨' }))
    expect(text.value).toBe('自分の文')
    fireEvent.click(screen.getByRole('button', { name: '試し読みする' }))
    expect(await screen.findByText('試し読み 1（うき）')).toBeTruthy()
    expect(request).toHaveBeenCalledExactlyOnceWith({
      kind: 'try_read', dictionary_id: 'common', count: 1, text: '自分の文',
      character_id: 'uki', speaker: 'うき', ref_set_name: 'ささやき',
    })
    fireEvent.click(screen.getByRole('button', { name: '道具' }))
    await waitFor(() => expect(screen.queryByText('試し読み 1（うき）')).toBeNull())
    expect((await screen.findByLabelText<HTMLSelectElement>('声')).value).toBe(whisper.value)
  })
})
