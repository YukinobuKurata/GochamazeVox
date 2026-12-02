export type AssetCheckStatus = 'unset' | 'ok' | 'missing' | 'invalid_format';
export type LoraCompatStatus = 'unset' | 'ok' | 'mismatch' | 'unknown';

export interface PresetFileChecks {
  ref_audio_ok: boolean;
  ref_latent_ok: boolean;
  speaker_inversion_ok: boolean;
  lora_adapter_ok: boolean;
  ref_audio_status?: AssetCheckStatus;
  speaker_inversion_status?: AssetCheckStatus;
  lora_adapter_status?: AssetCheckStatus;
  lora_compat_status?: LoraCompatStatus;
  speaker_inversion_compat_status?: LoraCompatStatus;
}

export interface CharacterPreset {
  id: string;
  character_id: string;
  name: string;
  is_default: boolean;
  base_model: string;
  model_precision: string;
  speaker_mode: 'no_ref' | 'ref_wav' | 'ref_wavs' | 'ref_latent' | 'ref_latents' | 'ref_embed';
  ref_audio_paths: string[];
  ref_latent_paths: string[];
  speaker_inversion_path: string | null;
  lora_adapter_path: string | null;
  lora_enabled?: boolean;
  base_caption: string;
  duration_mode: 'auto' | 'speed' | 'seconds';
  default_speed: number;
  target_seconds: number | null;
  seed_mode: 'random' | 'fixed';
  fixed_seed: number | null;
  inference_params: Record<string, unknown>;
  dictionary_ids: string[];
  notes: string;
  archived: boolean;
  version: number;
  file_checks: PresetFileChecks;
}

export interface Character {
  id: string;
  slug: string;
  name: string;
  thumbnail_path: string | null;
  description: string;
  tags: string[];
  notes: string;
  is_system?: boolean;
  archived: boolean;
  presets: CharacterPreset[];
}
