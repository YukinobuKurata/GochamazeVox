import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App, formatDocumentTitle } from './App'

const INFO = { app_name: 'GochamazeVox', version: '0.10.0', schema_version: 1, latest_schema_version: 1, python_version: '3.12.0', data_dir: 'X:\\user-data-itts-v5' }

function mockApi(initial = { language: 'ja', color_mode: 'system' }) {
  let settings = { ...initial }
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/settings') && init?.method === 'PATCH') {
      settings = { ...settings, ...JSON.parse(String(init.body)) }
      return Response.json(settings)
    }
    if (url.endsWith('/settings')) return Response.json(settings)
    if (url.endsWith('/app/info')) return Response.json(INFO)
    if (url.endsWith('/projects')) return Response.json([])
    if (url.endsWith('/dictionaries')) return Response.json({ dictionaries: [], projects: [] })
    if (url.endsWith('/generation/status')) return Response.json(null)
    return Response.json({ error: { code: 'not_found', params: {} } }, { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('App shell', () => {
  beforeEach(() => {
    window.location.hash = ''
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('shows the four tabs and the empty project screen', async () => {
    mockApi()
    render(<App />)
    const nav = screen.getByRole('navigation', { name: '主な画面' })
    const links = Array.from(nav.querySelectorAll('a')).map((a) => a.textContent)
    expect(links).toEqual(['プロジェクト', '話者', '辞書', '設定'])
    expect(await screen.findByText('はじめに')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'プロジェクト' }).getAttribute('aria-current')).toBe('page')
  })

  it('switches screens by the URL hash', async () => {
    mockApi()
    render(<App />)
    window.location.hash = '#/dictionary'
    expect(await screen.findByRole('button', { name: '＋ 共通辞書を追加' })).toBeTruthy()
    expect(screen.getByRole('link', { name: '辞書' }).getAttribute('aria-current')).toBe('page')
  })

  it('applies the saved color mode and language, and saves changes', async () => {
    const fetchMock = mockApi({ language: 'ja', color_mode: 'dark' })
    window.location.hash = '#/settings'
    render(<App />)
    await waitFor(() => expect(document.querySelector('meta[name="color-scheme"]')?.getAttribute('content')).toBe('dark'))
    expect(await screen.findByText('GochamazeVox 0.10.0')).toBeTruthy()

    fireEvent.change(screen.getByLabelText('言語'), { target: { value: 'en' } })
    await waitFor(() => expect(document.documentElement.lang).toBe('en'))
    expect(screen.getByRole('heading', { name: 'Settings' })).toBeTruthy()
    const patch = fetchMock.mock.calls.find(([, init]) => init?.method === 'PATCH')
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ language: 'en' })

    fireEvent.change(screen.getByLabelText('Color mode'), { target: { value: 'system' } })
    await waitFor(() => expect(document.querySelector('meta[name="color-scheme"]')?.getAttribute('content')).toBe('light dark'))
  })

  it('shows a translated error when the backend is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Promise.reject(new TypeError('failed'))))
    render(<App />)
    expect((await screen.findByRole('alert')).textContent).toBe('バックエンドにつながりません')
  })

  it('keeps the window title free of port numbers and shows the app address in settings (P-11)', async () => {
    expect(formatDocumentTitle('', 'ja')).toBe('GochamazeVox')
    expect(formatDocumentTitle('8766', 'ja')).toBe('GochamazeVox')
    expect(formatDocumentTitle('8767', 'ja')).toBe('GochamazeVox')
    expect(formatDocumentTitle('8767', 'en')).toBe('GochamazeVox')

    mockApi()
    window.location.hash = '#/settings'
    render(<App />)
    await waitFor(() => expect(document.title).toBe('GochamazeVox'))
    expect(await screen.findByText('このアプリのアドレス')).toBeTruthy()
    expect(screen.getByText(window.location.origin)).toBeTruthy()
  })

  it('opens external https links via the default browser API and falls back to window.open on error (P-14)', async () => {
    let failOpen = false
    const openCalls: string[] = []
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/system/open-url') && init?.method === 'POST') {
        const body = JSON.parse(String(init.body)) as { url: string }
        openCalls.push(body.url)
        if (failOpen) return Response.json({ error: { code: 'internal_error', params: {} } }, { status: 500 })
        return Response.json({ opened: true })
      }
      if (url.endsWith('/settings')) return Response.json({ language: 'ja', color_mode: 'system' })
      if (url.endsWith('/projects')) return Response.json([])
      if (url.endsWith('/generation/status')) return Response.json(null)
      if (url.endsWith('/google/status')) return Response.json({ has_client_secret: false, signed_in: false, can_write: false, sign_in: 'idle', error: null, writeback_enabled: true })
      return Response.json({})
    })
    const winOpen = vi.spyOn(window, 'open').mockImplementation(() => null)
    vi.stubGlobal('fetch', fetchMock)
    try {
      render(<App />)
      fireEvent.click(await screen.findByRole('button', { name: '＋ 新しいプロジェクト…' }))
      fireEvent.click(await screen.findByRole('button', { name: '？ 作り方' }))
      const link = await screen.findByRole('link', { name: 'Google の公式の説明ページを開く' }) as HTMLAnchorElement
      fireEvent.click(link)
      await waitFor(() => expect(openCalls).toEqual([link.href]))
      expect(winOpen).not.toHaveBeenCalled()

      failOpen = true
      fireEvent.click(link)
      await waitFor(() => expect(winOpen).toHaveBeenCalledWith(link.href, '_blank', 'noopener,noreferrer'))
    } finally {
      winOpen.mockRestore()
    }
  })

  it('saves the window size once after the user stops resizing (P-12)', async () => {
    const fetchMock = mockApi()
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      render(<App />)
      await screen.findByText('はじめに')
      Object.defineProperty(window, 'outerWidth', { configurable: true, value: 1500 })
      Object.defineProperty(window, 'outerHeight', { configurable: true, value: 880 })
      window.dispatchEvent(new Event('resize'))
      window.dispatchEvent(new Event('resize'))
      await vi.advanceTimersByTimeAsync(1000)
      const saves = fetchMock.mock.calls.filter(([url, init]) => String(url).endsWith('/system/app-window') && init?.method === 'PUT')
      expect(saves).toHaveLength(1)
      expect(JSON.parse(String(saves[0][1]?.body))).toMatchObject({ width: 1500, height: 880 })
    } finally {
      vi.useRealTimers()
    }
  })

  it('opens the copy-only tag cheat sheet from the Help menu in the top bar (H-5)', async () => {
    const openCalls: string[] = []
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (url.endsWith('/system/open-url') && init?.method === 'POST') {
        openCalls.push((JSON.parse(String(init.body)) as { url: string }).url)
        return Response.json({ opened: true })
      }
      if (url.endsWith('/settings')) return Response.json({ language: 'ja', color_mode: 'system' })
      if (url.endsWith('/projects')) return Response.json([])
      if (url.endsWith('/generation/status')) return Response.json(null)
      return Response.json({})
    })
    vi.stubGlobal('fetch', fetchMock)
    render(<App />)

    const helpBtn = await screen.findByRole('button', { name: 'ヘルプ' })
    expect(helpBtn.textContent).toContain('ヘルプ')
    fireEvent.click(screen.getByRole('menuitem', { name: 'タグの早見表' }))

    const sheet = document.querySelector('dialog.tag-sheet') as HTMLDialogElement
    expect(sheet).toBeTruthy()
    expect(sheet.querySelector('button')?.textContent).toBe('✕')
    expect(Array.from(sheet.querySelectorAll('button')).some((b) => b.textContent === '差し込む')).toBe(false)
    expect(Array.from(sheet.querySelectorAll('button')).some((b) => b.textContent === 'コピー')).toBe(true)

    const csvLink = Array.from(sheet.querySelectorAll('a'))[0] as HTMLAnchorElement
    fireEvent.click(csvLink)
    await waitFor(() => expect(openCalls).toEqual([csvLink.href]))
  })

  it('remembers LineList vertical scroll position per project across tab and project switches (Q-5)', async () => {
    const makeLines = (prefix: string, count: number) =>
      Array.from({ length: count }, (_, i) => ({
        id: `${prefix}-${i + 1}`, source_id: String(i + 1), order: (i + 1) * 10, generate: true,
        speaker: 'あかり', text: `${prefix} セリフ ${i + 1}`, reading: '', voice_caption: '', ref_set_name: '', style_caption: '',
        speed: null, seed: null, origin: 'source', in_source: true, passthrough: [], cfg_override: {},
        adopted_take_id: null, adopted_take_no: null, duration: null, takes: 0, unrated: 0, rejected: 0, best_rating: null,
        stale: [], unsynced: [], generating: false, voice: { mode: 'reference', error: null, warnings: [] },
        playback: null, failed: false, character: null, dict_enabled: true, dict_on_reading: true,
      }))
    const projects = [
      { id: 'p1', name: '第一話', folder_name: 'p1', folder_path: 'X:\\data\\p1', project_code: 'p001', description: '', last_opened_at: null, source_kind: null, source_name: null },
      { id: 'p2', name: '第二話', folder_name: 'p2', folder_path: 'X:\\data\\p2', project_code: 'p002', description: '', last_opened_at: null, source_kind: null, source_name: null },
    ]
    const linesByProject: Record<string, ReturnType<typeof makeLines>> = {
      p1: makeLines('p1', 40),
      p2: makeLines('p2', 40),
    }
    vi.stubGlobal('fetch', vi.fn(async (url: string) => {
      if (url.endsWith('/settings')) return Response.json({ language: 'ja', color_mode: 'system' })
      if (url.endsWith('/app/info')) return Response.json(INFO)
      if (url.endsWith('/projects')) return Response.json(projects)
      if (url.endsWith('/projects/p1')) return Response.json({ ...projects[0], source: null })
      if (url.endsWith('/projects/p2')) return Response.json({ ...projects[1], source: null })
      if (url.endsWith('/projects/p1/lines')) return Response.json({ lines: linesByProject.p1, model: { kind: 'normal', label: 'v5' } })
      if (url.endsWith('/projects/p2/lines')) return Response.json({ lines: linesByProject.p2, model: { kind: 'normal', label: 'v5' } })
      if (url.endsWith('/characters')) return Response.json([])
      if (url.endsWith('/dictionaries')) return Response.json({ dictionaries: [], projects: [] })
      if (url.endsWith('/generation/status')) return Response.json(null)
      if (url.includes('/takes')) return Response.json([])
      return Response.json({})
    }))

    render(<App />)
    await waitFor(() => expect(document.querySelector('.lrow[data-line-id="p1-1"]')).toBeTruthy())

    const list1 = document.querySelector('.lrows') as HTMLDivElement
    list1.scrollTop = 900
    fireEvent.scroll(list1)

    // Switch to Dictionary tab and back to Projects: scrollTop is restored
    window.location.hash = '#/dictionary'
    await screen.findByRole('button', { name: '＋ 共通辞書を追加' })
    window.location.hash = '#/projects'
    await waitFor(() => expect((document.querySelector('.lrows') as HTMLDivElement | null)?.scrollTop).toBe(900))

    // Switch to Project 2, scroll to a different position, then back to Project 1 and Project 2
    fireEvent.click(screen.getByRole('menuitemradio', { name: /第二話/ }))
    await waitFor(() => expect(document.querySelector('.lrow[data-line-id="p2-1"]')).toBeTruthy())
    const list2 = document.querySelector('.lrows') as HTMLDivElement
    expect(list2.scrollTop).toBe(0)
    list2.scrollTop = 420
    fireEvent.scroll(list2)

    fireEvent.click(screen.getByRole('menuitemradio', { name: /第一話/ }))
    await waitFor(() => expect((document.querySelector('.lrows') as HTMLDivElement).scrollTop).toBe(900))

    fireEvent.click(screen.getByRole('menuitemradio', { name: /第二話/ }))
    await waitFor(() => expect((document.querySelector('.lrows') as HTMLDivElement).scrollTop).toBe(420))
  })
})
