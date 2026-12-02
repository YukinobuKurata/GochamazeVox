import type { BackupInspectResponse, BackupListResponse, Project } from '../types/api';
import { requestJson } from './http';

export const backupsApi = {
  listBackups: () => requestJson<BackupListResponse>('/api/v1/backups'),
  createFullBackup: (body?: { include_audio?: boolean; note?: string }) =>
    requestJson<{
      filename: string;
      path: string;
      file_size: number;
      include_audio: boolean;
      audio_file_count: number;
      counts: Record<string, number>;
    }>('/api/v1/backups/full', {
      method: 'POST',
      body: JSON.stringify({
        include_audio: body?.include_audio ?? false,
        note: body?.note ?? '',
      }),
    }),
  createProjectBackup: (projectId: string, body?: { include_audio?: boolean; note?: string }) =>
    requestJson<{
      filename: string;
      path: string;
      project_name: string;
      file_size: number;
      include_audio: boolean;
      audio_file_count: number;
      counts: Record<string, number>;
    }>(`/api/v1/backups/projects/${projectId}`, {
      method: 'POST',
      body: JSON.stringify({
        include_audio: body?.include_audio ?? false,
        note: body?.note ?? '',
      }),
    }),
  inspectBackup: (body: { zip_path?: string | null; use_native_dialog?: boolean }) =>
    requestJson<BackupInspectResponse>('/api/v1/backups/inspect', {
      method: 'POST',
      body: JSON.stringify({
        zip_path: body.zip_path ?? null,
        use_native_dialog: body.use_native_dialog ?? false,
      }),
    }),
  restoreFullBackup: (zip_path: string, confirm: boolean) =>
    requestJson<{
      restored: boolean;
      pre_restore_backup_dir: string;
      restored_audio_files: number;
      counts: Record<string, number>;
    }>('/api/v1/backups/restore/full', {
      method: 'POST',
      body: JSON.stringify({ zip_path, confirm }),
    }),
  restoreProjectBackup: (zip_path: string, name_override?: string | null) =>
    requestJson<{
      restored: boolean;
      project: Project;
      imported_dialogues: number;
      restored_takes: number;
      restored_variants: number;
    }>('/api/v1/backups/restore/project', {
      method: 'POST',
      body: JSON.stringify({ zip_path, name_override: name_override ?? null }),
    }),
  deleteBackup: (filename: string) =>
    requestJson<{ deleted: boolean; filename: string }>(
      `/api/v1/backups/${encodeURIComponent(filename)}`,
      { method: 'DELETE' },
    ),
};
