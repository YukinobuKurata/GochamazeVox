import type { DictionaryApplyResult } from './dictionaries';

export interface DialogueAssignment {
  id: string;
  dialogue_id: string;
  character_id: string;
  character_slug: string;
  character_name: string;
  character_thumbnail_path: string | null;
  preset_id: string | null;
  tts_text: string | null;
  apply_dictionary_to_manual_tts: boolean;
  dictionary_enabled: boolean;
  caption_mode:
    | 'preset_only'
    | 'preset_plus_dialogue'
    | 'preset_plus_character_line'
    | 'override'
    | 'none';
  caption: string | null;
  emotion: string;
  acting_instruction: string;
  duration_mode: 'auto' | 'speed' | 'seconds' | null;
  speed: number | null;
  target_seconds: number | null;
  seed: number | null;
  enabled: boolean;
  generation_status:
    | 'not_generated'
    | 'queued'
    | 'running'
    | 'generated'
    | 'failed'
    | 'interrupted';
  review_status: 'unreviewed' | 'adopted' | 'rejected' | 'hold' | 'needs_retake';
  staleness_flags: string[];
  staleness_ack?: Record<string, unknown>;
  selected_audio_type: 'take' | 'variant' | 'reuse' | string | null;
  selected_audio_id: string | null;
  take_count: number;
  variant_count?: number;
  latest_take_id?: string | null;
  playable_audio_type?: 'take' | 'variant' | 'reuse' | null;
  playable_audio_id?: string | null;
  playable_take_id?: string | null;
  playable_duration_ms?: number | null;
  playable_file_path?: string | null;
  selected_variant_post_speed?: number | null;
  reused_source_project_name?: string | null;
  reused_source_character_name?: string | null;
}

export interface Dialogue {
  id: string;
  project_id: string;
  external_id: string;
  category: string;
  original_text: string;
  text: string;
  tts_text: string | null;
  original_speaker: string;
  scene_id: string;
  cut_id: string;
  sort_order: number;
  order_index?: number;
  tags?: string[];
  common_caption: string | null;
  common_speed: number | null;
  notes: string;
  assignments: DialogueAssignment[];
}

export interface EffectiveConfig {
  base_model: string;
  model_precision: string;
  speaker_mode: string;
  lora_adapter?: string | null;
  lora_enabled?: boolean;
  lora_adapter_configured?: string | null;
  caption: string | null;
  duration_mode: string;
  speed: number;
  duration_scale: number;
  seconds: number | null;
  seed: number | null;
  input_text_before_dict: string;
  resolved_tts_text: string;
  dictionary_result: DictionaryApplyResult;
  provenance: Record<string, string>;
  warnings: string[];
  errors: string[];
  error_codes?: string[];
  effective_generation_hash: string;
  character_name: string;
  preset_name: string | null;
}

export interface StalenessDiffDetail {
  flag: string;
  field: string;
  label: string;
  before: string;
  after: string;
}

export interface StalenessItem {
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
  flags: string[];
  detected_flags: string[];
  acknowledged_flags: string[];
  acknowledged: boolean;
  needs_regeneration: boolean;
  needs_reprocess: boolean;
  diffs: StalenessDiffDetail[];
  take_count: number;
  has_adopted: boolean;
  baseline_take_number: number;
}

export interface ProjectStalenessReport {
  scanned_count: number;
  stale_count: number;
  regen_recommended_count: number;
  reprocess_recommended_count: number;
  acknowledged_count: number;
  counts_by_flag: Record<string, number>;
  affected_characters: Array<{ character_id: string; character_name: string; count: number }>;
  items: StalenessItem[];
}

// Phase 4D: Bulk Edit & Queue Execution Strategy
export type OrderStrategy = 'script_order' | 'optimize_model_lora' | 'by_character';

export interface BulkEditPayload {
  dialogue_character_ids: string[];
  set_preset_id?: boolean;
  preset_id?: string | null;
  caption_mode?:
    | 'preset_only'
    | 'preset_plus_dialogue'
    | 'preset_plus_character_line'
    | 'override'
    | 'none'
    | null;
  caption_action?: 'none' | 'replace' | 'append' | 'clear';
  caption_value?: string;
  set_duration_mode?: boolean;
  duration_mode?: 'auto' | 'speed' | 'seconds' | null;
  set_speed?: boolean;
  speed?: number | null;
  set_target_seconds?: boolean;
  target_seconds?: number | null;
  dictionary_enabled?: boolean | null;
  enabled?: boolean | null;
  set_emotion?: boolean;
  emotion?: string;
  set_acting_instruction?: boolean;
  acting_instruction?: string;
  set_category?: boolean;
  category?: string;
  set_scene_id?: boolean;
  scene_id?: string;
  tags_action?: 'none' | 'add' | 'replace' | 'remove';
  tags_value?: string[];
}
