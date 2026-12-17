import { useRef, useState } from 'react'
import { COLAB_GPUS, type ColabGpu, type Settings } from '../../api/settings'
import { timestampSuffix } from '../../app/fileNames'
import { useI18n, type MessageKey } from '../../i18n'
import { Dialog } from '../ui/Dialog'
import { COLAB_NUMBER_LIMITS } from './GenerationSection'

/**
 * Only non-secret app settings are exported/imported (I08).
 * Google OAuth credentials, client_secret, and colab_consented are never included.
 */
export const TRANSFERABLE_KEYS = [
  'language',
  'color_mode',
  'itts_v5_dir',
  'itts_v5_python',
  'model_kind',
  'model_normal_path',
  'pdd4_dir',
  'pdd4_python',
  'model_pdd4_path',
  'model_int8_path',
  'take_filename_template',
  'export_filename_template',
  'take_audio_format',
  'take_mp3_bitrate_kbps',
  'ffmpeg_path',
  'writeback_enabled',
  'generation_location',
  'colab_cli_path',
  'colab_gpu_order',
  'colab_wait_limit_min',
  'colab_retry_wait_sec',
  'colab_idle_stop_min',
  'colab_max_units_per_run',
  'notify_enabled',
  'notify_method',
  'notify_on_stop',
] as const

export type TransferableKey = (typeof TRANSFERABLE_KEYS)[number]

const TRANSFERABLE_SET = new Set<string>(TRANSFERABLE_KEYS)

const isText = (value: unknown, maxLen = 1024): value is string =>
  typeof value === 'string' && value.length <= maxLen && !value.includes('\n')

const isBool = (value: unknown): value is boolean => typeof value === 'boolean'

const isIntBetween = (value: unknown, min: number, max: number): value is number =>
  typeof value === 'number' && Number.isInteger(value) && value >= min && value <= max

const isGpuOrder = (value: unknown): value is ColabGpu[] =>
  Array.isArray(value) &&
  value.length >= 1 &&
  value.length <= COLAB_GPUS.length &&
  value.every((v) => typeof v === 'string' && (COLAB_GPUS as readonly string[]).includes(v)) &&
  new Set(value).size === value.length

export function isValidSettingValue(key: TransferableKey, value: unknown): boolean {
  switch (key) {
    case 'language':
      return value === 'ja' || value === 'en'
    case 'color_mode':
      return value === 'system' || value === 'light' || value === 'dark'
    case 'itts_v5_dir':
    case 'itts_v5_python':
    case 'model_normal_path':
    case 'pdd4_dir':
    case 'pdd4_python':
    case 'model_pdd4_path':
    case 'model_int8_path':
    case 'colab_cli_path':
    case 'ffmpeg_path':
      return isText(value, 1024)
    case 'take_audio_format':
      return value === 'wav' || value === 'mp3'
    case 'take_mp3_bitrate_kbps':
      return value === 128 || value === 192
    case 'model_kind':
      return value === 'normal' || value === 'int8' || value === 'pdd4'
    case 'take_filename_template':
    case 'export_filename_template':
      return isText(value, 300)
    case 'writeback_enabled':
    case 'notify_enabled':
    case 'notify_on_stop':
      return isBool(value)
    case 'generation_location':
      return value === 'local' || value === 'colab'
    case 'colab_gpu_order':
      return isGpuOrder(value)
    case 'colab_wait_limit_min':
      return isIntBetween(
        value,
        COLAB_NUMBER_LIMITS.colab_wait_limit_min.min,
        COLAB_NUMBER_LIMITS.colab_wait_limit_min.max,
      )
    case 'colab_retry_wait_sec':
      return isIntBetween(
        value,
        COLAB_NUMBER_LIMITS.colab_retry_wait_sec.min,
        COLAB_NUMBER_LIMITS.colab_retry_wait_sec.max,
      )
    case 'colab_idle_stop_min':
      return isIntBetween(
        value,
        COLAB_NUMBER_LIMITS.colab_idle_stop_min.min,
        COLAB_NUMBER_LIMITS.colab_idle_stop_min.max,
      )
    case 'colab_max_units_per_run':
      return isIntBetween(
        value,
        COLAB_NUMBER_LIMITS.colab_max_units_per_run.min,
        COLAB_NUMBER_LIMITS.colab_max_units_per_run.max,
      )
    case 'notify_method':
      return value === 'sound' || value === 'windows' || value === 'both'
  }
}

export function buildExportPayload(settings: Settings): { format: 1; settings: Partial<Settings> } {
  const out: Record<string, unknown> = {}
  for (const key of TRANSFERABLE_KEYS) {
    if (key in settings && settings[key] !== undefined) {
      out[key] = settings[key]
    }
  }
  return { format: 1, settings: out as Partial<Settings> }
}

export type ImportChange = {
  key: TransferableKey
  before: unknown
  after: unknown
}

export type ImportPlan = {
  changes: ImportChange[]
  patch: Partial<Settings>
  unknownKeys: string[]
  invalidKeys: string[]
}

function sameValue(a: unknown, b: unknown): boolean {
  if (Array.isArray(a) && Array.isArray(b)) {
    return a.length === b.length && a.every((v, i) => v === b[i])
  }
  return a === b
}

export function planSettingsImport(raw: unknown, current: Settings): ImportPlan | null {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null
  const record = raw as Record<string, unknown>
  const source =
    record.settings && typeof record.settings === 'object' && !Array.isArray(record.settings)
      ? (record.settings as Record<string, unknown>)
      : record

  const changes: ImportChange[] = []
  const patch: Record<string, unknown> = {}
  const unknownKeys: string[] = []
  const invalidKeys: string[] = []

  for (const [key, value] of Object.entries(source)) {
    if (!TRANSFERABLE_SET.has(key)) {
      unknownKeys.push(key)
      continue
    }
    const typedKey = key as TransferableKey
    // Skip export_filename_template if the backend does not expose it yet.
    if (typedKey === 'export_filename_template' && !(typedKey in current)) {
      unknownKeys.push(key)
      continue
    }
    if (!isValidSettingValue(typedKey, value)) {
      invalidKeys.push(key)
      continue
    }
    const before = current[typedKey]
    if (!sameValue(before, value)) {
      changes.push({ key: typedKey, before, after: value })
      patch[typedKey] = value
    }
  }

  return { changes, patch: patch as Partial<Settings>, unknownKeys, invalidKeys }
}

const KEY_LABELS: Record<TransferableKey, MessageKey> = {
  language: 'settings.language',
  color_mode: 'settings.colorMode',
  itts_v5_dir: 'settings.engine.v5Dir',
  itts_v5_python: 'settings.engine.v5Python',
  model_kind: 'settings.engine.modelKind',
  model_normal_path: 'settings.engine.modelNormalPath',
  pdd4_dir: 'settings.engine.pddDir',
  pdd4_python: 'settings.engine.pddPython',
  model_pdd4_path: 'settings.engine.modelPddPath',
  model_int8_path: 'settings.engine.modelInt8Path',
  take_filename_template: 'settings.files.takeTemplate',
  export_filename_template: 'settings.files.exportTemplate',
  take_audio_format: 'settings.files.audioFormat',
  take_mp3_bitrate_kbps: 'settings.files.mp3Bitrate',
  ffmpeg_path: 'settings.files.ffmpegPath',
  writeback_enabled: 'settings.google.writeback',
  generation_location: 'settings.generation.location',
  colab_cli_path: 'settings.generation.colabCli',
  colab_gpu_order: 'settings.generation.colabGpus',
  colab_wait_limit_min: 'settings.generation.waitLimit',
  colab_retry_wait_sec: 'settings.generation.retryWait',
  colab_idle_stop_min: 'settings.generation.idleStop',
  colab_max_units_per_run: 'settings.generation.maxUnits',
  notify_enabled: 'settings.notify.enabled',
  notify_method: 'settings.notify.method',
  notify_on_stop: 'settings.notify.onStop',
}

type Props = {
  settings: Settings
  onApply: (changes: Partial<Settings>) => Promise<void>
}

export function SettingsTransfer({ settings, onApply }: Props) {
  const { t } = useI18n()
  const fileRef = useRef<HTMLInputElement>(null)
  const [plan, setPlan] = useState<ImportPlan | null>(null)
  const [statusMessage, setStatusMessage] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [applying, setApplying] = useState(false)

  const formatValue = (value: unknown): string => {
    if (value === undefined || value === null || value === '') return t('settings.transfer.empty')
    if (typeof value === 'boolean') return value ? t('settings.toggle.on') : t('settings.toggle.off')
    if (Array.isArray(value)) return value.join(', ')
    return String(value)
  }

  const exportSettings = () => {
    setErrorMessage(null)
    const payload = buildExportPayload(settings)
    const filename = `GochamazeVox-settings${timestampSuffix()}.json`
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    setStatusMessage(t('settings.transfer.exported', { name: filename }))
  }

  const handleFile = async (file: File | undefined) => {
    if (!file) return
    setErrorMessage(null)
    setStatusMessage(null)
    try {
      const text =
        typeof file.text === 'function'
          ? await file.text()
          : await new Promise<string>((resolve, reject) => {
              const reader = new FileReader()
              reader.onload = () => resolve(String(reader.result ?? ''))
              reader.onerror = () => reject(reader.error ?? new Error('read_failed'))
              reader.readAsText(file)
            })
      const parsed: unknown = JSON.parse(text)
      const nextPlan = planSettingsImport(parsed, settings)
      if (!nextPlan) {
        setErrorMessage(t('settings.transfer.error.invalidJson'))
        return
      }
      setPlan(nextPlan)
    } catch {
      setErrorMessage(t('settings.transfer.error.invalidJson'))
    }
  }

  const confirmImport = async () => {
    if (!plan || plan.changes.length === 0) return
    setApplying(true)
    try {
      await onApply(plan.patch)
      const count = plan.changes.length
      setPlan(null)
      setStatusMessage(t('settings.transfer.imported', { n: count }))
    } finally {
      setApplying(false)
    }
  }

  return (
    <section id="s-transfer" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.transfer.title')}</h2>
      </div>
      <div className="settings-rows">
        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.transfer.title')}</span>
            <small>{t('settings.transfer.desc')}</small>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <button type="button" className="btn small" onClick={exportSettings}>
                {t('settings.transfer.export')}
              </button>
              <button
                type="button"
                className="btn small"
                onClick={() => fileRef.current?.click()}
              >
                {t('settings.transfer.import')}
              </button>
              <input
                ref={fileRef}
                hidden
                type="file"
                accept=".json,application/json"
                aria-label={t('settings.transfer.import')}
                onChange={(e) => {
                  const file = e.currentTarget.files?.[0]
                  e.currentTarget.value = ''
                  void handleFile(file)
                }}
              />
            </div>
            {statusMessage && (
              <p className="muted" role="status" style={{ margin: 0, fontSize: '12px' }}>
                {statusMessage}
              </p>
            )}
            {errorMessage && (
              <p className="field-error" role="alert">
                {errorMessage}
              </p>
            )}
          </div>
        </div>
      </div>

      <Dialog
        open={plan !== null}
        onClose={() => setPlan(null)}
        wide
        title={t('settings.transfer.dialog.title')}
        footer={
          <>
            <span className="spacer" />
            <button
              type="button"
              className="btn"
              autoFocus
              onClick={() => setPlan(null)}
            >
              {t('settings.transfer.dialog.cancel')}
            </button>
            <button
              type="button"
              className="btn primary"
              disabled={!plan || plan.changes.length === 0 || applying}
              title={
                plan && plan.changes.length === 0
                  ? t('settings.transfer.dialog.confirmDisabled')
                  : undefined
              }
              onClick={() => {
                void confirmImport()
              }}
            >
              {t('settings.transfer.dialog.confirm')}
            </button>
          </>
        }
      >
        {plan && (
          <>
            {plan.changes.length === 0 ? (
              <p>{t('settings.transfer.dialog.none')}</p>
            ) : (
              <>
                <p>{t('settings.transfer.dialog.intro')}</p>
                <table className="settings-diff-table">
                  <thead>
                    <tr>
                      <th>{t('settings.transfer.dialog.col.key')}</th>
                      <th>{t('settings.transfer.dialog.col.before')}</th>
                      <th>{t('settings.transfer.dialog.col.after')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {plan.changes.map((change) => (
                      <tr key={change.key}>
                        <td>{t(KEY_LABELS[change.key])}</td>
                        <td>{formatValue(change.before)}</td>
                        <td>{formatValue(change.after)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
            {plan.unknownKeys.length > 0 && (
              <p className="muted" style={{ fontSize: '12px' }}>
                {t('settings.transfer.dialog.skippedUnknown', {
                  n: plan.unknownKeys.length,
                  keys: plan.unknownKeys.join(', '),
                })}
              </p>
            )}
            {plan.invalidKeys.length > 0 && (
              <p className="muted" style={{ fontSize: '12px' }}>
                {t('settings.transfer.dialog.skippedInvalid', {
                  n: plan.invalidKeys.length,
                  keys: plan.invalidKeys.join(', '),
                })}
              </p>
            )}
          </>
        )}
      </Dialog>
    </section>
  )
}
