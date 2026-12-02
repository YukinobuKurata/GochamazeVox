// Phase 4B: Cross-Project Audio Library, Reuse Links & Audio Assets
export interface LibraryAudioItem {
  item_key: string;
  audio_type: 'take' | 'variant';
  audio_id: string;
  take_id: string;
  variant_id: string | null;
  take_number: number;
  post_speed: number | null;
  variant_type: string | null;
  project_id: string;
  project_name: string;
  project_type: string;
  dialogue_id: string;
  dialogue_character_id: string;
  external_id: string;
  character_id: string;
  character_slug: string;
  character_name: string;
  preset_id: string | null;
  preset_name: string;
  category: string;
  tags: string[];
  text: string;
  resolved_tts_text: string;
  caption: string;
  emotion: string;
  acting_instruction: string;
  speed: number;
  duration_ms: number;
  sample_rate: number;
  channels: number;
  file_path: string;
  file_exists: boolean;
  review_status: 'unreviewed' | 'adopted' | 'rejected' | 'hold' | 'needs_retake';
  issue_tags: string[];
  is_adopted: boolean;
  reuse_count: number;
  notes: string;
  created_at: string;
}

export interface LibraryAudioSearchResponse {
  total: number;
  categories: string[];
  items: LibraryAudioItem[];
}

export interface ReuseCandidateItem extends LibraryAudioItem {
  match_score: number;
  match_reason: string;
}

export interface ReuseCandidatesResponse {
  dialogue_character_id: string;
  target_text: string;
  character_id: string;
  candidates: ReuseCandidateItem[];
}

export interface AudioReuseLink {
  id: string;
  dialogue_character_id: string;
  source_type: 'take' | 'variant' | 'asset';
  source_id: string;
  source_project_id: string | null;
  source_project_name: string;
  source_character_name: string;
  source_text: string;
  file_path: string;
  file_exists: boolean;
  duration_ms: number;
  sample_rate: number;
  channels: number;
  metadata_snapshot: Record<string, unknown>;
  notes: string;
  created_at: string;
}

export interface AudioAsset {
  id: string;
  character_id: string | null;
  character_name: string;
  character_slug: string;
  asset_type: 'reference' | 'external_voice' | 'sfx' | 'other' | string;
  storage_mode: 'reference' | 'managed';
  filename: string;
  file_path: string;
  file_exists: boolean;
  is_missing: boolean;
  sha256: string | null;
  duplicate_count: number;
  duration_ms: number | null;
  sample_rate: number | null;
  channels: number | null;
  file_size: number | null;
  content_text: string;
  category: string;
  emotion: string;
  acting_instruction: string;
  source_info: string;
  source_project_id: string | null;
  source_take_id: string | null;
  source_variant_id: string | null;
  tags: string[];
  notes: string;
  created_at: string;
  updated_at: string;
}

export interface AudioAssetScanResponse {
  folder_path: string;
  scanned_files: number;
  registered_count: number;
  skipped_count: number;
  error_count: number;
  registered: AudioAsset[];
  skipped: Array<{ file_path: string; reason: string }>;
  errors: Array<{ file_path: string; error: string }>;
}

export interface AudioAssetVerifyResponse {
  total_assets: number;
  missing_count: number;
  missing_asset_ids: string[];
  duplicate_group_count: number;
  duplicate_groups: Array<{
    sha256: string;
    count: number;
    assets: Array<{ id: string; filename: string; file_path: string; exists: boolean }>;
  }>;
}
