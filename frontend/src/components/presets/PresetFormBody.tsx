import type { CSSProperties, Dispatch, SetStateAction } from 'react';
import { ChevronRight } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { CharacterPreset, DiagnosticsResponse, DictionaryInfo } from '../../types/api';
import { getModelPresetLabel } from '../../utils/format';
import { PresetAssetCards, type FallbackPickerState } from './PresetAssetCards';

interface PresetFormBodyProps {
  selectedPreset: CharacterPreset;
  form: Partial<CharacterPreset>;
  setForm: Dispatch<SetStateAction<Partial<CharacterPreset>>>;
  diagnostics: DiagnosticsResponse | null;
  availableDictionaries: DictionaryInfo[];
  pickingField: string | null;
  onNativePick: (field: 'ref_audio' | 'speaker_inversion' | 'lora' | 'thumbnail') => Promise<void>;
  onOpenRefAssetPicker: () => void;
  onOpenFallbackPicker: (picker: FallbackPickerState) => void;
}

export function PresetFormBody({
  selectedPreset,
  form,
  setForm,
  diagnostics,
  availableDictionaries,
  pickingField,
  onNativePick,
  onOpenRefAssetPicker,
  onOpenFallbackPicker,
}: PresetFormBodyProps) {
  const { locale, t, td } = useI18n();
  const defaultSpeedNum = Number(form.default_speed ?? 1.0);
  const speedSliderStyle = {
    '--attr-min': 0.6,
    '--attr-max': 1.6,
    '--control-value': Math.min(1.6, Math.max(0.6, defaultSpeedNum)),
  } as CSSProperties;

  return (
    <div className="scroll-area">
      {/* Card 1: Name & Model */}
      <div className="card">
        <div className="card-title">{t('presets.form.basicCardTitle')}</div>
        <div className="form-grid">
          <span className="form-label">{t('presets.form.presetName')}</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={form.name ?? ''}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
            />
            <label className="row" style={{ cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={Boolean(form.is_default)}
                onChange={(e) => setForm((f) => ({ ...f, is_default: e.target.checked }))}
              />
              {t('common.default')}
            </label>
          </div>

          <span className="form-label">{t('presets.form.baseModel')}</span>
          <div className="row">
            <select
              style={{ flex: 1 }}
              value={form.base_model ?? ''}
              onChange={(e) => {
                const chosen = e.target.value;
                const presetMeta = diagnostics?.known_models.find((m) => m.id === chosen);
                setForm((f) => ({
                  ...f,
                  base_model: chosen,
                  model_precision: presetMeta?.recommended_precision ?? f.model_precision,
                }));
              }}
            >
              {(diagnostics?.known_models ?? []).map((m) => (
                <option key={m.id} value={m.id}>
                  {t('presets.form.modelOption', {
                    label: getModelPresetLabel(m.id, m.label, locale),
                    id: m.id,
                    vram: m.vram_estimate_gib,
                  })}
                </option>
              ))}
              {!(diagnostics?.known_models ?? []).some((m) => m.id === form.base_model) &&
                form.base_model && (
                  <option value={form.base_model}>{form.base_model}</option>
                )}
            </select>
            <select
              value={form.model_precision ?? 'fp32'}
              onChange={(e) => setForm((f) => ({ ...f, model_precision: e.target.value }))}
            >
              <option value="fp32">{t('presets.form.precisionFp32')}</option>
              <option value="bf16">{t('presets.form.precisionBf16')}</option>
            </select>
          </div>
        </div>
      </div>

      {/* Cards 2 & 2.5: Speaker Mode, Reference Audio, Speaker Inversion, LoRA */}
      <PresetAssetCards
        selectedPreset={selectedPreset}
        form={form}
        setForm={setForm}
        pickingField={pickingField}
        onNativePick={onNativePick}
        onOpenRefAssetPicker={onOpenRefAssetPicker}
        onOpenFallbackPicker={onOpenFallbackPicker}
      />

      {/* Card 3: Caption & Default Speed */}
      <div className="card">
        <div className="card-title">{t('presets.form.voiceCardTitle')}</div>
        <div className="form-grid">
          <span className="form-label">{t('presets.form.baseCaption')}</span>
          <div>
            <textarea
              rows={2}
              style={{ width: '100%' }}
              value={form.base_caption ?? ''}
              onChange={(e) => setForm((f) => ({ ...f, base_caption: e.target.value }))}
              placeholder={t('presets.form.baseCaptionPlaceholder')}
            />
            <div className="emoji-strip">
              {(diagnostics?.style_emojis ?? []).map((em) => {
                const emLabel = td(`emoji.${em.emoji}.label`, em.label);
                const emDesc = td(`emoji.${em.emoji}.desc`, em.description);
                return (
                  <button
                    key={em.emoji}
                    type="button"
                    className="emoji-btn"
                    title={t('presets.form.emojiTitle', { label: emLabel, desc: emDesc })}
                    onClick={() =>
                      setForm((f) => ({
                        ...f,
                        base_caption: `${f.base_caption ?? ''}${em.emoji}`,
                      }))
                    }
                  >
                    {em.emoji} {emLabel}
                  </button>
                );
              })}
            </div>
          </div>

          <span className="form-label">{t('presets.form.durationMode')}</span>
          <div>
            <select
              value={form.duration_mode ?? 'auto'}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  duration_mode: e.target.value as 'auto' | 'speed' | 'seconds',
                }))
              }
            >
              <option value="auto">{t('presets.form.durationModeAuto')}</option>
              <option value="speed">{t('presets.form.durationModeSpeed')}</option>
              <option value="seconds">{t('presets.form.durationModeSeconds')}</option>
            </select>
            <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
              {t('presets.form.durationModeNote')}
            </div>
          </div>

          {(form.duration_mode ?? 'auto') !== 'seconds' && (
            <>
              <span className="form-label">{t('presets.form.defaultSpeed')}</span>
              <div className="row">
                <input
                  type="range"
                  className="studio-range"
                  min="0.6"
                  max="1.6"
                  step="0.05"
                  value={defaultSpeedNum}
                  style={{ ...speedSliderStyle, maxWidth: 200 }}
                  onChange={(e) =>
                    setForm((f) => ({
                      ...f,
                      default_speed: Number(e.target.value) || 1.0,
                    }))
                  }
                />
                <input
                  type="number"
                  step="0.05"
                  min="0.5"
                  max="2.0"
                  style={{ width: 68 }}
                  value={form.default_speed ?? 1.0}
                  onChange={(e) =>
                    setForm((f) => ({
                      ...f,
                      default_speed: Number(e.target.value) || 1.0,
                    }))
                  }
                />
                <span className="muted" style={{ fontSize: 11.5 }}>
                  {t('presets.form.defaultSpeedHint')}
                </span>
              </div>
            </>
          )}

          {form.duration_mode === 'seconds' && (
            <>
              <span className="form-label">{t('presets.form.targetSeconds')}</span>
              <div className="row">
                <input
                  type="number"
                  step="0.1"
                  min="0.5"
                  max="25.0"
                  style={{ width: 90 }}
                  placeholder={t('presets.form.targetSecondsPlaceholder')}
                  value={form.target_seconds ?? ''}
                  onChange={(e) =>
                    setForm((f) => ({
                      ...f,
                      target_seconds: e.target.value ? Number(e.target.value) : null,
                    }))
                  }
                />
                <span className="muted" style={{ fontSize: 11.5 }}>
                  {t('presets.form.targetSecondsHint')}
                </span>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Card 3.5: Character/Preset Dictionary Assignment (Policy 2) */}
      <div className="card">
        <div className="card-title">{t('presets.form.dictCardTitle')}</div>
        <div style={{ display: 'grid', gap: 5 }}>
          <div className="muted" style={{ fontSize: 11 }}>
            {t('presets.form.dictNote')}
          </div>
          {availableDictionaries.filter((d) => d.scope === 'character' || d.scope === 'domain')
            .length === 0 ? (
            <div className="muted" style={{ fontSize: 11.5 }}>
              {t('presets.form.dictEmpty')}
            </div>
          ) : (
            <div className="row-wrap" style={{ gap: 8 }}>
              {availableDictionaries
                .filter((d) => d.scope === 'character' || d.scope === 'domain')
                .map((d) => {
                  const selectedIds = form.dictionary_ids ?? [];
                  const checked = selectedIds.includes(d.id);
                  return (
                    <label
                      key={d.id}
                      className={`badge ${checked ? 'badge-info' : 'badge-muted'}`}
                      style={{ cursor: 'pointer', padding: '4px 8px' }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        style={{ margin: 0 }}
                        onChange={(e) =>
                          setForm((f) => {
                            const cur = f.dictionary_ids ?? [];
                            return {
                              ...f,
                              dictionary_ids: e.target.checked
                                ? Array.from(new Set([...cur, d.id]))
                                : cur.filter((id) => id !== d.id),
                            };
                          })
                        }
                      />
                      {d.name} (
                      {d.scope === 'character'
                        ? t('presets.form.dictScopeCharacter')
                        : t('presets.form.dictScopeDomain')}
                      )
                    </label>
                  );
                })}
            </div>
          )}
        </div>
      </div>

      {/* Card 4: Native <details> Advanced Settings */}
      <details className="studio-details">
        <summary>
          <span>{t('presets.form.advancedSummary')}</span>
          <span className="row" style={{ gap: 6 }}>
            <span className="mono muted" style={{ fontWeight: 500, fontSize: 11 }}>
              steps={Number(form.inference_params?.num_steps ?? 40)} /{' '}
              {String(form.inference_params?.t_schedule_mode ?? 'linear')}
            </span>
            <span className="details-chevron" aria-hidden="true">
              <ChevronRight size={15} />
            </span>
          </span>
        </summary>
        <div className="studio-details-body">
          <div className="form-grid">
            <span className="form-label">num_steps</span>
            <input
              type="number"
              min="1"
              max="100"
              style={{ width: 90 }}
              value={Number(form.inference_params?.num_steps ?? 40)}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  inference_params: {
                    ...(f.inference_params ?? {}),
                    num_steps: Number(e.target.value) || 40,
                  },
                }))
              }
            />
            <span className="form-label">CFG (text / caption / speaker)</span>
            <div className="row-wrap">
              <input
                type="number"
                step="0.5"
                style={{ width: 72 }}
                aria-label="CFG text"
                value={Number(form.inference_params?.cfg_scale_text ?? 3.0)}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    inference_params: {
                      ...(f.inference_params ?? {}),
                      cfg_scale_text: Number(e.target.value),
                    },
                  }))
                }
              />
              <input
                type="number"
                step="0.5"
                style={{ width: 72 }}
                aria-label="CFG caption"
                value={Number(form.inference_params?.cfg_scale_caption ?? 3.0)}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    inference_params: {
                      ...(f.inference_params ?? {}),
                      cfg_scale_caption: Number(e.target.value),
                    },
                  }))
                }
              />
              <input
                type="number"
                step="0.5"
                style={{ width: 72 }}
                aria-label="CFG speaker"
                value={Number(form.inference_params?.cfg_scale_speaker ?? 5.0)}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    inference_params: {
                      ...(f.inference_params ?? {}),
                      cfg_scale_speaker: Number(e.target.value),
                    },
                  }))
                }
              />
            </div>
            <span className="form-label">t_schedule_mode</span>
            <select
              value={String(form.inference_params?.t_schedule_mode ?? 'linear')}
              onChange={(e) =>
                setForm((f) => ({
                  ...f,
                  inference_params: {
                    ...(f.inference_params ?? {}),
                    t_schedule_mode: e.target.value,
                  },
                }))
              }
            >
              <option value="linear">{t('presets.form.scheduleLinear')}</option>
              <option value="sway">{t('presets.form.scheduleSway')}</option>
            </select>
          </div>
        </div>
      </details>
    </div>
  );
}
