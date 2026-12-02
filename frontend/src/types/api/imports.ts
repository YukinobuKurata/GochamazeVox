export interface ColumnMappingRule {
  column_index: number;
  header: string;
  target: string;
  character_slug?: string | null;
  character_field?: string | null;
  extra_key?: string | null;
}

export interface ImportMappingPreset {
  id: string;
  name: string;
  format_type: 'wide' | 'long';
  mapping: Record<string, unknown>;
  is_builtin: boolean;
  created_at?: string;
  updated_at?: string;
}

export interface ImportSourceRecord {
  id: string;
  project_id: string;
  source_type: 'csv' | 'tsv' | 'google_sheets';
  source_identifier: string;
  sheet_name: string | null;
  sheet_gid: number | null;
  cell_range: string | null;
  metadata: Record<string, unknown>;
  last_imported_at: string;
  created_at: string;
}

export interface TabularImportIssue {
  row_number: number | null;
  severity: 'error' | 'warning' | 'info';
  code: string;
  message: string;
}

export interface UnknownCharacterInfo {
  ref: string;
  row_count: number;
  sample_rows: number[];
  suggested_slug: string;
  action: string;
}

export interface TabularImportPreviewResponse {
  format_type: 'wide' | 'long';
  header_row_index: number | null;
  headers: string[];
  column_mappings: ColumnMappingRule[];
  total_input_rows: number;
  skipped_empty_rows: number;
  detected_encoding: string;
  detected_delimiter: string;
  matched_import_source?: {
    id: string;
    source_type: string;
    source_identifier: string;
    sheet_name?: string | null;
  } | null;
  source_match_mode?: 'prefer_same_source' | 'any_in_project' | 'strict_source';
  summary: {
    total_dialogues: number;
    create_count: number;
    update_count: number;
    skip_count: number;
    assignment_count: number;
    error_count: number;
    warning_count: number;
    unknown_character_count: number;
    diff_counts?: {
      added: number;
      text_changed: number;
      settings_changed: number;
      character_added: number;
      metadata_only: number;
      unchanged: number;
      missing_in_source: number;
    };
  };
  unknown_characters: UnknownCharacterInfo[];
  duplicate_external_ids: string[];
  source_mismatch_ids?: string[];
  missing_in_source?: Array<{
    dialogue_id: string;
    external_id: string;
    order_index: number;
    category: string;
    text: string;
    has_takes: boolean;
  }>;
  errors: TabularImportIssue[];
  warnings: TabularImportIssue[];
  sample_raw_rows: string[][];
  preview_rows: Array<{
    row_numbers: number[];
    action: 'create' | 'update' | 'skip';
    diff_status?:
      | 'added'
      | 'text_changed'
      | 'settings_changed'
      | 'character_added'
      | 'metadata_only'
      | 'unchanged';
    diff_flags?: string[];
    dialogue_changed_fields?: string[];
    metadata_changed_fields?: string[];
    changed_characters?: Array<{
      character_id: string;
      character_slug: string;
      character_name: string;
      changed_fields: string[];
    }>;
    added_characters?: string[];
    source_mismatch?: boolean;
    external_id: string;
    category: string;
    text: string;
    original_speaker: string;
    extra_metadata_keys: string[];
    assignments: Array<{
      character_slug: string;
      character_name: string;
      resolution: string;
      caption?: string | null;
      speed?: number | null;
    }>;
  }>;
  total_preview_rows?: number;
  preview_truncated?: boolean;
  can_commit: boolean;
  available_targets: {
    dialogue_fields: Record<string, string>;
    long_fields: Record<string, string>;
    character_fields: Record<string, string>;
  };
}

export interface GoogleSheetsStatus {
  oauth_dir: string;
  has_client_secret: boolean;
  client_type: string | null;
  connected: boolean;
  token_expiry: string | null;
  scopes: string[];
  readonly_only: boolean;
  auth_flow_status: 'idle' | 'pending' | 'completed' | 'error';
  auth_flow_error: string | null;
}

export interface GoogleSheetsInspectResponse {
  spreadsheet_id: string;
  title: string;
  url_gid: number | null;
  default_sheet_name: string | null;
  default_sheet_gid: number | null;
  sheets: Array<{
    sheet_id: number;
    title: string;
    index: number;
    row_count: number;
    column_count: number;
  }>;
}

export interface GoogleSheetsFetchResponse {
  spreadsheet_id: string;
  title: string;
  sheet_name: string;
  sheet_gid: number | null;
  cell_range: string | null;
  resolved_range: string;
  row_count: number;
  column_count: number;
  rows: string[][];
}
