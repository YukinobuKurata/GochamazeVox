import type { Character, CharacterPreset } from '../types/api';
import { requestJson } from './http';

export const charactersApi = {
  listCharacters: (opts?: { includeArchived?: boolean; includeSystem?: boolean }) => {
    const params = new URLSearchParams();
    if (opts?.includeArchived) params.set('include_archived', 'true');
    if (opts?.includeSystem) params.set('include_system', 'true');
    const qs = params.toString();
    return requestJson<Character[]>(`/api/v1/characters${qs ? `?${qs}` : ''}`);
  },
  createCharacter: (body: { slug: string; name: string; thumbnail_path?: string | null; description?: string }) =>
    requestJson<Character>('/api/v1/characters', { method: 'POST', body: JSON.stringify(body) }),
  updateCharacter: (id: string, patch: Record<string, unknown>) =>
    requestJson<Character>(`/api/v1/characters/${id}`, { method: 'PATCH', body: JSON.stringify(patch) }),
  reorderCharacters: (character_ids: string[]) =>
    requestJson<Character[]>('/api/v1/characters/reorder', {
      method: 'POST',
      body: JSON.stringify({ character_ids }),
    }),
  createPreset: (characterId: string, body: Record<string, unknown>) =>
    requestJson<CharacterPreset>(`/api/v1/characters/${characterId}/presets`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updatePreset: (presetId: string, patch: Record<string, unknown>) =>
    requestJson<CharacterPreset>(`/api/v1/presets/${presetId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  duplicatePreset: (presetId: string) =>
    requestJson<CharacterPreset>(`/api/v1/presets/${presetId}/duplicate`, { method: 'POST' }),
  deletePreset: (presetId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/presets/${presetId}`, { method: 'DELETE' }),
  exportPreset: (presetId: string) =>
    requestJson<Record<string, unknown>>(`/api/v1/presets/${presetId}/export`),
  exportCharacterPresets: (characterId: string) =>
    requestJson<Record<string, unknown>>(`/api/v1/characters/${characterId}/presets/export`),
  importCharacterPresets: (characterId: string, payload: Record<string, unknown>) =>
    requestJson<{ imported: CharacterPreset[]; count: number }>(
      `/api/v1/characters/${characterId}/presets/import`,
      {
        method: 'POST',
        body: JSON.stringify({ payload }),
      },
    ),
  previewSynthesize: (body: {
    text: string;
    preset_id?: string | null;
    caption?: string | null;
    speed?: number;
    apply_dictionary?: boolean;
  }) =>
    requestJson<{
      preview_id: string;
      file_path: string;
      duration_ms: number;
      used_seed: number;
      elapsed_sec: number;
      is_mock: boolean;
      resolved_tts_text: string;
      final_caption: string | null;
    }>('/api/v1/preview/synthesize', { method: 'POST', body: JSON.stringify(body) }),
};
