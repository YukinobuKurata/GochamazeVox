// Phase 5A: Backups & Restore
export interface BackupEntry {
  filename: string;
  path: string;
  format: 'zip' | 'db' | 'pre_restore_dir' | string;
  file_size: number;
  modified_at: string;
  created_at?: string;
  backup_type: 'full' | 'project' | 'legacy_db' | 'pre_restore' | 'corrupted_zip' | string;
  backup_kind: string;
  include_audio: boolean;
  project_name?: string | null;
  counts: Record<string, number>;
  note: string;
}

export interface BackupSizeEstimate {
  db_bytes: number;
  takes_bytes: number;
  takes_files: number;
  variants_bytes: number;
  variants_files: number;
  assets_bytes: number;
  assets_files: number;
  db_only_estimate_bytes: number;
  with_audio_estimate_bytes: number;
  excluded_notice: string;
}

export interface BackupListResponse {
  backups_dir: string;
  backups: BackupEntry[];
  estimate: BackupSizeEstimate;
  auto_backup_enabled: boolean;
  auto_backup_retention: number;
}

export interface BackupInspectResponse {
  cancelled?: boolean;
  valid: boolean;
  compatible: boolean;
  path: string;
  filename: string;
  file_size: number;
  total_uncompressed_bytes: number;
  backup_type: 'full' | 'project' | string;
  backup_kind: string;
  app_version: string;
  db_schema_version: number;
  current_db_schema_version: number;
  created_at: string;
  project_name?: string | null;
  include_audio: boolean;
  audio_file_count: number;
  verified_files: number;
  note: string;
  counts: Record<string, number>;
  excluded_notice: string;
  warnings: string[];
  errors: string[];
}
