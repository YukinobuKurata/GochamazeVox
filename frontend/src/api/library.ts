import type {
  AudioAsset,
  AudioAssetScanResponse,
  AudioAssetVerifyResponse,
  AudioReuseLink,
  CharacterPreset,
  DialogueAssignment,
  LibraryAudioSearchResponse,
  ReuseCandidatesResponse,
} from '../types/api';
import { buildQuery, requestJson } from './http';

export const libraryApi = {
  searchLibraryAudio: (params?: {
    q?: string;
    character_id?: string | null;
    preset_id?: string | null;
    project_id?: string | null;
    exclude_project_id?: string | null;
    category?: string | null;
    tag?: string | null;
    emotion?: string | null;
    review_status?: string | null;
    adopted_only?: boolean;
    audio_kind?: 'all' | 'take' | 'variant';
    min_duration_ms?: number | null;
    max_duration_ms?: number | null;
    min_speed?: number | null;
    max_speed?: number | null;
    limit?: number;
    offset?: number;
  }, options?: { signal?: AbortSignal }) => {
    const url = `/api/v1/library/audio${buildQuery({
      q: params?.q,
      character_id: params?.character_id,
      preset_id: params?.preset_id,
      project_id: params?.project_id,
      exclude_project_id: params?.exclude_project_id,
      category: params?.category,
      tag: params?.tag,
      emotion: params?.emotion,
      review_status: params?.review_status,
      adopted_only: params?.adopted_only,
      audio_kind: params?.audio_kind,
      min_duration_ms: params?.min_duration_ms,
      max_duration_ms: params?.max_duration_ms,
      min_speed: params?.min_speed,
      max_speed: params?.max_speed,
      limit: params?.limit,
      offset: params?.offset,
    })}`;
    return options?.signal
      ? requestJson<LibraryAudioSearchResponse>(url, { signal: options.signal })
      : requestJson<LibraryAudioSearchResponse>(url);
  },
  findReuseCandidates: (
    dcId: string,
    opts?: { q?: string; same_character_only?: boolean; adopted_only?: boolean; limit?: number },
    options?: { signal?: AbortSignal },
  ) => {
    const url = `/api/v1/library/audio/candidates${buildQuery({
      dialogue_character_id: dcId,
      q: opts?.q,
      same_character_only: opts?.same_character_only,
      adopted_only: opts?.adopted_only,
      limit: opts?.limit,
    })}`;
    return options?.signal
      ? requestJson<ReuseCandidatesResponse>(url, { signal: options.signal })
      : requestJson<ReuseCandidatesResponse>(url);
  },
  listReuseLinks: (dcId: string) =>
    requestJson<AudioReuseLink[]>(`/api/v1/dialogue-characters/${dcId}/reuse-links`),
  applyAudioReuse: (
    dcId: string,
    body: { source_type: 'take' | 'variant' | 'asset'; source_id: string; notes?: string },
  ) =>
    requestJson<{ reuse_link: AudioReuseLink; dialogue_character: DialogueAssignment }>(
      `/api/v1/dialogue-characters/${dcId}/reuse-audio`,
      { method: 'POST', body: JSON.stringify(body) },
    ),
  clearAudioReuse: (dcId: string) =>
    requestJson<DialogueAssignment>(`/api/v1/dialogue-characters/${dcId}/reuse-audio`, {
      method: 'DELETE',
    }),
  listAudioAssets: (params?: {
    q?: string;
    character_id?: string | null;
    asset_type?: string | null;
    category?: string | null;
    missing_only?: boolean;
  }, options?: { signal?: AbortSignal }) => {
    const url = `/api/v1/audio-assets${buildQuery({
      q: params?.q,
      character_id: params?.character_id,
      asset_type: params?.asset_type,
      category: params?.category,
      missing_only: params?.missing_only ? true : undefined,
    })}`;
    return options?.signal
      ? requestJson<AudioAsset[]>(url, { signal: options.signal })
      : requestJson<AudioAsset[]>(url);
  },
  registerAudioAsset: (body: {
    file_path: string;
    character_id?: string | null;
    asset_type?: string;
    storage_mode?: 'reference' | 'managed';
    content_text?: string;
    category?: string;
    emotion?: string;
    acting_instruction?: string;
    source_info?: string;
    tags?: string[];
    notes?: string;
  }) =>
    requestJson<{
      asset: AudioAsset;
      duplicate_existing: Array<{ id: string; filename: string; file_path: string }>;
    }>('/api/v1/audio-assets', { method: 'POST', body: JSON.stringify(body) }),
  scanFolderAudioAssets: (body: {
    folder_path: string;
    character_id?: string | null;
    asset_type?: string;
    storage_mode?: 'reference' | 'managed';
    category?: string;
    recursive?: boolean;
    skip_duplicates?: boolean;
  }) =>
    requestJson<AudioAssetScanResponse>('/api/v1/audio-assets/scan-folder', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  verifyAudioAssets: () =>
    requestJson<AudioAssetVerifyResponse>('/api/v1/audio-assets/verify', { method: 'POST' }),
  promoteToReferenceAsset: (body: {
    source_type: 'take' | 'variant';
    source_id: string;
    storage_mode?: 'reference' | 'managed';
    apply_to_preset_id?: string | null;
    notes?: string;
  }) =>
    requestJson<{
      asset: AudioAsset;
      duplicate_existing: Array<{ id: string; filename: string; file_path: string }>;
      updated_preset: CharacterPreset | null;
    }>('/api/v1/audio-assets/promote', { method: 'POST', body: JSON.stringify(body) }),
  updateAudioAsset: (assetId: string, patch: Record<string, unknown>) =>
    requestJson<AudioAsset>(`/api/v1/audio-assets/${assetId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteAudioAsset: (assetId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/audio-assets/${assetId}`, { method: 'DELETE' }),
};
