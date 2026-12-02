export interface AppliedReplacement {
  entry_id: string;
  dictionary_id: string;
  dictionary_name: string;
  surface: string;
  matched_text: string;
  reading: string;
  start: number;
  end: number;
  tier: number;
}

export interface DictionaryApplyResult {
  source_text: string;
  resolved_text: string;
  applied: AppliedReplacement[];
  conflicts: Array<{
    surface: string;
    tier: number;
    priority: number;
    candidates: Array<{ dictionary_name: string; reading: string }>;
  }>;
  dictionary_versions: Record<string, number>;
  engine_version: string;
}

export interface DictionaryInfo {
  id: string;
  name: string;
  scope: 'global' | 'domain' | 'character' | 'project';
  description: string;
  enabled: boolean;
  priority: number;
  version: number;
  archived?: boolean;
  entry_count: number;
  assigned_project_count?: number;
  assigned_preset_count?: number;
  assigned_project_ids?: string[];
  assigned_preset_ids?: string[];
}

export interface DictionaryAssignment {
  id: string;
  dictionary_id: string;
  dictionary_name: string;
  dictionary_scope: 'global' | 'domain' | 'character' | 'project';
  dictionary_enabled: boolean;
  target_type: 'app' | 'project' | 'preset';
  target_id: string;
  priority: number;
  enabled: boolean;
}

export interface ReadingOverrideRecord {
  id: string;
  target_type: 'dialogue' | 'dialogue_character';
  target_id: string;
  override_type: 'replace' | 'exclude_entry';
  surface: string;
  reading: string;
  excluded_entry_id: string | null;
  excluded_dictionary_name?: string | null;
  enabled: boolean;
  created_at: string;
}

export interface DictionaryConflictResponse {
  conflict_count: number;
  duplicate_count: number;
  conflicts: Array<{
    surface: string;
    tier: number;
    priority: number;
    candidates: Array<{
      entry_id: string;
      dictionary_id: string;
      dictionary_name: string;
      reading: string;
      tier?: number;
      dict_priority?: number;
      priority?: number;
    }>;
  }>;
  duplicates: Array<{
    surface: string;
    is_conflict: boolean;
    winner_entry_id: string;
    winner_reading: string;
    winner_dictionary_name: string;
    entries: Array<{
      entry_id: string;
      dictionary_id: string;
      dictionary_name: string;
      reading: string;
      tier: number;
      dict_priority: number;
      priority: number;
      match_type: string;
    }>;
  }>;
}

export interface DictionaryImpactItem {
  project_id: string;
  project_name: string;
  dialogue_id: string;
  external_id: string;
  order_index: number;
  dialogue_character_id: string;
  character_id: string;
  character_slug: string;
  character_name: string;
  text: string;
  before_resolved_tts_text: string;
  after_resolved_tts_text: string;
  causing_entries: Array<{
    change_type: 'added' | 'updated' | 'removed';
    surface: string;
    before_reading: string;
    after_reading: string;
    dictionary_name: string;
  }>;
  take_count: number;
  has_adopted: boolean;
  acknowledged: boolean;
}

export interface DictionaryImpactReport {
  scanned_count: number;
  affected_count: number;
  unacknowledged_count: number;
  acknowledged_count: number;
  affected_projects: Array<{ project_id: string; project_name: string; count: number }>;
  affected_characters: Array<{ character_id: string; character_name: string; count: number }>;
  items: DictionaryImpactItem[];
}

export interface DictionaryEntry {
  id: string;
  dictionary_id: string;
  surface: string;
  reading: string;
  category: string;
  tags: string[];
  priority: number;
  match_type: 'exact' | 'word_boundary' | 'case_insensitive';
  enabled: boolean;
  notes: string;
  source: string;
  source_url?: string;
  impact_summary?: { affected_count: number };
}

export interface DictionaryTabularPreviewResponse {
  detected_encoding: string;
  detected_delimiter: 'csv' | 'tsv';
  headers: string[];
  column_mappings: Array<{ column_index: number; header?: string; target: string }>;
  field_labels: Record<string, string>;
  total_rows: number;
  new_count: number;
  update_count: number;
  skip_count: number;
  error_count: number;
  items: Array<{
    row_number: number;
    action: 'create' | 'update' | 'skip' | 'error';
    surface: string;
    reading: string;
    existing_reading: string | null;
    category: string;
    tags: string[];
    priority: number;
    match_type: 'exact' | 'word_boundary' | 'case_insensitive';
    enabled: boolean;
    notes: string;
    source: string;
    source_url: string;
    errors: string[];
  }>;
}
