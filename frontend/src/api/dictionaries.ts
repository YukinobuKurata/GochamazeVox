import type {
  DictionaryApplyResult,
  DictionaryAssignment,
  DictionaryConflictResponse,
  DictionaryEntry,
  DictionaryImpactReport,
  DictionaryInfo,
  DictionaryTabularPreviewResponse,
} from '../types/api';
import { buildQuery, requestJson } from './http';

export const dictionariesApi = {
  listDictionaries: (includeArchived = false) =>
    requestJson<DictionaryInfo[]>(`/api/v1/dictionaries?include_archived=${includeArchived}`),
  createDictionary: (body: {
    name: string;
    scope: string;
    description?: string;
    priority?: number;
    enabled?: boolean;
    assign_project_id?: string | null;
    assign_preset_id?: string | null;
  }) =>
    requestJson<DictionaryInfo>('/api/v1/dictionaries', { method: 'POST', body: JSON.stringify(body) }),
  updateDictionary: (dictId: string, patch: Record<string, unknown>) =>
    requestJson<DictionaryInfo & { impact_summary?: { affected_count: number } }>(
      `/api/v1/dictionaries/${dictId}`,
      { method: 'PATCH', body: JSON.stringify(patch) },
    ),
  duplicateDictionary: (dictId: string, name?: string) =>
    requestJson<DictionaryInfo>(`/api/v1/dictionaries/${dictId}/duplicate`, {
      method: 'POST',
      body: JSON.stringify(name ? { name } : {}),
    }),
  deleteDictionary: (dictId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/dictionaries/${dictId}`, { method: 'DELETE' }),
  listDictionaryConflicts: (opts?: {
    project_id?: string | null;
    preset_id?: string | null;
    dictionary_id?: string | null;
  }) =>
    requestJson<DictionaryConflictResponse>(
      `/api/v1/dictionaries/conflicts${buildQuery({
        project_id: opts?.project_id,
        preset_id: opts?.preset_id,
        dictionary_id: opts?.dictionary_id,
      })}`,
    ),
  listProjectDictionaries: (projectId: string) =>
    requestJson<DictionaryAssignment[]>(`/api/v1/projects/${projectId}/dictionaries`),
  updateProjectDictionaries: (
    projectId: string,
    assignments: Array<{ dictionary_id: string; priority: number; enabled: boolean }>,
  ) =>
    requestJson<DictionaryAssignment[]>(`/api/v1/projects/${projectId}/dictionaries`, {
      method: 'PUT',
      body: JSON.stringify({ assignments }),
    }),
  listPresetDictionaries: (presetId: string) =>
    requestJson<DictionaryAssignment[]>(`/api/v1/presets/${presetId}/dictionaries`),
  updatePresetDictionaries: (
    presetId: string,
    assignments: Array<{ dictionary_id: string; priority: number; enabled: boolean }>,
  ) =>
    requestJson<DictionaryAssignment[]>(`/api/v1/presets/${presetId}/dictionaries`, {
      method: 'PUT',
      body: JSON.stringify({ assignments }),
    }),
  listDictionaryEntries: (dictId: string) =>
    requestJson<DictionaryEntry[]>(`/api/v1/dictionaries/${dictId}/entries`),
  createDictionaryEntry: (dictId: string, body: Record<string, unknown>) =>
    requestJson<DictionaryEntry>(`/api/v1/dictionaries/${dictId}/entries`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  duplicateDictionaryEntry: (entryId: string) =>
    requestJson<DictionaryEntry>(`/api/v1/dictionary-entries/${entryId}/duplicate`, {
      method: 'POST',
    }),
  bulkUpdateDictionaryEntries: (
    dictId: string,
    body: {
      entry_ids: string[];
      action: 'enable' | 'disable' | 'delete' | 'set_category';
      category?: string;
    },
  ) =>
    requestJson<{
      updated_count: number;
      action: string;
      impact_summary?: { affected_count: number };
    }>(`/api/v1/dictionaries/${dictId}/entries/bulk`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  updateDictionaryEntry: (entryId: string, patch: Record<string, unknown>) =>
    requestJson<DictionaryEntry>(`/api/v1/dictionary-entries/${entryId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteDictionaryEntry: (entryId: string) =>
    requestJson<{ deleted: boolean; impact_summary?: { affected_count: number } }>(
      `/api/v1/dictionary-entries/${entryId}`,
      { method: 'DELETE' },
    ),
  previewDictionary: (
    text: string,
    enabled = true,
    opts?: { project_id?: string | null; preset_id?: string | null; dictionary_ids?: string[] | null },
  ) =>
    requestJson<DictionaryApplyResult>('/api/v1/dictionaries/preview', {
      method: 'POST',
      body: JSON.stringify({
        text,
        enabled,
        project_id: opts?.project_id ?? null,
        preset_id: opts?.preset_id ?? null,
        dictionary_ids: opts?.dictionary_ids ?? null,
      }),
    }),
  scanDictionaryImpact: (opts?: {
    project_id?: string | null;
    sync_flags?: boolean;
    include_acknowledged?: boolean;
  }) =>
    requestJson<DictionaryImpactReport>('/api/v1/dictionaries/impact-scan', {
      method: 'POST',
      body: JSON.stringify({
        project_id: opts?.project_id ?? null,
        sync_flags: opts?.sync_flags ?? true,
        include_acknowledged: opts?.include_acknowledged ?? true,
      }),
    }),
  previewDictionaryTabularImport: (body: Record<string, unknown>) =>
    requestJson<DictionaryTabularPreviewResponse>('/api/v1/dictionaries/import-tabular/preview', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  commitDictionaryTabularImport: (body: Record<string, unknown>) =>
    requestJson<{
      dictionary_id: string;
      added_entries: number;
      updated_entries: number;
      skipped_entries: number;
      error_entries: number;
      impact_summary?: { affected_count: number };
    }>('/api/v1/dictionaries/import-tabular/commit', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  exportDictionaryTabular: (
    dictId: string,
    body: {
      format_type: 'csv' | 'tsv';
      category?: string | null;
      entry_ids?: string[] | null;
      use_native_dialog?: boolean;
      suggested_filename?: string | null;
    },
  ) =>
    requestJson<{
      cancelled: boolean;
      saved_path?: string | null;
      filename?: string;
      content?: string;
      entry_count: number;
    }>(`/api/v1/dictionaries/${dictId}/export-tabular`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  exportDictionary: (dictId: string) =>
    requestJson<Record<string, unknown>>(`/api/v1/dictionaries/${dictId}/export`),
  exportAllDictionaries: () =>
    requestJson<Record<string, unknown>>('/api/v1/dictionaries/export'),
  importDictionaries: (
    payload: Record<string, unknown>,
    target_dictionary_id?: string | null,
    mode: 'merge_skip' | 'merge_overwrite' | 'create_new' = 'merge_skip',
  ) =>
    requestJson<{
      imported_dictionary_ids: string[];
      dictionary_count: number;
      added_entries: number;
      updated_entries: number;
      skipped_entries: number;
    }>('/api/v1/dictionaries/import', {
      method: 'POST',
      body: JSON.stringify({
        payload,
        target_dictionary_id: target_dictionary_id ?? null,
        mode,
      }),
    }),
};
