import type { Dispatch, SetStateAction } from 'react';
import { FolderOpen, FolderSearch, Library, X } from 'lucide-react';
import type { CharacterPreset } from '../../types/api';
import { RECOMMENDED_SMALL_MODEL, inferIrodoriModelFamily } from '../../utils/format';
import {
  SPEAKER_MODE_CARDS,
  renderAssetStatusBadge,
  renderLoraStatusBadge,
} from './presetBadges';

export interface FallbackPickerState {
  field: 'ref_audio' | 'speaker_inversion' | 'lora' | 'thumbnail';
  kind: 'audio' | 'speaker_inversion' | 'lora' | 'image';
  title: string;
}

interface PresetAssetCardsProps {
  selectedPreset: CharacterPreset;
  form: Partial<CharacterPreset>;
  setForm: Dispatch<SetStateAction<Partial<CharacterPreset>>>;
  pickingField: string | null;
  onNativePick: (field: 'ref_audio' | 'speaker_inversion' | 'lora' | 'thumbnail') => Promise<void>;
  onOpenRefAssetPicker: () => void;
  onOpenFallbackPicker: (picker: FallbackPickerState) => void;
}

export function PresetAssetCards({
  selectedPreset,
  form,
  setForm,
  pickingField,
  onNativePick,
  onOpenRefAssetPicker,
  onOpenFallbackPicker,
}: PresetAssetCardsProps) {
  const formModelFamily = inferIrodoriModelFamily(form.base_model ?? '');
  const savedModelFamily = inferIrodoriModelFamily(selectedPreset.base_model ?? '');
  const loraPathUnchanged =
    (form.lora_adapter_path ?? '') === (selectedPreset.lora_adapter_path ?? '');
  const showLoraMismatchBanner =
    Boolean(form.lora_adapter_path) &&
    form.lora_enabled !== false &&
    loraPathUnchanged &&
    (selectedPreset.file_checks.lora_compat_status === 'mismatch' ||
      (formModelFamily !== 'unknown' &&
        savedModelFamily !== 'unknown' &&
        formModelFamily !== savedModelFamily &&
        selectedPreset.file_checks.lora_compat_status === 'ok'));

  const siPathUnchanged =
    (form.speaker_inversion_path ?? '') === (selectedPreset.speaker_inversion_path ?? '');
  const showSiMismatchBanner =
    form.speaker_mode === 'ref_embed' &&
    Boolean(form.speaker_inversion_path) &&
    siPathUnchanged &&
    (selectedPreset.file_checks.speaker_inversion_compat_status === 'mismatch' ||
      (formModelFamily !== 'unknown' &&
        savedModelFamily !== 'unknown' &&
        formModelFamily !== savedModelFamily &&
        selectedPreset.file_checks.speaker_inversion_compat_status === 'ok'));

  return (
    <>
      {/* Card 2: Speaker Mode & Reference Assets (LoRA is separated into Card 2.5) */}
      <div className="card">
        <div className="card-title">
          <span>話者指定方式・参照素材（Windows エクスプローラー選択対応）</span>
        </div>

        <div style={{ marginBottom: 12 }}>
          <div className="mode-card-grid">
            {SPEAKER_MODE_CARDS.map((card) => (
              <button
                key={card.value}
                type="button"
                className={`mode-card ${form.speaker_mode === card.value ? 'active' : ''}`}
                onClick={() => setForm((f) => ({ ...f, speaker_mode: card.value }))}
              >
                <span className="mode-card-title">{card.title}</span>
                <span className="mode-card-desc">{card.desc}</span>
              </button>
            ))}
          </div>
          <div className="muted" style={{ fontSize: 11, marginTop: 5 }}>
            ※ Irodori-TTS 公式仕様により、参照音声・Speaker Inversion・Latent・参照なしは排他選択です（LoRA は下の独立カードで併用 ON/OFF を切り替えます）。
          </div>
        </div>

        {showSiMismatchBanner && (
          <div className="callout-danger" role="alert">
            <div>
              <strong>Speaker Inversion とベースモデルの系統が一致していません。</strong>
              Small 用 SI（768次元）と Large モデル（1280次元）は併用できません。
            </div>
            <div className="row-wrap" style={{ marginTop: 6 }}>
              <button
                type="button"
                className="small"
                onClick={() =>
                  setForm((f) => ({
                    ...f,
                    base_model: RECOMMENDED_SMALL_MODEL,
                    model_precision: 'fp32',
                  }))
                }
              >
                ベースモデルを v4.1 Small に合わせる
              </button>
              <button
                type="button"
                className="small"
                onClick={() => setForm((f) => ({ ...f, speaker_mode: 'ref_wav' }))}
              >
                話者指定を「参照音声 (単一WAV)」に変更
              </button>
            </div>
          </div>
        )}

        <div className="form-grid">
          {/* Reference Audio */}
          <span className="form-label">参照音声ファイル</span>
          <div>
            <div className="row">
              <input
                style={{ flex: 1 }}
                value={(form.ref_audio_paths ?? []).join('; ')}
                onChange={(e) =>
                  setForm((f) => ({
                    ...f,
                    ref_audio_paths: e.target.value
                      .split(';')
                      .map((s) => s.trim())
                      .filter(Boolean),
                  }))
                }
                placeholder="参照音声 WAV/FLAC のパス（複数時はセミコロン区切り）"
              />
              <button
                type="button"
                className="small primary"
                disabled={pickingField !== null}
                title="Windows ファイルエクスプローラーで参照音声を選択"
                onClick={() => void onNativePick('ref_audio')}
              >
                <FolderOpen size={12} /> {pickingField === 'ref_audio' ? '選択中...' : '参照...'}
              </button>
              <button
                type="button"
                className="small"
                title="音声素材台帳（Audio Assets）から参照音声を選択"
                onClick={onOpenRefAssetPicker}
              >
                <Library size={12} /> 台帳から選択
              </button>
              <button
                type="button"
                className="small icon-btn"
                title="アプリ内ファイルブラウザで選択"
                aria-label="アプリ内ファイルブラウザで参照音声を選択"
                onClick={() =>
                  onOpenFallbackPicker({
                    field: 'ref_audio',
                    kind: 'audio',
                    title: '参照音声ファイルを選択',
                  })
                }
              >
                <FolderSearch size={12} />
              </button>
              {renderAssetStatusBadge(
                selectedPreset.file_checks.ref_audio_status,
                (form.ref_audio_paths ?? []).join('; '),
                (selectedPreset.ref_audio_paths ?? []).join('; '),
                'audio',
              )}
            </div>
          </div>

          {/* Speaker Inversion */}
          <span className="form-label">Speaker Inversion</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={form.speaker_inversion_path ?? ''}
              onChange={(e) =>
                setForm((f) => ({ ...f, speaker_inversion_path: e.target.value || null }))
              }
              placeholder="任意：.speaker.safetensors ファイルパス"
            />
            <button
              type="button"
              className="small"
              disabled={pickingField !== null}
              title="Windows ファイルエクスプローラーで .speaker.safetensors を選択"
              onClick={() => void onNativePick('speaker_inversion')}
            >
              <FolderOpen size={12} />{' '}
              {pickingField === 'speaker_inversion' ? '選択中...' : '参照...'}
            </button>
            <button
              type="button"
              className="small icon-btn"
              title="アプリ内ファイルブラウザで選択"
              aria-label="アプリ内ファイルブラウザで Speaker Inversion を選択"
              onClick={() =>
                onOpenFallbackPicker({
                  field: 'speaker_inversion',
                  kind: 'speaker_inversion',
                  title: 'Speaker Inversion (.speaker.safetensors) を選択',
                })
              }
            >
              <FolderSearch size={12} />
            </button>
            {form.speaker_inversion_path && (
              <button
                type="button"
                className="small ghost icon-btn"
                title="設定をクリア"
                aria-label="Speaker Inversion をクリア"
                onClick={() => setForm((f) => ({ ...f, speaker_inversion_path: null }))}
              >
                <X size={12} />
              </button>
            )}
            {renderAssetStatusBadge(
              selectedPreset.file_checks.speaker_inversion_status,
              form.speaker_inversion_path,
              selectedPreset.speaker_inversion_path,
              'speaker_inversion',
            )}
          </div>
        </div>
      </div>

      {/* Card 2.5: Independent LoRA Adapter Card */}
      <div className="card">
        <div className="card-title">
          <span>LoRA アダプター（任意・話者指定とは独立して併用）</span>
          <label className="row" style={{ cursor: 'pointer', fontWeight: 600, fontSize: 12 }}>
            <input
              type="checkbox"
              checked={form.lora_enabled !== false}
              onChange={(e) => setForm((f) => ({ ...f, lora_enabled: e.target.checked }))}
            />
            このプリセットで LoRA を使う
          </label>
        </div>

        {showLoraMismatchBanner && (
          <div className="callout-danger" role="alert">
            <div>
              <strong>ベースモデルと LoRA の系統（Small / Large）が一致していません。</strong>
              このままでは生成時にエラーになります。
            </div>
            <div className="row-wrap" style={{ marginTop: 6 }}>
              <button
                type="button"
                className="small"
                onClick={() =>
                  setForm((f) => ({
                    ...f,
                    base_model: RECOMMENDED_SMALL_MODEL,
                    model_precision: 'fp32',
                  }))
                }
              >
                ベースモデルを v4.1 Small に合わせる
              </button>
              <button
                type="button"
                className="small"
                onClick={() => setForm((f) => ({ ...f, lora_enabled: false }))}
              >
                LoRA をオフにする（パスは保持）
              </button>
            </div>
          </div>
        )}

        <div className="form-grid">
          <span className="form-label">LoRA フォルダ</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={form.lora_adapter_path ?? ''}
              onChange={(e) =>
                setForm((f) => ({ ...f, lora_adapter_path: e.target.value || null }))
              }
              placeholder="任意：PEFT LoRA フォルダ（adapter_config.json を含む）"
            />
            <button
              type="button"
              className="small"
              disabled={pickingField !== null}
              title="Windows フォルダ選択ダイアログで LoRA フォルダを選択"
              onClick={() => void onNativePick('lora')}
            >
              <FolderOpen size={12} /> {pickingField === 'lora' ? '選択中...' : 'フォルダ...'}
            </button>
            <button
              type="button"
              className="small icon-btn"
              title="アプリ内ファイルブラウザで選択"
              aria-label="アプリ内ファイルブラウザで LoRA フォルダを選択"
              onClick={() =>
                onOpenFallbackPicker({
                  field: 'lora',
                  kind: 'lora',
                  title: 'PEFT LoRA アダプターディレクトリを選択',
                })
              }
            >
              <FolderSearch size={12} />
            </button>
            {form.lora_adapter_path && (
              <button
                type="button"
                className="small ghost icon-btn"
                title="設定をクリア"
                aria-label="LoRA アダプターをクリア"
                onClick={() => setForm((f) => ({ ...f, lora_adapter_path: null }))}
              >
                <X size={12} />
              </button>
            )}
            {renderLoraStatusBadge(
              selectedPreset.file_checks.lora_adapter_status,
              selectedPreset.file_checks.lora_compat_status,
              form.lora_adapter_path,
              selectedPreset.lora_adapter_path,
              form.lora_enabled !== false,
            )}
          </div>
        </div>
        <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>
          ※ LoRA がオンのときは「参照音声」や「Speaker Inversion」と併用されます。オフにするとパスを消さずに残したまま、ベースモデル＋話者指定のみで生成できます。
        </div>
      </div>
    </>
  );
}
