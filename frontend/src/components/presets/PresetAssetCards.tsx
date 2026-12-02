import type { Dispatch, SetStateAction } from 'react';
import { FolderOpen, FolderSearch, Library, X } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { CharacterPreset } from '../../types/api';
import { RECOMMENDED_SMALL_MODEL, inferIrodoriModelFamily } from '../../utils/format';
import {
  getSpeakerModeCards,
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
  const { locale, t } = useI18n();
  const speakerModeCards = getSpeakerModeCards(locale);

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
          <span>{t('presets.assets.speakerCardTitle')}</span>
        </div>

        <div style={{ marginBottom: 12 }}>
          <div className="mode-card-grid">
            {speakerModeCards.map((card) => (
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
            {t('presets.assets.speakerModeNote')}
          </div>
        </div>

        {showSiMismatchBanner && (
          <div className="callout-danger" role="alert">
            <div>
              <strong>{t('presets.assets.siMismatchTitle')}</strong>
              {locale === 'en' ? ' ' : ''}
              {t('presets.assets.siMismatchDetail')}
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
                {t('presets.assets.fixSwitchToSmall')}
              </button>
              <button
                type="button"
                className="small"
                onClick={() => setForm((f) => ({ ...f, speaker_mode: 'ref_wav' }))}
              >
                {t('presets.assets.fixSwitchToRefWav')}
              </button>
            </div>
          </div>
        )}

        <div className="form-grid">
          {/* Reference Audio */}
          <span className="form-label">{t('presets.assets.refAudioLabel')}</span>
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
                placeholder={t('presets.assets.refAudioPlaceholder')}
              />
              <button
                type="button"
                className="small primary"
                disabled={pickingField !== null}
                title={t('presets.assets.pickRefAudioTitle')}
                onClick={() => void onNativePick('ref_audio')}
              >
                <FolderOpen size={12} />{' '}
                {pickingField === 'ref_audio'
                  ? t('presets.assets.picking')
                  : t('presets.assets.browseEllipsis')}
              </button>
              <button
                type="button"
                className="small"
                title={t('presets.assets.pickFromLedgerTitle')}
                onClick={onOpenRefAssetPicker}
              >
                <Library size={12} /> {t('presets.assets.pickFromLedger')}
              </button>
              <button
                type="button"
                className="small icon-btn"
                title={t('presets.assets.inAppBrowserTitle')}
                aria-label={t('presets.assets.inAppRefAudioAria')}
                onClick={() =>
                  onOpenFallbackPicker({
                    field: 'ref_audio',
                    kind: 'audio',
                    title: t('presets.dialog.pickRefAudio'),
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
                locale,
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
              placeholder={t('presets.assets.siPlaceholder')}
            />
            <button
              type="button"
              className="small"
              disabled={pickingField !== null}
              title={t('presets.assets.pickSiTitle')}
              onClick={() => void onNativePick('speaker_inversion')}
            >
              <FolderOpen size={12} />{' '}
              {pickingField === 'speaker_inversion'
                ? t('presets.assets.picking')
                : t('presets.assets.browseEllipsis')}
            </button>
            <button
              type="button"
              className="small icon-btn"
              title={t('presets.assets.inAppBrowserTitle')}
              aria-label={t('presets.assets.inAppSiAria')}
              onClick={() =>
                onOpenFallbackPicker({
                  field: 'speaker_inversion',
                  kind: 'speaker_inversion',
                  title: t('presets.dialog.pickSpeakerInversion'),
                })
              }
            >
              <FolderSearch size={12} />
            </button>
            {form.speaker_inversion_path && (
              <button
                type="button"
                className="small ghost icon-btn"
                title={t('presets.assets.clearSettingTitle')}
                aria-label={t('presets.assets.clearSiAria')}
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
              locale,
            )}
          </div>
        </div>
      </div>

      {/* Card 2.5: Independent LoRA Adapter Card */}
      <div className="card">
        <div className="card-title">
          <span>{t('presets.assets.loraCardTitle')}</span>
          <label className="row" style={{ cursor: 'pointer', fontWeight: 600, fontSize: 12 }}>
            <input
              type="checkbox"
              checked={form.lora_enabled !== false}
              onChange={(e) => setForm((f) => ({ ...f, lora_enabled: e.target.checked }))}
            />
            {t('presets.assets.useLoraLabel')}
          </label>
        </div>

        {showLoraMismatchBanner && (
          <div className="callout-danger" role="alert">
            <div>
              <strong>{t('presets.assets.loraMismatchTitle')}</strong>
              {locale === 'en' ? ' ' : ''}
              {t('presets.assets.loraMismatchDetail')}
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
                {t('presets.assets.fixSwitchToSmall')}
              </button>
              <button
                type="button"
                className="small"
                onClick={() => setForm((f) => ({ ...f, lora_enabled: false }))}
              >
                {t('presets.assets.fixDisableLora')}
              </button>
            </div>
          </div>
        )}

        <div className="form-grid">
          <span className="form-label">{t('presets.assets.loraFolderLabel')}</span>
          <div className="row">
            <input
              style={{ flex: 1 }}
              value={form.lora_adapter_path ?? ''}
              onChange={(e) =>
                setForm((f) => ({ ...f, lora_adapter_path: e.target.value || null }))
              }
              placeholder={t('presets.assets.loraPlaceholder')}
            />
            <button
              type="button"
              className="small"
              disabled={pickingField !== null}
              title={t('presets.assets.pickLoraTitle')}
              onClick={() => void onNativePick('lora')}
            >
              <FolderOpen size={12} />{' '}
              {pickingField === 'lora'
                ? t('presets.assets.picking')
                : t('presets.assets.folderEllipsis')}
            </button>
            <button
              type="button"
              className="small icon-btn"
              title={t('presets.assets.inAppBrowserTitle')}
              aria-label={t('presets.assets.inAppLoraAria')}
              onClick={() =>
                onOpenFallbackPicker({
                  field: 'lora',
                  kind: 'lora',
                  title: t('presets.dialog.pickLoraDir'),
                })
              }
            >
              <FolderSearch size={12} />
            </button>
            {form.lora_adapter_path && (
              <button
                type="button"
                className="small ghost icon-btn"
                title={t('presets.assets.clearSettingTitle')}
                aria-label={t('presets.assets.clearLoraAria')}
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
              locale,
            )}
          </div>
        </div>
        <div className="muted" style={{ fontSize: 11, marginTop: 6 }}>
          {t('presets.assets.loraNote')}
        </div>
      </div>
    </>
  );
}
