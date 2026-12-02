import type {
  ColumnMappingRule,
  GoogleSheetsFetchResponse,
  GoogleSheetsInspectResponse,
  GoogleSheetsStatus,
  ImportMappingPreset,
  ImportSourceRecord,
  TabularImportPreviewResponse,
} from '../types/api';
import { requestJson } from './http';

export interface TabularImportRequestBody {
  raw_text?: string | null;
  file_content_base64?: string | null;
  rows?: string[][] | null;
  encoding?: 'auto' | 'utf-8' | 'utf-8-sig' | 'cp932';
  delimiter?: 'auto' | 'csv' | 'tsv';
  format_type?: 'auto' | 'wide' | 'long';
  header_row_index?: number | null;
  column_mappings?: ColumnMappingRule[] | null;
  preset_id?: string | null;
  duplicate_policy?: 'skip_existing' | 'update_existing' | 'append_new';
  unknown_character_actions?: Record<string, Record<string, unknown>>;
  default_character_ids?: string[];
  zero_pad_numeric_ids?: boolean;
  source_meta?: {
    source_type: 'csv' | 'tsv' | 'google_sheets';
    source_identifier: string;
    sheet_name?: string | null;
    sheet_gid?: number | null;
    cell_range?: string | null;
    metadata?: Record<string, unknown>;
  } | null;
  match_import_source_id?: string | null;
  source_match_mode?: 'prefer_same_source' | 'any_in_project' | 'strict_source';
}

export const importsApi = {
  previewTabularImport: (projectId: string, body: TabularImportRequestBody) =>
    requestJson<TabularImportPreviewResponse>(`/api/v1/projects/${projectId}/import/preview`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  commitTabularImport: (projectId: string, body: TabularImportRequestBody) =>
    requestJson<{
      project_id: string;
      format_type: 'wide' | 'long';
      created_dialogues: number;
      updated_dialogues: number;
      skipped_dialogues: number;
      upserted_assignments: number;
      created_characters: string[];
      missing_in_source_count?: number;
      staleness_summary?: {
        scanned_count: number;
        stale_count: number;
        regen_recommended_count: number;
        reprocess_recommended_count: number;
      } | null;
      auto_generation_started: boolean;
    }>(`/api/v1/projects/${projectId}/import/commit`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  exportProjectCsv: (
    projectId: string,
    body: {
      format_type: 'wide' | 'long';
      use_native_dialog?: boolean;
      suggested_filename?: string | null;
    },
  ) =>
    requestJson<{
      cancelled: boolean;
      saved_path?: string | null;
      filename?: string;
      csv_content?: string;
      format_type: 'wide' | 'long';
      row_count: number;
      column_count: number;
      extra_columns: string[];
    }>(`/api/v1/projects/${projectId}/export-csv`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  listImportMappings: () => requestJson<ImportMappingPreset[]>('/api/v1/import-mappings'),
  createImportMapping: (body: {
    name: string;
    format_type: 'wide' | 'long';
    mapping: Record<string, unknown>;
  }) =>
    requestJson<ImportMappingPreset>('/api/v1/import-mappings', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  deleteImportMapping: (mappingId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/import-mappings/${mappingId}`, {
      method: 'DELETE',
    }),
  listProjectImportSources: (projectId: string) =>
    requestJson<ImportSourceRecord[]>(`/api/v1/projects/${projectId}/import-sources`),

  // Google Sheets Read-Only Integration
  getGoogleSheetsStatus: () =>
    requestJson<GoogleSheetsStatus>('/api/v1/integrations/google-sheets/status'),
  registerGoogleSheetsCredentials: (body: {
    file_path?: string | null;
    use_native_dialog?: boolean;
  }) =>
    requestJson<{ cancelled: boolean; status: GoogleSheetsStatus }>(
      '/api/v1/integrations/google-sheets/credentials',
      {
        method: 'POST',
        body: JSON.stringify(body),
      },
    ),
  startGoogleSheetsAuth: () =>
    requestJson<GoogleSheetsStatus>('/api/v1/integrations/google-sheets/auth-start', {
      method: 'POST',
    }),
  disconnectGoogleSheets: () =>
    requestJson<GoogleSheetsStatus>('/api/v1/integrations/google-sheets/disconnect', {
      method: 'POST',
    }),
  inspectGoogleSheet: (url_or_id: string) =>
    requestJson<GoogleSheetsInspectResponse>('/api/v1/integrations/google-sheets/inspect', {
      method: 'POST',
      body: JSON.stringify({ url_or_id }),
    }),
  fetchGoogleSheet: (body: {
    url_or_id: string;
    sheet_name?: string | null;
    cell_range?: string | null;
    project_id?: string | null;
  }) =>
    requestJson<GoogleSheetsFetchResponse>('/api/v1/integrations/google-sheets/fetch', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
};
