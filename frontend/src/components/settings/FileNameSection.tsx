import { useEffect, useRef, useState } from 'react'
import type { Settings } from '../../api/settings'
import { useI18n, type MessageKey } from '../../i18n'

/** Mirrors backend/app/domain/filenames.py DEFAULT_TAKE_TEMPLATE and PLACEHOLDERS. */
export const DEFAULT_TAKE_TEMPLATE =
  '{YYMMDD}_{project_id}_{order}_{take}_{character}{Speaker Inversion}{LoRA}_{text}.wav'

export const FILENAME_PLACEHOLDERS = [
  '{YYMMDD}',
  '{order}',
  '{order_num}',
  '{line_id}',
  '{character}',
  '{take}',
  '{scene_id}',
  '{cut_id}',
  '{project_id}',
  '{project}',
  '{Speaker Inversion}',
  '{LoRA}',
  '{text}',
  '{text:N}',
] as const

const TOKEN_RE =
  /\{(YYMMDD|order|order_num|line_id|character|take|scene_id|cut_id|project_id|project|Speaker Inversion|LoRA|text(?::(\d+))?)\}/g
const FORBIDDEN_RE = /[<>:"/\\|?*\x00-\x1f]/g
const SAMPLE_TEXT = 'え、なになに？'

export function renderFilenamePreview(template: string): string {
  const raw = template.trim() || DEFAULT_TAKE_TEMPLATE
  const withExt = raw.toLowerCase().endsWith('.wav') ? raw : `${raw}.wav`
  const stem = withExt.slice(0, -4).replace(TOKEN_RE, (_whole, key: string, width?: string) => {
    if (key.startsWith('text')) {
      const limit = Math.min(Number(width || 30), 60)
      return SAMPLE_TEXT.replace(FORBIDDEN_RE, '_').slice(0, limit)
    }
    const map: Record<string, string> = {
      YYMMDD: '261211',
      order: '0030',
      order_num: '30',
      line_id: '3',
      character: 'akari',
      take: 'take007',
      scene_id: 'S01',
      cut_id: 'C02',
      project_id: 'p001',
      project: '朝の公園',
      'Speaker Inversion': '',
      LoRA: '',
    }
    return map[key] ?? ''
  })
  const clean = stem.replace(FORBIDDEN_RE, '_').replace(/\s+/g, ' ').trim().replace(/[. ]+$/, '') || 'take'
  return `${clean}.wav`
}

type Props = {
  settings: Settings
  onChange: (changes: Partial<Settings>) => void
}

export function FileNameSection({ settings, onChange }: Props) {
  const { t } = useI18n()
  const savedTake = settings.take_filename_template ?? DEFAULT_TAKE_TEMPLATE
  const [takeDraft, setTakeDraft] = useState(savedTake)
  const takeInputRef = useRef<HTMLInputElement>(null)

  const hasExportSetting = 'export_filename_template' in settings
  const savedExport = settings.export_filename_template ?? ''
  const [exportDraft, setExportDraft] = useState(savedExport)
  const exportInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    setTakeDraft(savedTake)
  }, [savedTake])

  useEffect(() => {
    setExportDraft(savedExport)
  }, [savedExport])

  const commitTake = (next: string) => {
    const trimmed = next.trim()
    const value = trimmed || DEFAULT_TAKE_TEMPLATE
    setTakeDraft(value)
    if (value !== savedTake) onChange({ take_filename_template: value })
  }

  const insertPlaceholder = (
    placeholder: string,
    draft: string,
    input: HTMLInputElement | null,
    apply: (next: string) => void,
  ) => {
    const insertText = placeholder === '{text:N}' ? '{text:12}' : placeholder
    const start = input?.selectionStart ?? draft.length
    const end = input?.selectionEnd ?? draft.length
    const next = `${draft.slice(0, start)}${insertText}${draft.slice(end)}`
    apply(next)
  }

  const missingTakeToken = !takeDraft.includes('{take}')
  const isTakeDefault = takeDraft === DEFAULT_TAKE_TEMPLATE
  const exportSameAsTake = !hasExportSetting || savedExport === ''

  const toggleExportSame = (same: boolean) => {
    if (!hasExportSetting) return
    if (same) {
      setExportDraft('')
      onChange({ export_filename_template: '' })
    } else {
      const initial = savedTake || DEFAULT_TAKE_TEMPLATE
      setExportDraft(initial)
      onChange({ export_filename_template: initial })
    }
  }

  const commitExport = (next: string) => {
    if (!hasExportSetting) return
    const trimmed = next.trim()
    setExportDraft(trimmed)
    if (trimmed !== savedExport) onChange({ export_filename_template: trimmed })
  }

  return (
    <section id="s-files" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.files.title')}</h2>
      </div>
      <div className="settings-rows">
        <div className="settings-row">
          <div className="settings-label">
            <label htmlFor="take-filename-template">{t('settings.files.takeTemplate')}</label>
            <small>{t('settings.files.takeTemplate.desc')}</small>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <input
                ref={takeInputRef}
                id="take-filename-template"
                type="text"
                autoComplete="off"
                className="settings-input mono"
                maxLength={300}
                value={takeDraft}
                onChange={(e) => setTakeDraft(e.target.value)}
                onBlur={(e) => commitTake(e.currentTarget.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') e.currentTarget.blur()
                }}
              />
              <button
                type="button"
                className="btn small"
                disabled={isTakeDefault}
                title={isTakeDefault ? t('settings.resetDefault.already') : undefined}
                onClick={() => commitTake(DEFAULT_TAKE_TEMPLATE)}
              >
                {t('settings.resetDefault')}
              </button>
            </div>
            <div className="settings-preview">
              {t('settings.files.preview', { name: renderFilenamePreview(takeDraft) })}
            </div>
            <p className={`settings-slot-note${missingTakeToken ? ' warn' : ''}`} role="status">
              {missingTakeToken ? t('settings.files.warnNoTake') : ''}
            </p>
            <div className="settings-chips" role="group" aria-label={t('settings.files.placeholders')}>
              {FILENAME_PLACEHOLDERS.map((placeholder) => {
                const key = placeholder.slice(1, -1)
                return (
                  <button
                    key={placeholder}
                    type="button"
                    className="settings-chip"
                    title={t(`settings.files.ph.${key}` as MessageKey)}
                    onClick={() =>
                      insertPlaceholder(placeholder, takeDraft, takeInputRef.current, commitTake)
                    }
                  >
                    {placeholder}
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.files.exportTemplate')}</span>
          </div>
          <div className="settings-control">
            <label className="settings-check-label">
              <input
                id="export-same-as-take"
                type="checkbox"
                checked={exportSameAsTake}
                disabled={!hasExportSetting}
                onChange={(e) => toggleExportSame(e.target.checked)}
              />
              <span>{t('settings.files.exportSameAsTake')}</span>
            </label>
            {!hasExportSetting && (
              <p className="muted" style={{ margin: 0, fontSize: '12px' }}>
                {t('settings.files.exportUnavailable')}
              </p>
            )}
            {hasExportSetting && !exportSameAsTake && (
              <>
                <div className="settings-inline">
                  <input
                    ref={exportInputRef}
                    id="export-filename-template"
                    type="text"
                    autoComplete="off"
                    className="settings-input mono"
                    maxLength={300}
                    aria-label={t('settings.files.exportTemplate')}
                    value={exportDraft}
                    onChange={(e) => setExportDraft(e.target.value)}
                    onBlur={(e) => commitExport(e.currentTarget.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') e.currentTarget.blur()
                    }}
                  />
                </div>
                <div className="settings-preview">
                  {t('settings.files.preview', { name: renderFilenamePreview(exportDraft) })}
                </div>
                <div className="settings-chips" role="group" aria-label={t('settings.files.placeholders')}>
                  {FILENAME_PLACEHOLDERS.map((placeholder) => {
                    const key = placeholder.slice(1, -1)
                    return (
                      <button
                        key={placeholder}
                        type="button"
                        className="settings-chip"
                        title={t(`settings.files.ph.${key}` as MessageKey)}
                        onClick={() =>
                          insertPlaceholder(placeholder, exportDraft, exportInputRef.current, commitExport)
                        }
                      >
                        {placeholder}
                      </button>
                    )
                  })}
                </div>
              </>
            )}
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.files.takeLocation')}</span>
            <small>{t('settings.files.takeLocation.desc')}</small>
          </div>
          <div className="settings-control">
            <span className="settings-path-readonly">{t('settings.files.takeLocation.pattern')}</span>
          </div>
        </div>
      </div>
    </section>
  )
}
