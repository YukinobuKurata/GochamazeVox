import type { PlayableAudioRef } from '../types/api';

export function mediaUrl(filePath: string): string {
  return `/api/v1/files/media?path=${encodeURIComponent(filePath)}`;
}

export function takeAudioUrl(takeId: string): string {
  return `/api/v1/takes/${encodeURIComponent(takeId)}/audio`;
}

export function variantAudioUrl(variantId: string): string {
  return `/api/v1/variants/${encodeURIComponent(variantId)}/audio`;
}

export function reusedAudioUrl(linkId: string): string {
  return `/api/v1/reused-audio/${encodeURIComponent(linkId)}/audio`;
}

export function audioAssetUrl(assetId: string): string {
  return `/api/v1/audio-assets/${encodeURIComponent(assetId)}/audio`;
}

export function audioStreamUrl(ref: PlayableAudioRef): string {
  if (ref.audioType === 'variant') return variantAudioUrl(ref.audioId);
  if (ref.audioType === 'reuse') return reusedAudioUrl(ref.audioId);
  return takeAudioUrl(ref.audioId);
}

export function audioWaveformUrl(ref: PlayableAudioRef, points = 160): string {
  const id = encodeURIComponent(ref.audioId);
  if (ref.audioType === 'variant') return `/api/v1/variants/${id}/waveform?points=${points}`;
  if (ref.audioType === 'reuse') return `/api/v1/reused-audio/${id}/waveform?points=${points}`;
  return `/api/v1/takes/${id}/waveform?points=${points}`;
}

export function assetWaveformUrl(assetId: string, points = 160): string {
  return `/api/v1/audio-assets/${encodeURIComponent(assetId)}/waveform?points=${points}`;
}
