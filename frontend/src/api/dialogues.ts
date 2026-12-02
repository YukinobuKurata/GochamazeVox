import type {
  BulkEditPayload,
  Dialogue,
  DialogueAssignment,
  EffectiveConfig,
  ProjectStalenessReport,
  ReadingOverrideRecord,
} from '../types/api';
import { requestJson } from './http';

export const dialoguesApi = {
  listDialogues: (projectId: string) =>
    requestJson<Dialogue[]>(`/api/v1/projects/${projectId}/dialogues`),
  createDialogue: (projectId: string, body: Record<string, unknown>) =>
    requestJson<Dialogue>(`/api/v1/projects/${projectId}/dialogues`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  createDialoguesBulk: (projectId: string, items: Array<Record<string, unknown>>) =>
    requestJson<{ created: Dialogue[]; count: number }>(
      `/api/v1/projects/${projectId}/dialogues/bulk`,
      {
        method: 'POST',
        body: JSON.stringify({ items }),
      },
    ),
  reorderDialogues: (projectId: string, dialogue_ids: string[]) =>
    requestJson<Dialogue[]>(`/api/v1/projects/${projectId}/dialogues/reorder`, {
      method: 'POST',
      body: JSON.stringify({ dialogue_ids }),
    }),
  normalizeDialogueIds: (projectId: string, width = 4) =>
    requestJson<{ updated_count: number; total_count: number; width: number }>(
      `/api/v1/projects/${projectId}/dialogues/normalize-ids?width=${width}`,
      { method: 'POST' },
    ),
  renameProjectCategory: (projectId: string, old_category: string, new_category: string) =>
    requestJson<{ old_category: string; new_category: string; updated_count: number }>(
      `/api/v1/projects/${projectId}/categories/rename`,
      {
        method: 'POST',
        body: JSON.stringify({ old_category, new_category }),
      },
    ),
  listReadingOverrides: (dcId: string) =>
    requestJson<ReadingOverrideRecord[]>(`/api/v1/dialogue-characters/${dcId}/reading-overrides`),
  createReadingOverride: (
    dcId: string,
    body: {
      override_type?: 'replace' | 'exclude_entry';
      surface?: string;
      reading?: string;
      scope: 'global' | 'dictionary' | 'dialogue' | 'dialogue_character';
      dictionary_id?: string | null;
      excluded_entry_id?: string | null;
      match_type?: 'exact' | 'word_boundary' | 'case_insensitive';
    },
  ) =>
    requestJson<{
      scope: string;
      dictionary_id?: string;
      entry_id?: string;
      id?: string;
      surface?: string;
      reading?: string;
    }>(`/api/v1/dialogue-characters/${dcId}/reading-override`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteReadingOverride: (overrideId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/reading-overrides/${overrideId}`, {
      method: 'DELETE',
    }),
  acknowledgeStaleness: (dcId: string, flag = 'dictionary_changed') =>
    requestJson<DialogueAssignment>(`/api/v1/dialogue-characters/${dcId}/acknowledge-staleness`, {
      method: 'POST',
      body: JSON.stringify({ flag }),
    }),
  getProjectStaleness: (projectId: string, includeAcknowledged = true, syncFlags = true) =>
    requestJson<ProjectStalenessReport>(
      `/api/v1/projects/${projectId}/staleness?include_acknowledged=${includeAcknowledged}&sync_flags=${syncFlags}`,
    ),
  scanProjectStaleness: (
    projectId: string,
    opts?: { sync_flags?: boolean; include_acknowledged?: boolean },
  ) =>
    requestJson<ProjectStalenessReport>(`/api/v1/projects/${projectId}/staleness/scan`, {
      method: 'POST',
      body: JSON.stringify({
        sync_flags: opts?.sync_flags ?? true,
        include_acknowledged: opts?.include_acknowledged ?? true,
      }),
    }),
  updateDialogue: (dialogueId: string, patch: Record<string, unknown>) =>
    requestJson<Dialogue>(`/api/v1/dialogues/${dialogueId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteDialogue: (dialogueId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/dialogues/${dialogueId}`, { method: 'DELETE' }),
  assignCharacter: (dialogueId: string, character_id: string) =>
    requestJson<DialogueAssignment>(`/api/v1/dialogues/${dialogueId}/assignments`, {
      method: 'POST',
      body: JSON.stringify({ character_id }),
    }),
  bulkAssignCharacters: (projectId: string, dialogue_ids: string[], character_ids: string[]) =>
    requestJson<{ created_ids: string[]; created_count: number; skipped_count: number }>(
      `/api/v1/projects/${projectId}/assignments/bulk`,
      {
        method: 'POST',
        body: JSON.stringify({ dialogue_ids, character_ids }),
      },
    ),
  updateAssignment: (dcId: string, patch: Record<string, unknown>) =>
    requestJson<DialogueAssignment>(`/api/v1/dialogue-characters/${dcId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteAssignment: (dcId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/dialogue-characters/${dcId}`, { method: 'DELETE' }),
  getEffectiveConfig: (dcId: string, useLora?: boolean) =>
    requestJson<EffectiveConfig>(
      `/api/v1/dialogue-characters/${dcId}/effective-config${useLora === false ? '?use_lora=false' : ''}`,
    ),
  bulkEditProject: (projectId: string, body: BulkEditPayload) =>
    requestJson<{
      project_id: string;
      updated_assignment_count: number;
      updated_dialogue_count: number;
      updated_dialogue_character_ids: string[];
      staleness_summary?: { stale_count: number; regen_recommended_count: number };
    }>(`/api/v1/projects/${projectId}/bulk-edit`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
};
