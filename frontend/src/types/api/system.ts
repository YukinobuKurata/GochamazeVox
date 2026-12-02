export interface FilenamePlaceholderInfo {
  token: string;
  label: string;
  example: string;
  description: string;
  targets: Array<'take' | 'export'>;
}

export interface DiagnosticsResponse {
  app_name: string;
  version: string;
  user_data_dir: string;
  db_path: string;
  previews_dir?: string;
  quick_dir?: string;
  ffmpeg: { available: boolean; path: string | null; version: string | null };
  engine_status: Record<string, unknown>;
  engine_capabilities: Record<string, unknown> & { notes?: string[] };
  worker_probe: Record<string, unknown> | null;
  worker_probe_error: string | null;
  known_models: Array<{
    id: string;
    label: string;
    recommended_precision: string;
    vram_estimate_gib: number;
  }>;
  style_emojis: Array<{ emoji: string; label: string; description: string }>;
  filename_placeholders?: FilenamePlaceholderInfo[];
  paths_check: Record<string, { path: string; exists: boolean }>;
  local_defaults_available: boolean;
}

// Phase 5B: Integrity, Cache Cleanup & Logs
export interface SystemIntegrityResponse {
  db_ok: boolean;
  db_messages: string[];
  foreign_key_ok: boolean;
  foreign_key_violations: number;
  disk: {
    total_bytes: number;
    used_bytes: number;
    free_bytes: number;
    min_free_bytes: number;
    low_space_warning: boolean;
  };
  storage: Record<string, { files: number; bytes: number }>;
  audio_check: {
    total_takes: number;
    missing_takes: number;
    incomplete_takes: number;
    total_variants: number;
    missing_variants: number;
    incomplete_variants: number;
    issues: Array<{
      kind: 'take' | 'variant';
      id: string;
      file_path: string;
      reason: string;
    }>;
  };
  orphan_tmp_files: {
    count: number;
    bytes: number;
  };
}

export interface SystemLogsResponse {
  log_path: string;
  total_lines: number;
  returned_lines: number;
  lines: string[];
}
