import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { DiagnosticsSection } from './DiagnosticsSection'

describe('診断と整理', () => {
  const calls: string[] = []

  beforeEach(() => {
    calls.length = 0
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`)
      if (url.endsWith('/diagnostics/usage')) return Response.json({
        data_dir: '/data', db_bytes: 2048, total_bytes: 4096,
        folders: [{ name: 'projects', bytes: 2048, files: 3 }],
      })
      if (url.endsWith('/diagnostics/integrity')) return Response.json({
        ok: false, missing_takes: 1, missing_take_examples: [{ project: '朝の公園', file: 'gone.wav' }],
        missing_clips: 0, missing_clip_examples: [], broken_adoptions: 0, unknown_files: 2, unknown_bytes: 1024,
      })
      if (url.endsWith('/diagnostics/cache/clear')) return Response.json({ freed_bytes: 1024, removed: 1, kept: 0 })
      throw new Error(url)
    }))
  })

  afterEach(() => vi.unstubAllGlobals())

  it('shows usage, reports integrity without changing files, and asks before cleaning the cache', async () => {
    render(<DiagnosticsSection />)
    expect(await screen.findByText('プロジェクト（テイク）')).toBeTruthy()
    expect(screen.getByText('合計')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: '確認する' }))
    expect(await screen.findByText('ファイルが見つからないテイク：1 件')).toBeTruthy()
    expect(screen.getByText('朝の公園 / gone.wav')).toBeTruthy()
    expect(screen.getByText(/記録にない音声：2 件/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'キャッシュを整理する…' }))
    expect(calls.some((c) => c.includes('cache/clear'))).toBe(false)
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    expect(within(dialog).getByText(/元に戻せません/)).toBeTruthy()
    fireEvent.click(within(dialog).getByRole('button', { name: '削除する' }))
    await waitFor(() => expect(calls).toContain('POST /api/v1/diagnostics/cache/clear'))
    expect(await screen.findByText(/キャッシュを整理しました/)).toBeTruthy()
  })

  it('previews WAV-to-MP3 conversion, updates on condition changes, disables when 0 takes match, and refreshes usage after conversion (D-54)', async () => {
    const previewBodies: Record<string, unknown>[] = []
    let convertBody: Record<string, unknown> | null = null
    let projectsBytes = 10 * 1024 * 1024
    let ffmpegAvailable = true

    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`)
      if (url.endsWith('/diagnostics/usage')) {
        return Response.json({
          data_dir: '/data',
          db_bytes: 1024 * 1024,
          total_bytes: projectsBytes + 1024 * 1024,
          folders: [{ name: 'projects', bytes: projectsBytes, files: 12 }],
        })
      }
      if (url.endsWith('/projects')) {
        return Response.json([
          {
            id: 'proj-1', name: '朝の公園', folder_name: 'p1', project_code: 'p001', description: '',
            last_opened_at: null, source_kind: null, source_name: null,
          },
          {
            id: 'proj-2', name: '夜の駅', folder_name: 'p2', project_code: 'p002', description: '',
            last_opened_at: null, source_kind: null, source_name: null,
          },
        ])
      }
      if (url.endsWith('/diagnostics/convert-mp3/preview')) {
        const body = JSON.parse(String(init?.body ?? '{}')) as {
          project_id?: string | null
          keep_adopted_wav?: boolean
          bitrate_kbps?: number
        }
        previewBodies.push(body)
        if (!ffmpegAvailable) {
          return Response.json({
            ffmpeg_available: false,
            bitrate_kbps: body.bitrate_kbps ?? 192,
            wav_count: 8,
            skipped_adopted_count: 2,
            current_bytes: 8 * 1024 * 1024,
            estimated_mp3_bytes: 1536 * 1024,
            estimated_saved_bytes: 6656 * 1024,
          })
        }
        if (body.project_id === 'proj-2') {
          return Response.json({
            ffmpeg_available: true,
            bitrate_kbps: body.bitrate_kbps ?? 192,
            wav_count: 0,
            skipped_adopted_count: body.keep_adopted_wav ? 2 : 0,
            current_bytes: 0,
            estimated_mp3_bytes: 0,
            estimated_saved_bytes: 0,
          })
        }
        const wavCount = body.keep_adopted_wav ? 8 : 10
        const skipped = body.keep_adopted_wav ? 2 : 0
        const currentBytes = wavCount * 1024 * 1024
        const mp3Bytes = body.bitrate_kbps === 128 ? wavCount * 128 * 1024 : wavCount * 192 * 1024
        return Response.json({
          ffmpeg_available: true,
          bitrate_kbps: body.bitrate_kbps ?? 192,
          wav_count: wavCount,
          skipped_adopted_count: skipped,
          current_bytes: currentBytes,
          estimated_mp3_bytes: mp3Bytes,
          estimated_saved_bytes: currentBytes - mp3Bytes,
        })
      }
      if (url.endsWith('/diagnostics/convert-mp3')) {
        convertBody = JSON.parse(String(init?.body ?? '{}')) as Record<string, unknown>
        projectsBytes = 2 * 1024 * 1024
        return Response.json({
          converted_count: 10,
          skipped_adopted_count: 0,
          before_bytes: 10 * 1024 * 1024,
          after_bytes: 1280 * 1024,
          saved_bytes: 8 * 1024 * 1024,
        })
      }
      throw new Error(url)
    }))

    render(<DiagnosticsSection />)
    expect(await screen.findByText('10 MB')).toBeTruthy()
    expect(screen.getByText('11 MB')).toBeTruthy()

    // When FFmpeg is unavailable, Convert button is disabled with reason
    ffmpegAvailable = false
    fireEvent.click(screen.getByRole('button', { name: 'WAV のテイクを MP3 に変換する…' }))
    let dialog = await screen.findByRole('dialog', { name: 'WAV のテイクを MP3 に変換' })
    expect(await within(dialog).findByText(/FFmpeg が見つかりません/)).toBeTruthy()
    expect(within(dialog).getByRole<HTMLButtonElement>('button', { name: '変換する' }).disabled).toBe(true)
    fireEvent.click(within(dialog).getByRole('button', { name: 'やめる' }))

    // Reopen when FFmpeg is available
    ffmpegAvailable = true
    fireEvent.click(screen.getByRole('button', { name: 'WAV のテイクを MP3 に変換する…' }))
    dialog = await screen.findByRole('dialog', { name: 'WAV のテイクを MP3 に変換' })
    expect(within(dialog).getByRole<HTMLButtonElement>('button', { name: 'やめる' }).autofocus).toBe(true)

    // Initial preview: all projects, 192 kbps, keep adopted WAV = true
    expect(await within(dialog).findByText(/8 本（採用中の 2 本は WAV のまま残します）/)).toBeTruthy()
    expect(within(dialog).getByText('8 MB')).toBeTruthy()
    expect(within(dialog).getByText(/元に戻せません/)).toBeTruthy()
    expect(previewBodies[1]).toEqual({ project_id: null, keep_adopted_wav: true, bitrate_kbps: 192 })

    // Select a project with 0 convertible WAV takes -> disables Convert button
    await waitFor(() => expect(within(dialog).getByRole('option', { name: '夜の駅' })).toBeTruthy())
    fireEvent.change(within(dialog).getByLabelText('対象のプロジェクト'), { target: { value: 'proj-2' } })
    expect(await within(dialog).findByText(/変換できる WAV のテイクはありません/)).toBeTruthy()
    const convertBtn = within(dialog).getByRole<HTMLButtonElement>('button', { name: '変換する' })
    expect(convertBtn.disabled).toBe(true)
    expect(convertBtn.title).toContain('変換できる WAV のテイクはありません')

    // Switch to proj-1, uncheck "採用中のテイクは WAV のまま残す", and choose 128 kbps
    fireEvent.change(within(dialog).getByLabelText('対象のプロジェクト'), { target: { value: 'proj-1' } })
    fireEvent.click(within(dialog).getByLabelText('採用中のテイクは WAV のまま残す'))
    fireEvent.click(within(dialog).getByRole('radio', { name: '128 kbps（より省容量）' }))

    expect(await within(dialog).findByText('10 本')).toBeTruthy()
    await waitFor(() => expect(convertBtn.disabled).toBe(false))

    // Execute conversion -> closes dialog, displays green notice with count & saved size, and refreshes usage
    fireEvent.click(convertBtn)
    await waitFor(() =>
      expect(convertBody).toEqual({ project_id: 'proj-1', keep_adopted_wav: false, bitrate_kbps: 128 }),
    )
    expect(await screen.findByText(/WAV のテイク 10 本を MP3 に変換しました（空いた容量：8 MB）/)).toBeTruthy()
    expect(await screen.findByText('2 MB')).toBeTruthy()
    expect(screen.getByText('3 MB')).toBeTruthy()
  })
})
