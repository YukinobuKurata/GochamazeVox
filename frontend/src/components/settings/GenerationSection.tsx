import { useEffect, useRef, useState } from 'react'
import {
  COLAB_GPUS,
  type ColabGpu,
  type GenerationLocation,
  type Settings,
} from '../../api/settings'
import { files } from '../../api/work'
import { useI18n } from '../../i18n'
import { dropSide } from '../speakers/SpeakerControls'
import { Item, Menu } from '../ui/Menu'

export const COLAB_NUMBER_LIMITS = {
  colab_wait_limit_min: { min: 1, max: 180, defaultValue: 20 },
  colab_retry_wait_sec: { min: 10, max: 600, defaultValue: 60 },
  colab_idle_stop_min: { min: 1, max: 120, defaultValue: 10 },
  colab_max_units_per_run: { min: 0, max: 2000, defaultValue: 30 },
} as const

type NumericKey = keyof typeof COLAB_NUMBER_LIMITS

type Props = {
  settings: Settings
  onChange: (changes: Partial<Settings>) => void
}

function NumberSettingRow({
  id,
  label,
  description,
  value,
  min,
  max,
  zeroLabel,
  onSave,
}: {
  id: string
  label: string
  description: string
  value: number
  min: number
  max: number
  zeroLabel?: string
  onSave: (next: number) => void
}) {
  const { t } = useI18n()
  const [draft, setDraft] = useState(String(value))
  const [invalid, setInvalid] = useState(false)

  useEffect(() => {
    setDraft(String(value))
    setInvalid(false)
  }, [value])

  const commit = (raw: string) => {
    const trimmed = raw.trim()
    if (!/^-?\d+$/.test(trimmed)) {
      setInvalid(true)
      return
    }
    const parsed = Number(trimmed)
    if (!Number.isInteger(parsed) || parsed < min || parsed > max) {
      setInvalid(true)
      return
    }
    setInvalid(false)
    setDraft(String(parsed))
    if (parsed !== value) onSave(parsed)
  }

  const parsedDraft = /^\d+$/.test(draft.trim()) ? Number(draft.trim()) : null

  return (
    <div className="settings-row">
      <div className="settings-label">
        <label htmlFor={id}>{label}</label>
        <small>{description}</small>
      </div>
      <div className="settings-control">
        <div className="settings-inline">
          <input
            id={id}
            type="number"
            autoComplete="off"
            className="settings-input num-input"
            min={min}
            max={max}
            step={1}
            value={draft}
            aria-invalid={invalid}
            aria-describedby={invalid ? `${id}-error` : undefined}
            onChange={(e) => {
              setDraft(e.target.value)
              if (invalid) setInvalid(false)
            }}
            onBlur={(e) => commit(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') e.currentTarget.blur()
            }}
          />
          {zeroLabel && parsedDraft === 0 && !invalid && (
            <span className="muted">{zeroLabel}</span>
          )}
        </div>
        <p id={`${id}-error`} className={`settings-slot-note${invalid ? ' bad' : ''}`} role={invalid ? 'alert' : undefined}>
          {invalid ? t('settings.generation.rangeError', { min, max }) : ''}
        </p>
      </div>
    </div>
  )
}

export function GenerationSection({ settings, onChange }: Props) {
  const { t } = useI18n()
  const location: GenerationLocation = settings.generation_location ?? 'local'
  const consented = Boolean(settings.colab_consented)
  const cliPath = settings.colab_cli_path ?? ''
  const [cliDraft, setCliDraft] = useState(cliPath)
  const gpuOrder: ColabGpu[] =
    settings.colab_gpu_order && settings.colab_gpu_order.length > 0
      ? settings.colab_gpu_order
      : ['A100', 'L4', 'T4']
  const dragging = useRef<string | null>(null)
  const [dropTarget, setDropTarget] = useState<string | null>(null)

  useEffect(() => {
    setCliDraft(cliPath)
  }, [cliPath])

  const commitCliPath = (next: string) => {
    const trimmed = next.trim()
    setCliDraft(trimmed)
    if (trimmed !== cliPath) onChange({ colab_cli_path: trimmed })
  }

  const chooseCli = async () => {
    // Open where the current setting points (Q-12b).
    const picked = await files.choose('file', 'any', cliDraft || cliPath).catch(() => ({ path: null }))
    if (picked.path) commitCliPath(picked.path)
  }

  const moveGpu = (gpu: ColabGpu, toIndex: number) => {
    const fromIndex = gpuOrder.indexOf(gpu)
    if (fromIndex < 0 || toIndex < 0 || toIndex >= gpuOrder.length || fromIndex === toIndex) return
    const next = [...gpuOrder]
    next.splice(fromIndex, 1)
    next.splice(toIndex, 0, gpu)
    onChange({ colab_gpu_order: next })
  }

  const removeGpu = (gpu: ColabGpu) => {
    if (gpuOrder.length <= 1) return
    onChange({ colab_gpu_order: gpuOrder.filter((item) => item !== gpu) })
  }

  const addGpu = (gpu: ColabGpu) => {
    if (gpuOrder.includes(gpu)) return
    onChange({ colab_gpu_order: [...gpuOrder, gpu] })
  }

  const gpuItems = gpuOrder.map((gpu) => ({ id: gpu }))
  const unusedGpus = COLAB_GPUS.filter((gpu) => !gpuOrder.includes(gpu))

  const saveNumber = (key: NumericKey, value: number) => {
    onChange({ [key]: value })
  }

  return (
    <section id="s-generation" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.generation.title')}</h2>
      </div>
      <div className="settings-rows">
        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.generation.location')}</span>
          </div>
          <div
            className="settings-control"
            role="radiogroup"
            aria-label={t('settings.generation.location')}
          >
            <div className="settings-inline">
              <label className="settings-check-label">
                <input
                  type="radio"
                  name="generation-location"
                  checked={location === 'local'}
                  onChange={() => onChange({ generation_location: 'local' })}
                />
                <span>{t('settings.generation.location.local')}</span>
              </label>
              <label className="settings-check-label">
                <input
                  type="radio"
                  name="generation-location"
                  checked={location === 'colab'}
                  onChange={() => onChange({ generation_location: 'colab' })}
                />
                <span>{t('settings.generation.location.colab')}</span>
              </label>
            </div>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.generation.colabConsent')}</span>
            <small>{t('settings.generation.colabConsent.desc')}</small>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <span className={`b${consented ? ' adopt' : ''}`}>
                {consented
                  ? t('settings.generation.colabConsent.on')
                  : t('settings.generation.colabConsent.off')}
              </span>
              {consented && (
                <button
                  type="button"
                  className="btn small"
                  onClick={() => onChange({ colab_consented: false })}
                >
                  {t('settings.generation.colabConsent.revoke')}
                </button>
              )}
            </div>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <label htmlFor="colab-cli-path">{t('settings.generation.colabCli')}</label>
            <small>{t('settings.generation.colabCli.desc')}</small>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <input
                id="colab-cli-path"
                type="text"
                autoComplete="off"
                className="settings-input mono"
                maxLength={1024}
                placeholder={t('settings.generation.colabCli.placeholder')}
                value={cliDraft}
                onChange={(e) => setCliDraft(e.target.value)}
                onBlur={(e) => commitCliPath(e.currentTarget.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') e.currentTarget.blur()
                }}
              />
              <button
                type="button"
                className="btn small"
                onClick={() => {
                  void chooseCli()
                }}
              >
                {t('settings.chooseFile')}
              </button>
            </div>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.generation.colabGpus')}</span>
            <small>{t('settings.generation.colabGpus.desc')}</small>
          </div>
          <div className="settings-control">
            <ul
              className="settings-gpu-list"
              aria-label={t('settings.generation.colabGpus.list')}
            >
              {gpuOrder.map((gpu, index) => (
                <li
                  key={gpu}
                  data-drop={
                    dropTarget === gpu ? dropSide(gpuItems, dragging.current, index) : undefined
                  }
                  onDragOver={(event) => {
                    if (!dragging.current) return
                    event.preventDefault()
                    event.dataTransfer.dropEffect = 'move'
                    setDropTarget(gpu)
                  }}
                  onDrop={(event) => {
                    if (!dragging.current) return
                    event.preventDefault()
                    moveGpu(dragging.current as ColabGpu, index)
                    dragging.current = null
                    setDropTarget(null)
                  }}
                >
                  <button
                    type="button"
                    className="speaker-grip"
                    draggable={gpuOrder.length > 1}
                    disabled={gpuOrder.length < 2}
                    aria-label={t('speaker.reorderItem', {
                      label: t('settings.generation.colabGpus.list'),
                      n: index + 1,
                    })}
                    title={t('speaker.reorderHint')}
                    onDragStart={(event) => {
                      dragging.current = gpu
                      event.dataTransfer.effectAllowed = 'move'
                      event.dataTransfer.setData('text/plain', gpu)
                    }}
                    onDragEnd={() => {
                      dragging.current = null
                      setDropTarget(null)
                    }}
                    onKeyDown={(event) => {
                      if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
                      event.preventDefault()
                      moveGpu(gpu, index + (event.key === 'ArrowUp' ? -1 : 1))
                    }}
                  >
                    ⠿
                  </button>
                  <span className="settings-gpu-rank">{index + 1}.</span>
                  <span className="settings-gpu-name">{gpu}</span>
                  <Menu
                    id={`gpu-menu-${gpu}`}
                    triggerClassName="btn small"
                    label={t('settings.generation.colabGpus.actions', { gpu })}
                    trigger="⋯"
                  >
                    <Item disabled={index === 0} onClick={() => moveGpu(gpu, index - 1)}>
                      {t('settings.generation.colabGpus.up')}
                    </Item>
                    <Item
                      disabled={index === gpuOrder.length - 1}
                      onClick={() => moveGpu(gpu, index + 1)}
                    >
                      {t('settings.generation.colabGpus.down')}
                    </Item>
                    <Item
                      danger
                      disabled={gpuOrder.length <= 1}
                      hint={
                        gpuOrder.length <= 1
                          ? t('settings.generation.colabGpus.removeDisabled')
                          : undefined
                      }
                      onClick={() => removeGpu(gpu)}
                    >
                      {t('settings.generation.colabGpus.remove')}
                    </Item>
                  </Menu>
                </li>
              ))}
            </ul>
            {unusedGpus.length > 0 && (
              <div className="settings-inline">
                {unusedGpus.map((gpu) => (
                  <button
                    key={gpu}
                    type="button"
                    className="btn small"
                    onClick={() => addGpu(gpu)}
                  >
                    {t('settings.generation.colabGpus.add', { gpu })}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <NumberSettingRow
          id="colab-wait-limit-min"
          label={t('settings.generation.waitLimit')}
          description={t('settings.generation.waitLimit.desc')}
          value={
            settings.colab_wait_limit_min ?? COLAB_NUMBER_LIMITS.colab_wait_limit_min.defaultValue
          }
          min={COLAB_NUMBER_LIMITS.colab_wait_limit_min.min}
          max={COLAB_NUMBER_LIMITS.colab_wait_limit_min.max}
          onSave={(v) => saveNumber('colab_wait_limit_min', v)}
        />

        <NumberSettingRow
          id="colab-retry-wait-sec"
          label={t('settings.generation.retryWait')}
          description={t('settings.generation.retryWait.desc')}
          value={
            settings.colab_retry_wait_sec ?? COLAB_NUMBER_LIMITS.colab_retry_wait_sec.defaultValue
          }
          min={COLAB_NUMBER_LIMITS.colab_retry_wait_sec.min}
          max={COLAB_NUMBER_LIMITS.colab_retry_wait_sec.max}
          onSave={(v) => saveNumber('colab_retry_wait_sec', v)}
        />

        <NumberSettingRow
          id="colab-idle-stop-min"
          label={t('settings.generation.idleStop')}
          description={t('settings.generation.idleStop.desc')}
          value={
            settings.colab_idle_stop_min ?? COLAB_NUMBER_LIMITS.colab_idle_stop_min.defaultValue
          }
          min={COLAB_NUMBER_LIMITS.colab_idle_stop_min.min}
          max={COLAB_NUMBER_LIMITS.colab_idle_stop_min.max}
          onSave={(v) => saveNumber('colab_idle_stop_min', v)}
        />

        <NumberSettingRow
          id="colab-max-units-per-run"
          label={t('settings.generation.maxUnits')}
          description={t('settings.generation.maxUnits.desc')}
          value={
            settings.colab_max_units_per_run ??
            COLAB_NUMBER_LIMITS.colab_max_units_per_run.defaultValue
          }
          min={COLAB_NUMBER_LIMITS.colab_max_units_per_run.min}
          max={COLAB_NUMBER_LIMITS.colab_max_units_per_run.max}
          zeroLabel={t('settings.generation.maxUnits.unlimited')}
          onSave={(v) => saveNumber('colab_max_units_per_run', v)}
        />
      </div>
    </section>
  )
}
