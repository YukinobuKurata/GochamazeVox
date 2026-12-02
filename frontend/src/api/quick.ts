import type {
  QuickHistoryResponse,
  QuickPromoteProjectResponse,
  QuickPromoteReferenceResponse,
  QuickSynthesizeResponse,
} from '../types/api';
import { requestJson } from './http';

export const quickApi = {
  synthesizeQuick: (payload: {
    text: string;
    caption?: string | null;
    preset_id?: string | null;
    base_model?: string | null;
    model_precision?: string | null;
    duration_mode?: 'auto' | 'speed' | 'seconds' | null;
    speed?: number;
    target_seconds?: number | null;
    apply_dictionary?: boolean;
    seed?: number | null;
  }) =>
    requestJson<QuickSynthesizeResponse>('/api/v1/quick/synthesize', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listQuickHistory: (limit = 30) =>
    requestJson<QuickHistoryResponse>(
      `/api/v1/quick/history?limit=${encodeURIComponent(String(limit))}`,
    ),

  promoteQuickToProject: (
    quickId: string,
    payload: {
      project_id: string;
      character_id?: string | null;
      category?: string;
    },
  ) =>
    requestJson<QuickPromoteProjectResponse>(`/api/v1/quick/${quickId}/promote-to-project`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  promoteQuickToReference: (
    quickId: string,
    payload: {
      character_id?: string | null;
      apply_to_preset_id?: string | null;
      new_character_slug?: string | null;
      new_character_name?: string | null;
      notes?: string;
    },
  ) =>
    requestJson<QuickPromoteReferenceResponse>(`/api/v1/quick/${quickId}/promote-to-reference`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
