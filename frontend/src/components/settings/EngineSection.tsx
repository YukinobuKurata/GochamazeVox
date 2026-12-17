import { useEffect, useState } from 'react'
import type { EnvCheckItem, EnvCheckResult, ModelKind, Settings } from '../../api/settings'
import { files } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'

type Props = {
  settings: Settings
  envCheck: EnvCheckResult | null
  envChecking: boolean
  envError: boolean
  onRecheck: (deep: boolean) => void
  onChange: (changes: Partial<Settings>) => void
}

function PathSettingRow({
  id,
  label,
  description,
  placeholder,
  value,
  pickerKind,
  buttonLabel,
  onSave,
}: {
  id: string
  label: string
  description?: string
  placeholder: string
  value: string
  pickerKind: 'file' | 'folder'
  buttonLabel: string
  onSave: (next: string) => void
}) {
  const [draft, setDraft] = useState(value)
  useEffect(() => {
    setDraft(value)
  }, [value])

  const commit = (next: string) => {
    const trimmed = next.trim()
    setDraft(trimmed)
    if (trimmed !== value) onSave(trimmed)
  }

  const choose = async () => {
    // Open where the current setting points (Q-12b).
    const result = await files.choose(pickerKind, 'any', draft || value).catch(() => ({ path: null }))
    if (result.path) commit(result.path)
  }

  return (
    <div className="settings-row">
      <div className="settings-label">
        <label htmlFor={id}>{label}</label>
        {description && <small>{description}</small>}
      </div>
      <div className="settings-control">
        <div className="settings-inline">
          <input
            id={id}
            type="text"
            autoComplete="off"
            className="settings-input mono"
            value={draft}
            maxLength={1024}
            placeholder={placeholder}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={(e) => commit(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.currentTarget.blur()
            }}
          />
          <button type="button" className="btn small" onClick={() => { void choose() }}>
            {buttonLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

function formatCheckValue(item: EnvCheckItem): string | null {
  if (item.value == null || item.value === '') return null
  if (typeof item.value === 'string') return item.value
  if (typeof item.value === 'object' && 'name' in item.value) {
    const gpu = item.value as { name?: string; total_mib?: number }
    if (gpu.name && typeof gpu.total_mib === 'number') {
      return `${gpu.name} (${Math.round(gpu.total_mib / 1024)} GB)`
    }
    return gpu.name ?? null
  }
  return String(item.value)
}

const KNOWN_ITEM_KEYS = new Set([
  'itts_v5_dir',
  'itts_v5_commit',
  'itts_v5_python',
  'model_normal',
  'tokenizer_normal',
  'model_int8',
  'model_pdd4',
  'tokenizer_pdd4',
  'pdd4_weights',
  'tokenizer_int8',
  'gpu',
  'codec_cached',
  'watermark_cached',
  'worker_start',
])

const KNOWN_HINTS = new Set([
  'setup_v5_folder',
  'setup_v5_version',
  'setup_v5_python',
  'setup_model',
  'setup_tokenizer',
  'setup_gpu',
  'setup_codec',
])

export function EngineSection({ settings, envCheck, envChecking, envError, onRecheck, onChange }: Props) {
  const { t } = useI18n()
  const modelKind: ModelKind = settings.model_kind ?? 'normal'

  return (
    <section id="s-engine" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.engine.title')}</h2>
        <span className="card-meta">{t('settings.engine.subtitle')}</span>
      </div>
      <div className="settings-rows">
        <PathSettingRow
          id="itts-v5-dir"
          label={t('settings.engine.v5Dir')}
          placeholder={t('settings.engine.v5Dir.placeholder')}
          value={settings.itts_v5_dir ?? ''}
          pickerKind="folder"
          buttonLabel={t('settings.chooseFolder')}
          onSave={(itts_v5_dir) => onChange({ itts_v5_dir })}
        />

        <PathSettingRow
          id="itts-v5-python"
          label={t('settings.engine.v5Python')}
          description={t('settings.engine.v5Python.desc')}
          placeholder={t('settings.engine.v5Python.placeholder')}
          value={settings.itts_v5_python ?? ''}
          pickerKind="file"
          buttonLabel={t('settings.chooseFile')}
          onSave={(itts_v5_python) => onChange({ itts_v5_python })}
        />

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.engine.modelKind')}</span>
            <small>{t('settings.engine.modelKind.desc')}</small>
          </div>
          <div className="settings-control" role="radiogroup" aria-label={t('settings.engine.modelKind')}>
            <label className="settings-check-label">
              <input
                type="radio"
                name="model-kind"
                checked={modelKind === 'normal'}
                onChange={() => onChange({ model_kind: 'normal' })}
              />
              <span>{t('settings.engine.modelKind.normal')}</span>
            </label>
            <label className="settings-check-label">
              <input
                type="radio"
                name="model-kind"
                checked={modelKind === 'int8'}
                onChange={() => onChange({ model_kind: 'int8' })}
              />
              <span>{t('settings.engine.modelKind.int8')}</span>
            </label>
            <label className="settings-check-label">
              <input type="radio" name="model-kind" checked={modelKind === 'pdd4'}
                onChange={() => onChange({ model_kind: 'pdd4' })} />
              <span>{t('settings.engine.modelKind.pdd4')}</span>
            </label>
          </div>
        </div>

        {modelKind === 'pdd4' && <fieldset className="speaker-fieldset">
          <legend>{t('settings.engine.modelKind.pdd4')}</legend>
          <p>{t('settings.engine.pddNote')}</p>
          <PathSettingRow id="pdd4-dir" label={t('settings.engine.pddDir')}
            placeholder={t('settings.engine.pddDir')} value={settings.pdd4_dir ?? ''}
            pickerKind="folder" buttonLabel={t('settings.chooseFolder')}
            onSave={(pdd4_dir) => onChange({ pdd4_dir })} />
          <PathSettingRow id="pdd4-python" label={t('settings.engine.pddPython')}
            placeholder={t('settings.engine.pddPython')} value={settings.pdd4_python ?? ''}
            pickerKind="file" buttonLabel={t('settings.chooseFile')}
            onSave={(pdd4_python) => onChange({ pdd4_python })} />
          <PathSettingRow id="model-pdd4-path" label={t('settings.engine.modelPddPath')}
            placeholder={t('settings.engine.modelPddPath')} value={settings.model_pdd4_path ?? ''}
            pickerKind="file" buttonLabel={t('settings.chooseFile')}
            onSave={(model_pdd4_path) => onChange({ model_pdd4_path })} />
        </fieldset>}

        <PathSettingRow
          id="model-normal-path"
          label={t('settings.engine.modelNormalPath')}
          placeholder={t('settings.engine.modelPath.placeholder')}
          value={settings.model_normal_path ?? ''}
          pickerKind="file"
          buttonLabel={t('settings.chooseFile')}
          onSave={(model_normal_path) => onChange({ model_normal_path })}
        />

        <PathSettingRow
          id="model-int8-path"
          label={t('settings.engine.modelInt8Path')}
          placeholder={t('settings.engine.modelPath.placeholder')}
          value={settings.model_int8_path ?? ''}
          pickerKind="file"
          buttonLabel={t('settings.chooseFile')}
          onSave={(model_int8_path) => onChange({ model_int8_path })}
        />

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.engine.check')}</span>
            <small>{t('settings.engine.check.desc')}</small>
          </div>
          <div className="settings-control">
            {envChecking && <p className="muted" role="status">{t('settings.engine.check.checking')}</p>}
            {envError && !envChecking && (
              <p className="muted">{t('settings.engine.check.error')}</p>
            )}
            {envCheck && (
              <ul className="settings-check-list">
                {envCheck.items.map((item) => {
                  const label = KNOWN_ITEM_KEYS.has(item.key)
                    ? t(`settings.engine.check.item.${item.key}` as MessageKey, {
                        commit: envCheck.verified_commit.slice(0, 7),
                      })
                    : item.key
                  const detail = formatCheckValue(item)
                  const hint = !item.ok && item.hint && KNOWN_HINTS.has(item.hint)
                    ? modelKind === 'pdd4' && item.hint.startsWith('setup_') && !['setup_codec', 'setup_gpu'].includes(item.hint)
                      ? t('settings.engine.hint.pdd')
                      : t(`settings.engine.hint.${item.hint}` as MessageKey)
                    : null
                  return (
                    <li key={item.key} className="settings-check-item">
                      <span
                        className={`settings-check-mark ${item.ok ? 'ok' : 'ng'}`}
                        aria-hidden="true"
                      >
                        {item.ok ? '✓' : '✕'}
                      </span>
                      <div>
                        <span>{label}</span>
                        {detail && <div className="settings-check-detail">{detail}</div>}
                      </div>
                      {hint && <div className="settings-check-hint">{hint}</div>}
                    </li>
                  )
                })}
              </ul>
            )}
            <div className="settings-inline">
              <button
                type="button"
                className="btn small"
                disabled={envChecking}
                onClick={() => onRecheck(false)}
              >
                {t('settings.engine.check.recheck')}
              </button>
              <button
                type="button"
                className="btn small"
                disabled={envChecking}
                onClick={() => onRecheck(true)}
              >
                {t('settings.engine.check.deep')}
              </button>
            </div>
          </div>
        </div>
      </div>
    </section>
  )
}
