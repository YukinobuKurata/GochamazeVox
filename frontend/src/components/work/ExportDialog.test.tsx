
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { SourceInfo } from '../../api/work'
import type { AudioExportRequest } from '../../api/exports'
import { ExportDialog } from './ExportDialog'

const work = vi.hoisted(() => ({
  projectId: 'project', project: { name: '作品' }, lines: [],
  selected: new Set(['line-1', 'line-3']), showToast: vi.fn(),
}))

vi.mock('../../state/WorkProvider', () => ({ useWork: () => work }))

const source: SourceInfo = {
  kind: 'csv', locator: 'script.csv', tab_name: '', display_name: '台本',
  id_prefix: '', last_imported_at: null, last_written_at: null, can_write: true, write_blocker: null,
}

function fakeApi(missingFolder = false) {
  const requests: { url: string; body: AudioExportRequest }[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    const body = JSON.parse(String(init?.body ?? '{}')) as AudioExportRequest
    requests.push({ url, body })
    if (url.endsWith('/files/choose')) return Response.json({ path: 'C:\\chosen' })
    if (url.endsWith('/preview')) {
      if (missingFolder && body.folder === undefined) {
        return Response.json({ error: { code: 'export_path_invalid', params: { path: 'missing' } } }, { status: 400 })
      }
      const preferences = {
        folder: body.folder ?? 'C:\\saved',
        ...(body.audio_format ? { audio_format: body.audio_format } : {}),
        combined_srt: body.combined_srt ?? false, combined_wav: body.combined_wav ?? true,
        gap_sec: body.gap_sec ?? 1.5, speaker_names: body.speaker_names ?? true, per_line_srt: body.per_line_srt ?? false,
      }
      const ext = body.audio_format === 'mp3' ? 'mp3' : 'wav'
      return Response.json({
        folder: preferences.folder + '\\作品_20261211_120000',
        preferences, examples: [`0001_take007.${ext}`],
        estimated_bytes: 10240, audio_count: 1, stale_count: 1, unadopted_count: body.scope === 'all' ? 2 : 1,
      })
    }
    if (url.endsWith('/exports/audio')) return Response.json({ audio_count: 1, folder: 'C:\\chosen\\作品_20261211_120000' })
    return new Response(null, { status: 404 })
  }))
  return requests
}

afterEach(() => {
  vi.unstubAllGlobals()
  work.showToast.mockClear()
})

describe('audio export dialog', () => {
  it('lets the user reset a missing saved folder without submitting an export', async () => {
    const calls = fakeApi(true)
    render(<ExportDialog open source={source} onClose={vi.fn()} onSaved={vi.fn()} onWriteback={vi.fn()} />)
    fireEvent.click(screen.getByRole('radio', { name: /採用した音声/ }))
    await screen.findByText(/書き出す場所を確認してください/)
    const reset = screen.getByRole('button', { name: '初期設定に戻す' })
    expect(reset).toHaveProperty('disabled', false)
    fireEvent.click(reset)
    await waitFor(() => expect(calls.some(c => c.url.endsWith('/preview') && c.body.folder === '')).toBe(true))
    await waitFor(() => expect(reset).toHaveProperty('disabled', true))
    expect(calls.some(c => c.url.endsWith('/exports/audio'))).toBe(false)
  })

  it('shows project preferences and warnings, exports the selected lines and opens writeback confirmation', async () => {
    const calls = fakeApi()
    const onClose = vi.fn()
    const onWriteback = vi.fn()
    render(<ExportDialog open source={source} onClose={onClose} onSaved={vi.fn()} onWriteback={onWriteback} />)
    expect(screen.getByRole('radio', { name: /台本の CSV/ })).toHaveProperty('checked', true)
    fireEvent.click(screen.getByRole('radio', { name: /採用した音声/ }))
    expect(await screen.findByText('採用していないセリフが 2 件あります')).toBeTruthy()
    expect(screen.getByText('作り直しの印が付いた採用テイクが 1 件あります')).toBeTruthy()
    expect(screen.getByText('0001_take007.wav')).toBeTruthy()
    expect(screen.getByLabelText('セリフの間（秒）')).toHaveProperty('value', '1.5')
    expect(screen.getByLabelText('字幕（SRT）も書き出す（つないだ音声に合わせた時刻）', { exact: true })).toHaveProperty('checked', false)
    expect(screen.getByLabelText(/話者の名前を入れる/)).toHaveProperty('checked', true)

    fireEvent.click(screen.getByRole('radio', { name: '選択したセリフ（2 件）' }))
    expect(await screen.findByText('採用していないセリフが 1 件あります')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '変更する…' }))
    expect(await screen.findByText(/C:\\chosen/)).toBeTruthy()
    expect(screen.getByRole('button', { name: '初期設定に戻す' })).toBeTruthy()
    fireEvent.click(screen.getByLabelText('セリフごとの字幕（SRT）も書き出す'))
    fireEvent.change(screen.getByLabelText('セリフの間（秒）'), { target: { value: '0.25' } })
    fireEvent.click(screen.getByLabelText('書き出した後、元の台本にも反映する'))
    const submit = screen.getByRole<HTMLButtonElement>('button', { name: '書き出す' })
    await waitFor(() => expect(submit.disabled).toBe(false))
    fireEvent.click(submit)
    // The result says where it went, offers to open the folder, and writes back only when asked (Q-12 R-8).
    expect(await screen.findByText(/件を書き出しました/)).toBeTruthy()
    expect(screen.getByRole('button', { name: 'フォルダを開く' })).toBeTruthy()
    expect(onWriteback).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: '元の台本に反映する…' }))
    expect(onWriteback).toHaveBeenCalledTimes(1)
    expect(onClose).not.toHaveBeenCalled()
    expect(calls.at(-1)).toEqual({
      url: '/api/v1/projects/project/exports/audio',
      body: { scope: 'selected', line_ids: ['line-1', 'line-3'], folder: 'C:\\chosen', per_line_srt: true, gap_sec: 0.25 },
    })
  })

  it('keeps the estimate on screen while it is worked out again, and opens the chooser at the current folder (Q-12b)', async () => {
    const calls = fakeApi()
    render(<ExportDialog open source={source} onClose={vi.fn()} onSaved={vi.fn()} onWriteback={vi.fn()} />)
    fireEvent.click(screen.getByRole('radio', { name: /採用した音声/ }))
    expect(await screen.findByText('音声 1 件、約 10 KB')).toBeTruthy()
    // Pressing a checkbox must not take the estimate away: the window used to shrink and grow again.
    fireEvent.click(screen.getByLabelText('セリフごとの字幕（SRT）も書き出す'))
    expect(screen.getByText('音声 1 件、約 10 KB')).toBeTruthy()
    expect(screen.queryByText('書き出しの見込みを調べています…')).toBeNull()
    expect(screen.getByRole<HTMLButtonElement>('button', { name: '書き出す' }).disabled).toBe(false)

    fireEvent.click(screen.getByRole('button', { name: '変更する…' }))
    await waitFor(() => expect(calls.some((call) => call.url.endsWith('/files/choose'))).toBe(true))
    const chooser = calls.find((call) => call.url.endsWith('/files/choose'))
    expect(chooser?.body).toMatchObject({ kind: 'folder', start: 'C:\\saved\\作品_20261211_120000' })
  })

  it('explains why writeback and an invalid gap cannot be submitted', async () => {
    fakeApi()
    render(<ExportDialog open source={null} onClose={vi.fn()} onSaved={vi.fn()} onWriteback={vi.fn()} />)
    fireEvent.click(screen.getByRole('radio', { name: /採用した音声/ }))
    await screen.findByText('0001_take007.wav')
    expect(screen.getByLabelText('書き出した後、元の台本にも反映する')).toHaveProperty('disabled', true)
    expect(screen.getByText('元の台本をつなぐと反映できます')).toBeTruthy()
    fireEvent.change(screen.getByLabelText('セリフの間（秒）'), { target: { value: '-1' } })
    expect(screen.getByRole('button', { name: '書き出す' })).toHaveProperty('disabled', true)
    expect(screen.getByText('セリフの間は 0 秒以上で入力してください')).toBeTruthy()
  })

  it('sends audio_format mp3 to preview and export and switches the combined audio label (D-54)', async () => {
    const calls = fakeApi()
    render(<ExportDialog open source={source} onClose={vi.fn()} onSaved={vi.fn()} onWriteback={vi.fn()} />)
    fireEvent.click(screen.getByRole('radio', { name: /採用した音声/ }))
    await screen.findByText('0001_take007.wav')

    expect(screen.getByRole('radio', { name: 'WAV（非圧縮）' })).toHaveProperty('checked', true)
    expect(screen.getByText(/つないだ音声（WAV）も書き出す/)).toBeTruthy()

    fireEvent.click(screen.getByRole('radio', { name: 'MP3（省容量）' }))
    expect(await screen.findByText('0001_take007.mp3')).toBeTruthy()
    expect(screen.getByText(/つないだ音声（MP3）も書き出す/)).toBeTruthy()
    expect(calls.some((c) => c.url.endsWith('/preview') && c.body.audio_format === 'mp3')).toBe(true)

    const submit = screen.getByRole<HTMLButtonElement>('button', { name: '書き出す' })
    await waitFor(() => expect(submit.disabled).toBe(false))
    fireEvent.click(submit)
    expect(await screen.findByText(/件を書き出しました/)).toBeTruthy()
    expect(calls.at(-1)).toEqual({
      url: '/api/v1/projects/project/exports/audio',
      body: { scope: 'all', audio_format: 'mp3' },
    })
  })
})
