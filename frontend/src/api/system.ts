import type {
  DiagnosticsResponse,
  SystemIntegrityResponse,
  SystemLogsResponse,
} from '../types/api';
import { buildQuery, requestJson } from './http';

export const systemApi = {
  getDiagnostics: (probeWorker = false) =>
    requestJson<DiagnosticsResponse>(`/api/v1/system/diagnostics?probe_worker=${probeWorker}`),
  getSettings: () => requestJson<Record<string, unknown>>('/api/v1/system/settings'),
  updateSettings: (patch: Record<string, unknown>) =>
    requestJson<Record<string, unknown>>('/api/v1/system/settings', {
      method: 'PUT',
      body: JSON.stringify(patch),
    }),
  exportSettings: () => requestJson<Record<string, unknown>>('/api/v1/system/settings/export'),
  importSettings: (
    payload: Record<string, unknown>,
    opts?: { include_naming?: boolean; include_engine?: boolean; include_paths?: boolean },
  ) =>
    requestJson<{
      settings: Record<string, unknown>;
      applied_keys: string[];
      ui_theme: 'system' | 'light' | 'dark' | null;
    }>('/api/v1/system/settings/import', {
      method: 'POST',
      body: JSON.stringify({
        payload,
        include_naming: opts?.include_naming ?? true,
        include_engine: opts?.include_engine ?? true,
        include_paths: opts?.include_paths ?? true,
      }),
    }),
  unloadModel: () =>
    requestJson<Record<string, unknown>>('/api/v1/system/unload-model', { method: 'POST' }),
  restartServer: () =>
    requestJson<{ status: string; port: number }>('/api/v1/system/restart', { method: 'POST' }),
  checkHealth: async (): Promise<boolean> => {
    try {
      const resp = await fetch('/api/v1/system/health', { cache: 'no-store' });
      if (!resp.ok) return false;
      const body = (await resp.json()) as { status?: string };
      return body.status === 'ok';
    } catch {
      return false;
    }
  },
  bootstrapLocalDefaults: () =>
    requestJson<{ created: string[]; skipped: string[] }>('/api/v1/system/bootstrap-local-defaults', {
      method: 'POST',
    }),
  browseFiles: (directory: string | null, kind: string) =>
    requestJson<{
      directory: string | null;
      parent?: string | null;
      allowed_roots: string[];
      entries: Array<{ name: string; path: string; is_dir: boolean; is_lora_dir: boolean; size?: number }>;
    }>('/api/v1/system/browse-files', {
      method: 'POST',
      body: JSON.stringify({ directory, kind }),
    }),
  nativePick: (
    kind: 'audio' | 'audio_multi' | 'speaker_inversion' | 'lora' | 'image' | 'model' | 'any' | 'directory',
    initial_dir?: string | null,
    title?: string | null,
  ) =>
    requestJson<{ cancelled: boolean; paths: string[]; path: string | null }>(
      '/api/v1/system/native-pick',
      {
        method: 'POST',
        body: JSON.stringify({ kind, initial_dir: initial_dir ?? null, title: title ?? null }),
      },
    ),
  openFolder: (file_path: string) =>
    requestJson<{ opened: string; fallback_to_parent?: boolean; missing_file?: string }>(
      '/api/v1/system/open-folder',
      {
        method: 'POST',
        body: JSON.stringify({ file_path }),
      },
    ),
  saveJsonDialog: (
    category: 'projects' | 'presets' | 'dictionaries' | 'settings' | 'mappings',
    suggested_filename: string,
    payload: Record<string, unknown>,
    title?: string,
  ) =>
    requestJson<{ cancelled: boolean; saved_path: string | null }>(
      '/api/v1/system/save-json-dialog',
      {
        method: 'POST',
        body: JSON.stringify({ category, suggested_filename, payload, title: title ?? '' }),
      },
    ),
  openJsonDialog: (
    category: 'projects' | 'presets' | 'dictionaries' | 'settings' | 'mappings',
    title?: string,
  ) =>
    requestJson<{
      cancelled: boolean;
      path: string | null;
      filename: string | null;
      payload: Record<string, unknown> | null;
    }>('/api/v1/system/open-json-dialog', {
      method: 'POST',
      body: JSON.stringify({ category, title: title ?? '' }),
    }),

  // Phase 5B: Integrity, Cache Cleanup & Logs
  getSystemIntegrity: (syncIncomplete = false) =>
    requestJson<SystemIntegrityResponse>(
      `/api/v1/system/integrity?sync_incomplete=${syncIncomplete ? 'true' : 'false'}`,
    ),
  cleanupCache: (body: { previews?: boolean; waveforms?: boolean; orphan_tmp?: boolean }) =>
    requestJson<{ deleted_files: number; freed_bytes: number; details: Record<string, number> }>(
      '/api/v1/system/cleanup-cache',
      { method: 'POST', body: JSON.stringify(body) },
    ),
  getSystemLogs: (lines = 120, level?: string) =>
    requestJson<SystemLogsResponse>(`/api/v1/system/logs${buildQuery({ lines, level })}`),
  exportDiagnosticsBundle: () =>
    requestJson<{ saved_path: string; filename: string; file_size: number }>(
      '/api/v1/system/diagnostics-bundle',
      { method: 'POST' },
    ),
};
