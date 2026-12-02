import type { AudioTake } from './audio';
import type { Character, CharacterPreset } from './characters';
import type { Dialogue } from './dialogues';
import type { AudioAsset } from './library';

export interface QuickGenerationRecord {
  id: string;
  text: string;
  resolved_tts_text: string;
  caption: string | null;
  base_model: string;
  model_precision: string;
  file_path: string;
  file_exists: boolean;
  file_size: number;
  duration_ms: number;
  sample_rate: number;
  channels: number;
  used_seed: number | null;
  snapshot: Record<string, unknown>;
  created_at: string;
}

export interface QuickSynthesizeResponse {
  record: QuickGenerationRecord;
  quick_dir: string;
  elapsed_sec: number;
  is_mock: boolean;
  warnings: string[];
  applied_dictionary: Record<string, unknown>;
  messages: string[];
}

export interface QuickHistoryResponse {
  quick_dir: string;
  items: QuickGenerationRecord[];
}

export interface QuickPromoteProjectResponse {
  project_id: string;
  dialogue: Dialogue;
  dialogue_character_id: string;
  take: AudioTake;
}

export interface QuickPromoteReferenceResponse {
  asset: AudioAsset;
  duplicate_existing: boolean;
  created_character: Character | null;
  updated_preset: CharacterPreset | null;
}
