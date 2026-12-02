import type {
  AudioProcessOptions,
  AudioTake,
  AudioVariant,
  DialogueAssignment,
} from '../types/api';
import { requestJson } from './http';

interface VariantCreateResult {
  variant: AudioVariant;
  source_duration_ms: number;
  expected_duration_ms: number;
  warnings: string[];
  adopted: boolean;
}

interface BatchVariantCreatedItem {
  dialogue_character_id: string;
  external_id: string;
  source_take_id: string;
  variant_id: string;
  duration_ms: number;
  adopted: boolean;
}

interface BatchVariantBaseResult {
  project_id: string;
  warnings: string[];
  created_count: number;
  skipped_count: number;
  failed_count: number;
  created: BatchVariantCreatedItem[];
  skipped: Array<{ dialogue_character_id: string; external_id?: string; reason: string }>;
  failed: Array<{ dialogue_character_id: string; external_id?: string; error: string }>;
}

export const takesApi = {
  listTakes: (dcId: string) =>
    requestJson<AudioTake[]>(`/api/v1/dialogue-characters/${dcId}/takes`),
  updateTakeReview: (takeId: string, body: { review_status?: string; issue_tags?: string[]; notes?: string }) =>
    requestJson<AudioTake>(`/api/v1/takes/${takeId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  adoptTake: (dcId: string, takeId: string) =>
    requestJson<DialogueAssignment>(`/api/v1/dialogue-characters/${dcId}/adopt/${takeId}`, {
      method: 'POST',
    }),
  listVariants: (dcId: string) =>
    requestJson<AudioVariant[]>(`/api/v1/dialogue-characters/${dcId}/variants`),
  createSpeedVariant: (
    takeId: string,
    body: { post_speed: number; notes?: string; adopt_after?: boolean },
  ) =>
    requestJson<VariantCreateResult>(`/api/v1/takes/${takeId}/variants/speed`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  batchCreateSpeedVariants: (
    projectId: string,
    body: {
      dialogue_character_ids: string[];
      post_speed: number;
      source_mode?: 'adopted_or_latest' | 'latest_only';
      adopt_after?: boolean;
      notes?: string;
    },
  ) =>
    requestJson<BatchVariantBaseResult & { post_speed: number }>(
      `/api/v1/projects/${projectId}/variants/speed-batch`,
      {
        method: 'POST',
        body: JSON.stringify(body),
      },
    ),
  updateVariantReview: (
    variantId: string,
    body: { review_status?: string; issue_tags?: string[]; notes?: string },
  ) =>
    requestJson<AudioVariant>(`/api/v1/variants/${variantId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  adoptVariant: (dcId: string, variantId: string) =>
    requestJson<DialogueAssignment>(
      `/api/v1/dialogue-characters/${dcId}/adopt-variant/${variantId}`,
      { method: 'POST' },
    ),
  deleteVariant: (variantId: string, deleteFile = true) =>
    requestJson<{
      deleted: boolean;
      variant_id: string;
      reverted_to_take_id: string | null;
      file_deleted: boolean;
    }>(`/api/v1/variants/${variantId}?delete_file=${deleteFile}`, { method: 'DELETE' }),
  createProcessedVariant: (takeId: string, body: AudioProcessOptions) =>
    requestJson<VariantCreateResult>(`/api/v1/takes/${takeId}/variants/process`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  batchCreateProcessedVariants: (
    projectId: string,
    body: AudioProcessOptions & {
      dialogue_character_ids: string[];
      source_mode?: 'adopted_or_latest' | 'latest_only';
    },
  ) =>
    requestJson<BatchVariantBaseResult & { params: Record<string, unknown> }>(
      `/api/v1/projects/${projectId}/variants/process-batch`,
      {
        method: 'POST',
        body: JSON.stringify(body),
      },
    ),
};
