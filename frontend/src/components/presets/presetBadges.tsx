import { translate, type Locale } from '../../i18n';
import type { AssetCheckStatus, CharacterPreset, LoraCompatStatus } from '../../types/api';

export interface SpeakerModeCardMeta {
  value: CharacterPreset['speaker_mode'];
  title: string;
  desc: string;
}

export function getSpeakerModeCards(locale: Locale = 'ja'): SpeakerModeCardMeta[] {
  return [
    {
      value: 'ref_wav',
      title: translate(locale, 'presets.modeCard.ref_wav.title'),
      desc: translate(locale, 'presets.modeCard.ref_wav.desc'),
    },
    {
      value: 'ref_wavs',
      title: translate(locale, 'presets.modeCard.ref_wavs.title'),
      desc: translate(locale, 'presets.modeCard.ref_wavs.desc'),
    },
    {
      value: 'ref_embed',
      title: translate(locale, 'presets.modeCard.ref_embed.title'),
      desc: translate(locale, 'presets.modeCard.ref_embed.desc'),
    },
    {
      value: 'no_ref',
      title: translate(locale, 'presets.modeCard.no_ref.title'),
      desc: translate(locale, 'presets.modeCard.no_ref.desc'),
    },
    {
      value: 'ref_latent',
      title: translate(locale, 'presets.modeCard.ref_latent.title'),
      desc: translate(locale, 'presets.modeCard.ref_latent.desc'),
    },
    {
      value: 'ref_latents',
      title: translate(locale, 'presets.modeCard.ref_latents.title'),
      desc: translate(locale, 'presets.modeCard.ref_latents.desc'),
    },
  ];
}

export const SPEAKER_MODE_CARDS: SpeakerModeCardMeta[] = getSpeakerModeCards('ja');

export function renderAssetStatusBadge(
  status: AssetCheckStatus | undefined,
  currentValue: string | null | undefined,
  savedValue: string | null | undefined,
  kind: 'audio' | 'speaker_inversion' | 'lora',
  locale: Locale = 'ja',
) {
  const cur = (currentValue ?? '').trim();
  const saved = (savedValue ?? '').trim();
  if (!cur) {
    const tip =
      kind === 'lora'
        ? translate(locale, 'presets.badge.unsetTipLora')
        : kind === 'speaker_inversion'
          ? translate(locale, 'presets.badge.unsetTipSi')
          : translate(locale, 'presets.badge.unsetTipAudio');
    return (
      <span className="badge badge-muted" title={tip}>
        {translate(locale, 'common.unset')}
      </span>
    );
  }
  if (cur !== saved) {
    return (
      <span className="badge badge-info" title={translate(locale, 'presets.badge.unsavedTip')}>
        {translate(locale, 'presets.badge.unsaved')}
      </span>
    );
  }
  if (status === 'ok') {
    const label =
      kind === 'lora'
        ? translate(locale, 'presets.badge.okLora')
        : translate(locale, 'presets.badge.okFile');
    const tip =
      kind === 'lora'
        ? translate(locale, 'presets.badge.okTipLora')
        : translate(locale, 'presets.badge.okTipFile');
    return (
      <span className="badge badge-ok" title={tip}>
        {label}
      </span>
    );
  }
  if (status === 'invalid_format') {
    return (
      <span
        className="badge badge-danger"
        title={translate(locale, 'presets.badge.invalidFormatTip')}
      >
        {translate(locale, 'presets.badge.invalidFormat')}
      </span>
    );
  }
  return (
    <span className="badge badge-danger" title={translate(locale, 'presets.badge.missingTip')}>
      {translate(locale, 'presets.badge.missing')}
    </span>
  );
}

export function renderLoraStatusBadge(
  fileStatus: AssetCheckStatus | undefined,
  compat: LoraCompatStatus | undefined,
  currentValue: string | null | undefined,
  savedValue: string | null | undefined,
  enabled: boolean,
  locale: Locale = 'ja',
) {
  const cur = (currentValue ?? '').trim();
  if (!cur) {
    return (
      <span
        className="badge badge-muted"
        title={translate(locale, 'presets.badge.unsetTipLora')}
      >
        {translate(locale, 'common.unset')}
      </span>
    );
  }
  if (!enabled) {
    return (
      <span className="badge badge-muted" title={translate(locale, 'presets.badge.loraOffTip')}>
        {translate(locale, 'presets.badge.loraOff')}
      </span>
    );
  }
  if (cur !== (savedValue ?? '').trim()) {
    return (
      <span
        className="badge badge-info"
        title={translate(locale, 'presets.badge.loraUnsavedTip')}
      >
        {translate(locale, 'presets.badge.unsaved')}
      </span>
    );
  }
  if (compat === 'mismatch') {
    return (
      <span
        className="badge badge-danger"
        title={translate(locale, 'presets.badge.loraMismatchTip')}
      >
        {translate(locale, 'presets.badge.loraMismatch')}
      </span>
    );
  }
  return renderAssetStatusBadge(fileStatus, currentValue, savedValue, 'lora', locale);
}
