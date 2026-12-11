import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import type { Catalog, DictionaryKind } from '../../api/dictionaries'
import type { Line } from '../../api/work'
import { RereadDialog } from '../work/RereadDialog'

vi.mock('../../state/WorkProvider', () => ({
  useWork: () => ({ projectId: 'p', takeCount: 5 }),
}))

const dictionary = (id: string, kind: DictionaryKind, name: string, owner_id: string | null, project_ids: string[] = []) =>
  ({ id, kind, name, owner_id, project_ids, use_for_new_projects: false, entry_count: 0 })
const catalog: Catalog = {
  projects: [],
  dictionaries: [
    dictionary('project', 'project', '公園', 'p'),
    dictionary('speaker', 'character', 'うき', 'uki'),
    dictionary('common', 'common', '植物', null, ['p']),
    dictionary('other-project', 'project', '別の台本', 'q'),
    dictionary('other-speaker', 'character', '別の話者', 'other'),
    dictionary('other-common', 'common', '別の共通辞書', null, ['q']),
  ],
}
const reading = '今日は｜赤い花《レッドフラワー》が咲く'
const ruby = '｜赤い花《レッドフラワー》'

function openDialog(registered = true) {
  const line = {
    id: 'l', source_id: '1', speaker: 'うき', text: 'セリフ', reading, generate: true,
    character: registered ? { slug: 'uki' } : null,
  } as Line
  render(<RereadDialog open line={line} take={null} onClose={vi.fn()} />)
  const reread = screen.getByRole('dialog', { name: '読みを直して作り直す' })
  const textarea = within(reread).getByLabelText<HTMLTextAreaElement>('読み上げ')
  const button = within(reread).getByRole<HTMLButtonElement>('button', { name: '選んだ語を辞書に登録' })
  expect(button.disabled).toBe(true)
  textarea.focus()
  textarea.setSelectionRange(3, 3 + ruby.length)
  fireEvent.select(textarea)
  expect(button.disabled).toBe(false)
  fireEvent.click(button)
  return { reread, textarea, button }
}

afterEach(() => vi.unstubAllGlobals())

it.each(['project', 'speaker', 'common'])('splits selected ruby and adds it to the %s dictionary (R-6)', async (destination) => {
  const add = vi.fn()
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/dictionaries')) return Response.json(catalog)
    if (url.endsWith('/characters')) return Response.json([{ id: 'uki', slug: 'uki' }])
    if (init?.method === 'POST') {
      add(url, JSON.parse(String(init.body)))
      return Response.json({ id: 'e' })
    }
    throw new Error(url)
  }))
  const { reread, textarea, button } = openDialog()
  const dialog = screen.getByRole('dialog', { name: '選んだ語を辞書に登録' })
  const form = within(dialog)
  expect(form.getByLabelText<HTMLInputElement>('言葉').value).toBe('赤い花')
  expect(form.getByLabelText<HTMLInputElement>('読み方').value).toBe('レッドフラワー')
  const choices = form.getByLabelText<HTMLSelectElement>('登録先')
  await waitFor(() => expect(Array.from(choices.options, (option) => option.value)).toEqual(['project', 'speaker', 'common', 'other-common']))
  fireEvent.change(choices, { target: { value: destination } })
  fireEvent.change(form.getByLabelText('一致の仕方'), { target: { value: 'case_insensitive' } })
  fireEvent.click(form.getByRole('button', { name: '項目を追加する' }))
  await waitFor(() => expect(document.activeElement).toBe(button))
  expect(screen.queryByRole('dialog', { name: '選んだ語を辞書に登録' })).toBeNull()
  expect(reread.hasAttribute('open')).toBe(true)
  expect(textarea.value).toBe(reading)
  expect(add).toHaveBeenCalledExactlyOnceWith(`/api/v1/dictionaries/${destination}/entries`, {
    surface: '赤い花', reading: 'レッドフラワー', match_mode: 'case_insensitive', enabled: true, memo: '',
  })
})

it('omits the speaker dictionary for an unregistered speaker and shows the existing duplicate error (R-6)', async () => {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    if (url.endsWith('/dictionaries')) return Response.json(catalog)
    if (url.endsWith('/project/entries')) return Response.json({ error: { code: 'dictionary_duplicate' } }, { status: 409 })
    throw new Error(url)
  }))
  const { textarea } = openDialog(false)
  const form = within(screen.getByRole('dialog', { name: '選んだ語を辞書に登録' }))
  const choices = form.getByLabelText<HTMLSelectElement>('登録先')
  // Q-11b: every common dictionary is offered; the one this project does not use is marked, with a note when chosen.
  await waitFor(() => expect(Array.from(choices.options, (option) => option.value)).toEqual(['project', 'common', 'other-common']))
  expect(choices.options[2].textContent).toContain('（このプロジェクトでは使っていません）')
  fireEvent.change(choices, { target: { value: 'other-common' } })
  expect(form.getByText('この共通辞書は、このプロジェクトでは使っていません。登録しても、このセリフの読みは変わりません')).toBeTruthy()
  fireEvent.change(choices, { target: { value: 'project' } })
  fireEvent.click(form.getByRole('button', { name: '項目を追加する' }))
  expect((await form.findByRole('alert')).textContent).toBe('この辞書には同じ言葉が登録されています')
  expect(textarea.value).toBe(reading)
})
