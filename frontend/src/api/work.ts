import { api } from './client'

export type Voice = { mode: string; error: string | null; warnings: string[] }
export type Line = LineListState & {
  id: string; source_id: string; order: number; generate: boolean; speaker: string; text: string; reading: string
  voice_caption: string; ref_set_name: string; style_caption: string; speed: number | null; seed: number | null
  origin: 'source' | 'app'; in_source: boolean; passthrough: [string, string][]; cfg_override: Record<string, number>
  adopted_take_id: string | null; adopted_take_no: number | null; duration: number | null
  takes: number; unrated: number; rejected: number; best_rating: number | null
  adopted_variant?: { id: string; speed: number; style_caption: string; model_kind: 'normal' | 'pdd4' } | null
  stale: string[]; unsynced: string[]; generating: boolean; voice: Voice
  character: { slug: string | null; image: boolean; voice_mode: string | null; image_url?: string | null } | null
  dict_enabled: boolean; dict_on_reading: boolean
}
export type LinesResponse = { lines: Line[]; model: { kind: string; label: string } }
export type Project = {
  id: string; name: string; folder_name: string; folder_path?: string; project_code: string; description: string
  last_opened_at: string | null; source_kind: string | null; source_name: string | null
}
export type SourceInfo = {
  kind: 'google' | 'xlsx' | 'ods' | 'csv'; locator: string; tab_name: string; display_name: string; id_prefix: string
  last_imported_at: string | null; last_written_at: string | null; can_write: boolean; write_blocker: string | null
}
export type TakeConditions = {
  model: string | null; text: string | null; style_caption: string | null; voice_caption?: string | null
  voice: Record<string, unknown> | null; speed: number | null; warnings: string[] | null
  irodori_commit: string | null; messages: string[] | null; cfg: Record<string, number>
  line_detail?: TakeLineDetail | null
}
export type Take = {
  id: string; take_no: number; duration: number; rating: number | null; rejected: boolean; adopted: boolean
  seed: number; base_seed: number; candidate_index: number; created_at: string; file_deleted: boolean; path: string
  location: 'local' | 'colab' | 'external'; gpu_name: string | null
  conditions: TakeConditions
}
export type Job = {
  can_retry?: boolean
  id: string; line_id: string | null; kind: string; requested_count: number; done_count: number; status: string
  error_code: string | null; error_detail: string | null; source_id_text: string | null; speaker: string | null; text: string | null
}
export type GenStatus = {
  paused: boolean; interrupted: boolean
  current: {
    job_id: string; line_id: string; stage: string; step: { done: number; total: number } | null; chunk?: number; done_in_job?: number; requested_in_job?: number
    location?: 'local' | 'colab'; gpu?: string; attempt?: number; waited_sec?: number; units_est?: number; batch_lines?: number
  } | null
  takes: { done: number; total: number }; lines: { done: number; total: number }
  jobs: Record<'queued' | 'running' | 'paused' | 'failed' | 'done' | 'canceled', number>
  eta_sec: number | null
  engine: { state: string; model_loaded: boolean; model_precision: string | null; chunk_size: number; gpu: { name: string; total_mib: number } | null; last_error: string | null }
  colab: ColabRunnerState | null
}
export type ColabRunnerState = { location: 'colab'; state: 'stopped' | 'provisioning' | 'setup' | 'ready' | 'running' | 'stopping'; session: string | null; gpu: string | null; units_est: number; last_error: string | null; balance?: number | null }
export type ColabStatus = {
  runner: ColabRunnerState; consented: boolean; tested_cli_version: string
  cli_found?: boolean; cli_version?: string | null; logged_in?: boolean | null; balance?: number | null; rate_per_hour?: number | null; assignments?: number | null; error?: string
}
export type SendPreview = {
  text: string; model: string; voice_mode: string; ref_set: string | null; voice_caption: string | null; style_caption: string | null
  speed: number; cfg: Record<string, number>; warnings: string[]; error: string | null; error_params: Record<string, unknown>; dictionaries_applied: number
}

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) })
const post = (body?: unknown): RequestInit => ({ method: 'POST', ...(body === undefined ? {} : json(body)) })
const patch = (body: unknown): RequestInit => ({ method: 'PATCH', ...json(body) })

export type HistoryValues = Record<string, unknown>
export type HistoryChange = {
  target: 'line' | 'take'; id: string; expect: HistoryValues; set: HistoryValues
}
export const applyProjectHistory = (projectId: string, changes: HistoryChange[]) =>
  api<{ ok: boolean }>(`/projects/${projectId}/history/apply`, post({ changes }))

export const projects = {
  list: () => api<Project[]>('/projects'),
  get: (id: string) => api<Project & { source: SourceInfo | null }>(`/projects/${id}`),
  create: (name: string) => api<Project>('/projects', post({ name })),
  patch: (id: string, changes: { name?: string; description?: string }) => api<{ id: string }>(`/projects/${id}`, patch(changes)),
  open: (id: string) => api<{ id: string }>(`/projects/${id}/open`, post()),
  remove: (id: string) => api<{ id: string }>(`/projects/${id}`, { method: 'DELETE' }),
}
export const lines = {
  list: (projectId: string) => api<LinesResponse>(`/projects/${projectId}/lines`),
  patch: (id: string, changes: Record<string, unknown>) => api<{ id: string }>(`/lines/${id}`, patch(changes)),
  add: (projectId: string, body: { after_id?: string | null; speaker?: string; text?: string }) => api<{ id: string }>(`/projects/${projectId}/lines`, post(body)),
  paste: (projectId: string, text: string, afterId?: string | null) => api<{ ids: string[] }>(`/projects/${projectId}/lines/paste`, post({ text, after_id: afterId ?? null })),
  reorder: (projectId: string, lineId: string, afterId: string | null) => api<{ order: number }>(`/projects/${projectId}/lines/reorder`, post({ line_id: lineId, after_id: afterId })),
  bulk: (projectId: string, lineIds: string[], action: 'generate_on' | 'generate_off' | 'set' | 'ack_stale', values?: Record<string, unknown>) =>
    api<{ changed: number }>(`/projects/${projectId}/lines/bulk`, post({ line_ids: lineIds, action, values })),
  remove: (id: string) => api<{ id: string }>(`/lines/${id}`, { method: 'DELETE' }),
  sendPreview: (id: string) => api<SendPreview>(`/lines/${id}/send-preview`),
}
export const takes = {
  list: (lineId: string) => api<Take[]>(`/lines/${lineId}/takes`),
  patch: (id: string, changes: { rating?: number | null; rejected?: boolean }) => api<{ id: string }>(`/takes/${id}`, patch(changes)),
  adopt: (lineId: string, takeId: string | null) => api<{ id: string }>(`/lines/${lineId}/adopt`, post({ take_id: takeId })),
  deleteRejected: (lineId: string) => api<{ removed: number }>(`/lines/${lineId}/takes/delete-rejected`, post()),
  openFolder: (id: string) => api<{ id: string }>(`/takes/${id}/open-folder`, post()),
  audioUrl: (id: string) => `/api/v1/takes/${id}/audio`,
  waveform: (id: string) => api<{ duration_sec: number; peaks: number[] }>(`/takes/${encodeURIComponent(id)}/waveform`),
}
export const generation = {
  create: (body: { project_id: string; line_ids: string[]; count: number; no_lora?: boolean; base_seed?: number; confirm_over_limit?: boolean; location?: 'local' | 'colab' }) =>
    api<{ job_ids: string[]; skipped_line_ids: string[] }>('/generation/jobs', post(body)),
  status: () => api<GenStatus>('/generation/status'),
  jobs: () => api<Job[]>('/generation/jobs'),
  pause: () => api<GenStatus>('/generation/pause', post()),
  resume: () => api<GenStatus>('/generation/resume', post()),
  cancel: () => api<GenStatus>('/generation/cancel', post()),
  retry: (id: string) => api<GenStatus>(`/generation/jobs/${id}/retry`, post()),
  remove: (id: string) => api<GenStatus>(`/generation/jobs/${id}`, { method: 'DELETE' }),
  switchToLocal: () => api<GenStatus & { moved: number }>('/generation/switch-to-local', post()),
}
export const colab = {
  status: (check = false) => api<ColabStatus>(`/colab/status${check ? '?check=true' : ''}`),
  login: () => api<{ opened: boolean }>('/colab/login', post()),
  stop: () => api<{ released: boolean }>('/colab/stop', post()),
}
export type ImportPreview = {
  preview_id: string; source: { kind: string; display_name: string; tab_name: string; last_imported_at: string | null }
  columns: { known: string[]; passthrough: string[] }
  new: { id: string; row: number; speaker: string; text: string; order: string }[]
  changes: { line_id: string; id: string; row: number; columns: { key: string; before: string; after: string }[] }[]
  passthrough_only: { line_id: string; id: string; columns: string[] }[]
  gone: { line_id: string; id: string; speaker: string; text: string; takes?: number }[]
  restored: { line_id: string; id: string }[]
  conflicts: { conflict_id: string; line_id: string; id: string; key: string; app: string; source: string }[]
  issues: { code: string; row: number | null; id: string | null; params: Record<string, unknown> }[]
  next_id: number
}
export type WritebackPreview = {
  preview_id: string; source: { kind: string; display_name: string; tab_name: string; last_written_at: string | null }
  writes: { id: string; key: string; source: string; app: string }[]
  result_writes: { id: string; key: string; source: string; app: string }[]
  conflicts: { conflict_id: string; id: string; key: string; app: string; source: string }[]
  source_changed: number
  unwritable: { id: string; key: string }[]
  new_columns: string[]
  appended: { id: string; speaker: string; text: string }[]
  reorder: { available: boolean; requested: boolean; moves: number[][]; moved_ids?: string[]; blocked_by: string[]; guide?: string }
  backup_folder: string | null; warnings: string[]; nothing_to_write: boolean
}
export const sync = {
  importPreview: (id: string) => api<ImportPreview>(`/projects/${id}/import/preview`, post()),
  importApply: (id: string, previewId: string, choices: Record<string, string>) => api<Record<string, number>>(`/projects/${id}/import/apply`, post({ preview_id: previewId, choices })),
  writebackPreview: (id: string, reorderRows: boolean) => api<WritebackPreview>(`/projects/${id}/writeback/preview`, post({ reorder_rows: reorderRows })),
  writebackApply: (id: string, previewId: string, choices: Record<string, string>, reorderRows: boolean) =>
    api<Record<string, number | string | null>>(`/projects/${id}/writeback/apply`, post({ preview_id: previewId, choices, reorder_rows: reorderRows })),
  inspect: (kind: string, locator: string) => api<{ tabs: { name: string; id: string | null }[]; selected_tab_id?: string | null }>('/sources/inspect', post({ kind, locator })),
  connect: (id: string, body: { kind: string; locator: string; tab_name: string; id_prefix: string }) => api<SourceInfo>(`/projects/${id}/source`, { method: 'PUT', ...json(body) }),
  disconnect: (id: string) => api<{ ok: boolean }>(`/projects/${id}/source`, { method: 'DELETE' }),
}
export type GoogleStatus = { has_client_secret: boolean; signed_in: boolean; can_write: boolean; sign_in: string; error: string | null; writeback_enabled: boolean }
export const google = {
  status: () => api<GoogleStatus>('/google/status'),
  signIn: () => api<GoogleStatus>('/google/sign-in', post()),
  clientSecret: (path: string) => api<GoogleStatus>('/google/client-secret', post({ path })),
}
export const files = {
  choose: (kind: 'file' | 'folder', filter?: string, start?: string) =>
    api<{ path: string | null }>('/files/choose', post({ kind, filter, ...(start ? { start } : {}) })),
}
// Show in Explorer a file or folder this app has just written (Q-12 R-8, R-13).
export const system = { reveal: (path: string) => api<{ path: string }>('/system/reveal', post({ path })) }

// --- fixes-A ---
type LineListState = {
  playback: { id: string; take_no: number; kind: 'adopted' | 'best' | 'latest'; rejected: boolean } | null
  failed: boolean
}
export const restoreLine = (id: string) => api<{ id: string }>(`/lines/${id}/restore`, post())
export const listCharacters = () => api<{ display_name: string; ref_sets: string[] }[]>('/characters')
// --- fixes-C ---
export type PastePreviewResult = { mode: 'table' | 'simple'; add: number; skip: number; renumbered?: number; columns: string[]; passthrough: string[] }
export type SourcePick = { kind: 'google' | 'xlsx' | 'ods' | 'csv'; locator: string; tab_name: string; id_prefix: string }
export const pasteApi = {
  preview: (projectId: string, text: string, renumberDuplicates = false) =>
    api<PastePreviewResult>(`/projects/${projectId}/lines/paste/preview`, post({ text, renumber_duplicates: renumberDuplicates })),
  apply: (projectId: string, text: string, afterId?: string | null, renumberDuplicates = false) =>
    api<{ ids: string[]; added: number; skipped: number; renumbered: number; mode: string }>(
      `/projects/${projectId}/lines/paste`,
      post({ text, after_id: afterId ?? null, renumber_duplicates: renumberDuplicates }),
    ),
}
export const newSourceApi = {
  preview: (body: SourcePick) => api<ImportPreview>('/sources/import/preview', post(body)),
  createProject: (name: string, previewId: string) =>
    api<{ project: Project; added: number }>('/projects/from-source', post({ name, preview_id: previewId })),
}

// --- f2-A ---
export const duplicateLine = (id: string) => api<{ id: string }>(`/lines/${id}/duplicate`, post())
export const duplicateLines = (projectId: string, ids: string[]) =>
  api<{ ids: string[] }>(`/projects/${projectId}/lines/duplicate`, post({ line_ids: ids }))
// --- f2-C ---
export const restoreProject = (id: string) => api<{ id: string }>(`/projects/${id}/restore`, post())
export const projectLocations = {
  openFolder: (id: string) => api<{ id: string }>(`/projects/${id}/open-folder`, post()),
  revealSource: (id: string) => api<{ id: string; kind: string; url?: string }>(`/projects/${id}/source/reveal`, post()),
}
export const openExternalUrl = (url: string) => api<{ opened: boolean }>('/system/open-url', post({ url }))

// P-12: the app window's size, applied by start.ps1 at the next launch
export const saveAppWindow = (size: { width: number; height: number; maximized: boolean }) =>
  api<{ saved: boolean }>('/system/app-window', { method: 'PUT', ...json(size) })

// --- 5a-C ---
export type TakeLineDetail = {
  reading: string
  style_caption: string
  ref_set_name: string
  voice_caption: string
  speed: number | null
  seed: number | null
  cfg_override: Record<string, number>
}
export type ScriptExportFormat = 'csv' | 'xlsx' | 'google'
export type ScriptExportResult = {
  format: ScriptExportFormat
  path: string | null
  spreadsheet_id: string | null
  url: string | null
  tab_name: string
  lines: number
  connected: boolean
  source: SourceInfo | null
}
export const scriptExport = {
  save: (projectId: string, body: { format: ScriptExportFormat; path?: string; title?: string; connect_as_source: boolean; overwrite?: boolean }) =>
    api<ScriptExportResult>(`/projects/${projectId}/script/export`, post(body)),
  chooseSavePath: (filter: 'csv' | 'xlsx', defaultName: string, start = '') =>
    api<{ path: string | null }>('/files/choose', post({
      kind: 'save', filter, default_name: defaultName, ...(start ? { start } : {}),
    })),
}
// --- /5a-C ---

export type Activity = {
  seq: number; at: string; origin: 'GUI' | 'CLI' | 'MCP' | 'unknown'
  action: 'generate' | 'resume' | 'retry' | 'job' | 'edit' | 'add' | 'take' | 'adopt' | 'import' | 'project' | 'source' | 'entry' | 'export'
  result: 'done' | 'failed' | 'started' | 'queued' | 'canceled' | 'paused'
  line_id: string | null; target_id: string | null; request_id: string | null
  details: Record<string, number | string | null>
}

export const listActivity = (id: string, params: URLSearchParams, signal: AbortSignal) =>
  api<Activity[]>(`/projects/${id}/activity?${params}`, { signal })
