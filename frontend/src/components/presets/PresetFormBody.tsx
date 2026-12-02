import type { CSSProperties, Dispatch, SetStateAction } from 'react';
import { ChevronRight } from 'lucide-react';
import type { CharacterPreset, DiagnosticsResponse, DictionaryInfo } from '../../types/api';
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
        <div className="card-title">基本情報・ベースモデル</div>
        <div className="form-grid">
          <span className="form-label">プリセット名</span>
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
              既定
            </label>
          </div>

          <span className="form-label">ベースモデル</span>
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
                  {m.label}（{m.id} / 目安 {m.vram_estimate_gib}GiB）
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
              <option value="fp32">FP32（通常版推奨）</option>
              <option value="bf16">BF16（INT8推奨）</option>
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
        <div className="card-title">声質・演技設定（基本 Caption・話速）</div>
        <div className="form-grid">
          <span className="form-label">基本 Caption</span>
          <div>
            <textarea
              rows={2}
              style={{ width: '100%' }}
              value={form.base_caption ?? ''}
              onChange={(e) => setForm((f) => ({ ...f, base_caption: e.target.value }))}
              placeholder="例：明るく親しみやすい声。知的で自然な話し方。"
            />
            <div className="emoji-strip">
              {(diagnostics?.style_emojis ?? []).map((em) => (
                <button
                  key={em.emoji}
                  type="button"
                  className="emoji-btn"
                  title={`${em.label}（${em.description}）`}
                  onClick={() =>
                    setForm((f) => ({
                      ...f,
                      base_caption: `${f.base_caption ?? ''}${em.emoji}`,
                    }))
                  }
                >
                  {em.emoji} {em.label}
                </button>
              ))}
            </div>
          </div>

          <span className="form-label">既定の長さ制御</span>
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
              <option value="auto">自動（モデル推定・推奨）</option>
              <option value="speed">生成時話速倍率 (duration_scale)</option>
              <option value="seconds">生成時目標音声長（秒で固定）</option>
            </select>
            <div className="muted" style={{ fontSize: 11, marginTop: 3 }}>
              ※ 生成時の話速倍率と目標秒数は排他設定です（生成後の FFmpeg 話速加工とは別管理）。
            </div>
          </div>

          {(form.duration_mode ?? 'auto') !== 'seconds' && (
            <>
              <span className="form-label">既定の話速倍率</span>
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
                  （1.00 = 標準 / 1.15 = やや速い）
                </span>
              </div>
            </>
          )}

          {form.duration_mode === 'seconds' && (
            <>
              <span className="form-label">既定の目標音声長（秒）</span>
              <div className="row">
                <input
                  type="number"
                  step="0.1"
                  min="0.5"
                  max="25.0"
                  style={{ width: 90 }}
                  placeholder="例: 3.5"
                  value={form.target_seconds ?? ''}
                  onChange={(e) =>
                    setForm((f) => ({
                      ...f,
                      target_seconds: e.target.value ? Number(e.target.value) : null,
                    }))
                  }
                />
                <span className="muted" style={{ fontSize: 11.5 }}>
                  秒（極端に短い／長い指定は読み飛ばし・繰り返しの原因になります）
                </span>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Card 3.5: Character/Preset Dictionary Assignment (Policy 2) */}
      <div className="card">
        <div className="card-title">このプリセットで使用する読み上げ辞書（キャラ専用・分野別）</div>
        <div style={{ display: 'grid', gap: 5 }}>
          <div className="muted" style={{ fontSize: 11 }}>
            ※ 共通辞書（global）は常に有効です。チェックした辞書がこのプリセットの音声生成時に追加適用されます。
          </div>
          {availableDictionaries.filter((d) => d.scope === 'character' || d.scope === 'domain')
            .length === 0 ? (
            <div className="muted" style={{ fontSize: 11.5 }}>
              割当可能なキャラ専用・分野別辞書はまだありません（「読み上げ辞書」タブで作成できます）。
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
                      {d.name} ({d.scope === 'character' ? 'キャラ専用' : '分野別'})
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
          <span>詳細設定（CFG・ステップ数・スケジュール）</span>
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
              <option value="linear">linear（標準）</option>
              <option value="sway">sway（低ステップ向け）</option>
            </select>
          </div>
        </div>
      </details>
    </div>
  );
}
