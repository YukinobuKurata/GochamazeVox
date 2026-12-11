import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { AppInfo, EnvCheckResult, Settings } from '../api/settings'
import type { GoogleStatus } from '../api/work'
import { DEFAULT_TAKE_TEMPLATE } from '../components/settings/FileNameSection'
import { buildExportPayload, planSettingsImport } from '../components/settings/SettingsTransfer'
import { I18nProvider } from '../i18n'
import { SettingsScreen } from './SettingsScreen'

const APP_INFO: AppInfo = {
  app_name: 'GochamazeVox',
  version: '0.9.0',
  schema_version: 7,
  latest_schema_version: 7,
  python_version: '3.12.13',
  data_dir: 'X:\\user-data-itts-v5',
}

const ENV_BAD: EnvCheckResult = {
  ok: false,
  verified_commit: '8761685abcdef',
  items: [
    { key: 'itts_v5_dir', ok: true, value: 'X:\\Irodori-TTS-v5', hint: null },
    { key: 'itts_v5_commit', ok: true, value: '8761685abcdef', hint: null },
    { key: 'model_normal', ok: false, value: null, hint: 'setup_model' },
  ],
  worker: null,
}

const GOOGLE_DEFAULT: GoogleStatus = {
  has_client_secret: true,
  signed_in: false,
  can_write: false,
  sign_in: 'idle',
  error: null,
  writeback_enabled: true,
}

function fullSettings(overrides: Partial<Settings> = {}): Settings {
  return {
    language: 'ja',
    color_mode: 'system',
    itts_v5_dir: 'X:\\Irodori-TTS-v5',
    itts_v5_python: '',
    model_kind: 'normal',
    model_normal_path: '',
    model_int8_path: '',
    take_filename_template: DEFAULT_TAKE_TEMPLATE,
    writeback_enabled: true,
    generation_location: 'local',
    colab_consented: true,
    colab_cli_path: '',
    colab_gpu_order: ['A100', 'L4', 'T4'],
    colab_wait_limit_min: 20,
    colab_retry_wait_sec: 60,
    colab_idle_stop_min: 10,
    colab_max_units_per_run: 30,
    notify_enabled: true,
    notify_method: 'both',
    notify_on_stop: true,
    ...overrides,
  }
}

function setupMocks(options: { env?: EnvCheckResult; google?: GoogleStatus; choosePath?: string | null } = {}) {
  let googleState: GoogleStatus = { ...(options.google ?? GOOGLE_DEFAULT) }
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.endsWith('/app/info')) return Response.json(APP_INFO)
    if (url.includes('/env/check')) return Response.json(options.env ?? ENV_BAD)
    if (url.endsWith('/google/status')) return Response.json(googleState)
    if (url.endsWith('/google/sign-in') && init?.method === 'POST') {
      googleState = { ...googleState, signed_in: true, can_write: true, sign_in: 'completed' }
      return Response.json(googleState)
    }
    if (url.endsWith('/google/sign-out') && init?.method === 'POST') {
      googleState = { ...googleState, signed_in: false, can_write: false, sign_in: 'idle' }
      return Response.json(googleState)
    }
    if (url.endsWith('/google/client-secret') && init?.method === 'POST') {
      googleState = { ...googleState, has_client_secret: true }
      return Response.json(googleState)
    }
    if (url.endsWith('/files/choose') && init?.method === 'POST') {
      return Response.json({ path: options.choosePath ?? null })
    }
    return Response.json({}, { status: 404 })
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

function renderSettings(
  initial: Settings = fullSettings(),
  onChangeImpl?: (changes: Partial<Settings>) => Promise<void>,
) {
  const onChange = vi.fn(onChangeImpl ?? (async () => undefined))
  const result = render(
    <I18nProvider locale={initial.language}>
      <SettingsScreen settings={initial} onChange={onChange} />
    </I18nProvider>,
  )
  return { ...result, onChange }
}

describe('SettingsScreen', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('navigates between sections via the left TOC and marks sections with issues (ST-1)', async () => {
    setupMocks({ env: ENV_BAD })
    const scrollIntoView = vi.fn()
    HTMLElement.prototype.scrollIntoView = scrollIntoView

    renderSettings()

    const nav = screen.getByRole('navigation', { name: '設定の目次' })
    const buttons = within(nav).getAllByRole('button')
    expect(buttons).toHaveLength(9)
    expect(buttons[0].getAttribute('aria-current')).toBe('location')

    // Wait for /env/check to show issue indicator on Irodori-TTS section
    await waitFor(() => {
      const engineNav = within(nav).getByRole('button', { name: /Irodori-TTS とモデル/ })
      expect(engineNav.textContent).toContain('●')
    })

    // Click on "生成と Colab" in TOC
    const genBtn = within(nav).getByRole('button', { name: '生成と Colab' })
    fireEvent.click(genBtn)
    expect(genBtn.getAttribute('aria-current')).toBe('location')
    expect(scrollIntoView).toHaveBeenCalled()

    // K-0 placeholders are placed intact
    expect(document.querySelector('#s-backup')).toBeTruthy()
    expect(document.querySelector('#s-diagnostics')).toBeTruthy()

    // No restart or self-update buttons (ST-8)
    expect(screen.queryByRole('button', { name: /再起動/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /アップデート/ })).toBeNull()
  })

  it('saves General, Engine, File names, Google, and Generation settings and rejects out-of-range numbers (ST-2..ST-6)', async () => {
    setupMocks({ choosePath: 'D:\\Models\\Irodori-TTS-v5' })
    const { onChange } = renderSettings(fullSettings({ colab_consented: true, colab_max_units_per_run: 0 }))

    // General: completion notice settings
    fireEvent.click(screen.getByLabelText('生成が終わった時にお知らせする'))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ notify_enabled: false }))

    fireEvent.change(screen.getByLabelText('お知らせの方法'), { target: { value: 'sound' } })
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ notify_method: 'sound' }))

    // Engine: folder picker + model_kind + env check hint
    expect(await screen.findByText(/「利用開始の手引き（標準版）」のモデルの配置を見てください/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'フォルダを選ぶ…' }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ itts_v5_dir: 'D:\\Models\\Irodori-TTS-v5' }))

    fireEvent.click(screen.getByRole('radio', { name: /省メモリ版/ }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ model_kind: 'int8' }))

    // File names: warning when {take} is removed
    const takeInput = screen.getByLabelText('テイクのファイル名')
    fireEvent.change(takeInput, { target: { value: '{order}_{text}.wav' } })
    expect(screen.getByText(/「\{take\}」が含まれていません/)).toBeTruthy()
    fireEvent.blur(takeInput)
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ take_filename_template: '{order}_{text}.wav' }))

    // export_filename_template absent -> checkbox disabled, does not break
    const exportCheck = screen.getByLabelText('テイクと同じ形式にする') as HTMLInputElement
    expect(exportCheck.disabled).toBe(true)

    // Google: sign in and writeback toggle
    await waitFor(() => {
      const signInBtn = screen.getByRole('button', { name: 'ログインする' }) as HTMLButtonElement
      expect(signInBtn.disabled).toBe(false)
    })
    fireEvent.click(screen.getByRole('button', { name: 'ログインする' }))
    expect(await screen.findByRole('button', { name: 'ログアウトする' })).toBeTruthy()

    // Generation & Colab: revoke consent (never turn on here), GPU reorder, zero = unlimited, out-of-range rejected
    expect(screen.getByText('上限なし')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '同意を取り消す' }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ colab_consented: false }))

    // Reorder GPU via keyboard ArrowDown on first grip
    const gpuList = screen.getByRole('list', { name: 'Colab の GPU の順番' })
    const firstGrip = within(gpuList).getAllByRole('button', { name: /並べ替える/ })[0]
    fireEvent.keyDown(firstGrip, { key: 'ArrowDown' })
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ colab_gpu_order: ['L4', 'A100', 'T4'] }))

    // Out-of-range value MUST NOT call onChange
    onChange.mockClear()
    const waitInput = screen.getByLabelText('GPU を待つ上限（分）')
    fireEvent.change(waitInput, { target: { value: '999' } })
    fireEvent.blur(waitInput)
    expect(screen.getByText('1〜180 の整数を入力してください')).toBeTruthy()
    expect(onChange).not.toHaveBeenCalled()

    // Valid value saves
    fireEvent.change(waitInput, { target: { value: '45' } })
    fireEvent.blur(waitInput)
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ colab_wait_limit_min: 45 }))
  })

  it('edits export_filename_template when present in settings (ST-4)', async () => {
    setupMocks()
    const { onChange } = renderSettings(fullSettings({ export_filename_template: '' }))
    const exportCheck = screen.getByLabelText('テイクと同じ形式にする') as HTMLInputElement
    expect(exportCheck.disabled).toBe(false)
    expect(exportCheck.checked).toBe(true)

    fireEvent.click(exportCheck)
    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith({ export_filename_template: DEFAULT_TAKE_TEMPLATE }),
    )
  })

  it('excludes secrets from export and previews only valid changed settings before import (ST-7)', async () => {
    setupMocks()
    const current = fullSettings({
      color_mode: 'system',
      colab_wait_limit_min: 20,
      colab_consented: true,
    })

    // Verify export payload omits secrets and consent
    const exported = buildExportPayload({
      ...current,
      ...({ client_secret: 'SECRET', access_token: 'TOKEN', refresh_token: 'REFRESH' } as unknown as Partial<Settings>),
    })
    const exportedJson = JSON.stringify(exported)
    expect(exportedJson).not.toContain('SECRET')
    expect(exportedJson).not.toContain('TOKEN')
    expect(exportedJson).not.toContain('REFRESH')
    expect(exportedJson).not.toContain('client_secret')
    expect(exportedJson).not.toContain('colab_consented')

    // Verify import planning ignores unknown keys, secrets, and out-of-range values
    const plan = planSettingsImport(
      {
        format: 1,
        settings: {
          color_mode: 'dark',
          colab_wait_limit_min: 9999, // out of range
          client_secret: 'SHOULD_IGNORE', // secret / unknown
          colab_consented: true, // excluded
          unknown_key: 'foo',
        },
      },
      current,
    )
    expect(plan).not.toBeNull()
    expect(plan?.patch).toEqual({ color_mode: 'dark' })
    expect(plan?.invalidKeys).toEqual(['colab_wait_limit_min'])
    expect(plan?.unknownKeys).toEqual(['client_secret', 'colab_consented', 'unknown_key'])

    // End-to-end import dialog flow in the UI
    const { onChange } = renderSettings(current)
    const fileInput = screen.getByLabelText('設定を読み込む…') as HTMLInputElement
    const file = new File(
      [
        JSON.stringify({
          format: 1,
          settings: {
            color_mode: 'dark',
            colab_wait_limit_min: 9999,
            unknown_key: 'x',
          },
        }),
      ],
      'settings.json',
      { type: 'application/json' },
    )
    fireEvent.change(fileInput, { target: { files: [file] } })

    const dialog = await screen.findByRole('dialog', { name: '設定を読み込む前の確認' })
    expect(within(dialog).getByText('カラーモード')).toBeTruthy()
    expect(within(dialog).getByText('dark')).toBeTruthy()
    expect(within(dialog).getByText(/知らない項目 1 件/)).toBeTruthy()
    expect(within(dialog).getByText(/範囲の外・形式の合わない項目 1 件/)).toBeTruthy()

    // Confirm applies ONLY the validated changed setting
    fireEvent.click(within(dialog).getByRole('button', { name: '読み込む' }))
    await waitFor(() => expect(onChange).toHaveBeenCalledWith({ color_mode: 'dark' }))
  })

  it('displays App Info including Irodori-TTS commit and guide/releases links (ST-8)', async () => {
    setupMocks({ env: ENV_BAD })
    renderSettings()
    expect(await screen.findByText('GochamazeVox 0.9.0')).toBeTruthy()
    expect(screen.getByText('v5 (8761685)')).toBeTruthy()
    expect(screen.getByRole('link', { name: '利用開始の手引き（標準版）を開く' }).getAttribute('href')).toContain(
      'GETTING_STARTED.md',
    )
    expect(screen.getByRole('link', { name: '使い方ガイドを開く' }).getAttribute('href')).toContain('USER_GUIDE.md')
    expect(screen.getByRole('link', { name: 'GitHub のリリースのページを開く' }).getAttribute('href')).toContain(
      '/releases',
    )
  })
})
