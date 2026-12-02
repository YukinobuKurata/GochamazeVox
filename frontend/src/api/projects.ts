import type { Project } from '../types/api';
import { requestJson } from './http';

export interface AudioExportRequestBody {
  selection_mode?: 'adopted_only' | 'adopted_or_latest';
  character_ids?: string[] | null;
  categories?: string[] | null;
  dialogue_character_ids?: string[] | null;
  filename_template?: string | null;
  output_dir?: string | null;
  include_json_manifest?: boolean;
  include_csv_manifest?: boolean;
  escape_csv_formulas?: boolean;
}

interface AudioExportSkippedItem {
  dialogue_character_id: string;
  order_index: number;
  external_id: string;
  character_name: string;
  text_preview: string;
  reason: string;
}

interface ProjectCopyResult {
  project: Project;
  imported_dialogues: number;
  imported_assignments: number;
  created_characters: string[];
}

export const projectsApi = {
  listProjects: () => requestJson<Project[]>('/api/v1/projects'),
  createProject: (body: { name: string; description?: string; project_type?: string }) =>
    requestJson<Project>('/api/v1/projects', { method: 'POST', body: JSON.stringify(body) }),
  updateProject: (projectId: string, patch: Record<string, unknown>) =>
    requestJson<Project>(`/api/v1/projects/${projectId}`, {
      method: 'PATCH',
      body: JSON.stringify(patch),
    }),
  deleteProject: (projectId: string) =>
    requestJson<{ deleted: boolean }>(`/api/v1/projects/${projectId}`, { method: 'DELETE' }),
  exportProject: (projectId: string) =>
    requestJson<Record<string, unknown>>(`/api/v1/projects/${projectId}/export`),
  openProjectOutputFolder: (projectId: string) =>
    requestJson<{ opened: string; created: boolean; is_empty: boolean }>(
      `/api/v1/projects/${projectId}/open-output-folder`,
      { method: 'POST' },
    ),
  duplicateProject: (projectId: string, name?: string) =>
    requestJson<ProjectCopyResult>(`/api/v1/projects/${projectId}/duplicate`, {
      method: 'POST',
      body: JSON.stringify(name ? { name } : {}),
    }),
  previewAudioExport: (projectId: string, body: AudioExportRequestBody) =>
    requestJson<{
      project_id: string;
      project_name: string;
      filename_template: string;
      output_dir: string;
      export_count: number;
      skipped_count: number;
      items: Array<{
        order_index: number;
        external_id: string;
        character_name: string;
        take_number: number;
        is_adopted: boolean;
        duration_ms: number;
        output_filename: string;
      }>;
      skipped: AudioExportSkippedItem[];
    }>(`/api/v1/projects/${projectId}/export-audio/preview`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  executeAudioExport: (projectId: string, body: AudioExportRequestBody) =>
    requestJson<{
      project_id: string;
      output_dir: string;
      exported_count: number;
      skipped_count: number;
      verified: boolean;
      verify_errors: string[];
      manifest_json_path: string | null;
      manifest_csv_path: string | null;
      items: Array<{
        order_index: number;
        external_id: string;
        character_name: string;
        take_number: number;
        relative_audio_path: string;
        duration_ms: number;
      }>;
      skipped: AudioExportSkippedItem[];
    }>(`/api/v1/projects/${projectId}/export-audio`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  importProject: (payload: Record<string, unknown>, name_override?: string | null) =>
    requestJson<ProjectCopyResult>('/api/v1/projects/import', {
      method: 'POST',
      body: JSON.stringify({ payload, name_override: name_override || null }),
    }),
};
