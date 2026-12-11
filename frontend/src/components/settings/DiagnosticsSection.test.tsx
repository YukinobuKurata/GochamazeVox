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
})
