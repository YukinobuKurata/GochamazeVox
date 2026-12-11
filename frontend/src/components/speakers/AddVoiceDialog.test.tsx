import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AddVoiceDialog } from './AddVoiceDialog'

const speaker = (id: string, name: string, voice_mode: string) => ({
  id, slug: id, display_name: name, image_url: null, voice_mode, voice_caption: '', default_style_caption: '', default_speed: null,
  seed_mode: 'random', fixed_seed: null, cfg: {}, si_name: null, lora_name: null,
  ref_sets: [{ id: `${id}-g1`, name: '通常', is_default: true, clips: [] }, { id: `${id}-g2`, name: '明るい', is_default: false, clips: [] }],
})

afterEach(() => vi.unstubAllGlobals())

function mock() {
  const calls: string[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const method = init?.method ?? 'GET'
    calls.push(`${method} ${url}${init?.body ? ` ${String(init.body)}` : ''}`)
    if (url === '/api/v1/characters') return Response.json([
      { id: 'akari', display_name: 'あかり', slug: 'akari', image_url: null, voice_mode: 'reference', ref_sets: [], default_ref_set: '通常' },
      { id: 'uki', display_name: 'うき', slug: 'uki', image_url: null, voice_mode: 'voice_caption', ref_sets: [], default_ref_set: '通常' },
    ])
    if (url.endsWith('/speaker-groups')) return Response.json([])
    if (url.endsWith('/add-voice')) return Response.json({ ...speaker('uki', 'うき', 'reference') })
    const id = url.split('/').pop()!
    return Response.json(id === 'akari' ? speaker('akari', 'あかり', 'reference') : speaker('uki', 'うき', 'voice_caption'))
  }))
  return calls
}

const select = (name: string) => screen.getByRole<HTMLSelectElement>('combobox', { name })

describe('この声を、参照音声グループに追加する (stage 5b V-2)', () => {
  it('starts with the tried speaker and its default group, and adds a trial to an existing group', async () => {
    const calls = mock()
    render(<AddVoiceDialog source={{ trial_id: 't1' }} speakerId="akari" onClose={() => {}} />)
    await waitFor(() => expect(select('参照音声グループ').value).toBe('akari-g1'))
    expect(select('話者').value).toBe('akari')
    expect(screen.queryByRole('checkbox')).toBeNull() // already uses reference audio
    fireEvent.change(select('参照音声グループ'), { target: { value: 'akari-g2' } })
    fireEvent.click(screen.getByRole('button', { name: '追加する' }))
    await waitFor(() => expect(calls).toContain('POST /api/v1/characters/akari/ref-sets/add-voice {"trial_id":"t1","group_id":"akari-g2","use_reference":false}'))
    expect(await screen.findByText(/参照音声グループ「明るい」に追加しました/)).toBeTruthy()
    expect(screen.getByRole('button', { name: '閉じる' })).toBeTruthy()
  })

  it('picks the line speaker by name for a take, makes a new group and can switch the voice source', async () => {
    const calls = mock()
    render(<AddVoiceDialog source={{ take_id: 'k1' }} speakerName=" うき " onClose={() => {}} />)
    await waitFor(() => expect(select('参照音声グループ').value).toBe('uki-g1'))
    const switchBox = screen.getByRole<HTMLInputElement>('checkbox', { name: '声の決め方を「参照音声」に切り替える' })
    expect(switchBox.checked).toBe(false)
    fireEvent.change(select('参照音声グループ'), { target: { value: '__new__' } })
    expect(screen.getByRole<HTMLButtonElement>('button', { name: '追加する' }).disabled).toBe(true)
    fireEvent.change(screen.getByRole('textbox', { name: '新しい参照音声グループの名前' }), { target: { value: ' 怒り ' } })
    fireEvent.click(switchBox)
    fireEvent.click(screen.getByRole('button', { name: '追加する' }))
    await waitFor(() => expect(calls).toContain('POST /api/v1/characters/uki/ref-sets/add-voice {"take_id":"k1","new_group":"怒り","use_reference":true}'))
  })
})
