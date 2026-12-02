export interface PlayableAudioRef {
  audioType: 'take' | 'variant' | 'reuse';
  audioId: string;
}

export interface AudioTake {
  id: string;
  dialogue_character_id: string;
  job_id: string | null;
  take_number: number;
  file_path: string;
  file_exists: boolean;
  file_size: number;
  duration_ms: number;
  sample_rate: number;
  channels: number;
  used_seed: number | null;
  snapshot: Record<string, unknown>;
  effective_generation_hash: string;
  review_status: 'unreviewed' | 'adopted' | 'rejected' | 'hold' | 'needs_retake';
  issue_tags: string[];
  notes: string;
  created_at: string;
}

export interface AudioVariant {
  id: string;
  source_take_id: string;
  dialogue_character_id: string;
  variant_number: number;
  variant_type: string;
  post_speed: number | null;
  params: Record<string, unknown>;
  file_path: string;
  file_exists: boolean;
  file_size: number;
  duration_ms: number;
  sample_rate: number;
  channels: number;
  review_status: 'unreviewed' | 'adopted' | 'rejected' | 'hold' | 'needs_retake';
  issue_tags: string[];
  notes: string;
  created_at: string;
  source_take_number?: number | null;
  source_duration_ms?: number | null;
}

// Phase 4C: Waveform & Unified Audio Processing
export interface WaveformData {
  points: number;
  peaks: number[];
  duration_ms: number;
  sample_rate: number;
  channels: number;
  cached?: boolean;
}

export interface AudioProcessOptions {
  post_speed?: number | null;
  gain_db?: number | null;
  normalize_lufs?: number | null;
  trim_silence?: boolean;
  trim_threshold_db?: number;
  pad_start_ms?: number;
  pad_end_ms?: number;
  target_sample_rate?: number | null;
  notes?: string;
  adopt_after?: boolean;
}
