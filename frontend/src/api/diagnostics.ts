import { api } from './client'

export type Usage = {
  data_dir: string
  db_bytes: number
  total_bytes: number
  folders: { name: string; bytes: number; files: number }[]
}
export type Integrity = {
  ok: boolean
  missing_takes: number
  missing_take_examples: { project: string; file: string }[]
  missing_clips: number
  missing_clip_examples: { speaker: string; file: string }[]
  broken_adoptions: number
  unknown_files: number
  unknown_bytes: number
}

export const diagnostics = {
  usage: () => api<Usage>('/diagnostics/usage'),
  integrity: () => api<Integrity>('/diagnostics/integrity'),
  clearCache: () => api<{ freed_bytes: number; removed: number; kept: number }>('/diagnostics/cache/clear', { method: 'POST' }),
  log: (lines = 200) => api<{ lines: string[] }>(`/diagnostics/log?lines=${lines}`),
  report: () => api<{ path: string }>('/diagnostics/report', { method: 'POST' }),
  openFolder: (name: string) => api<{ path: string }>('/diagnostics/open-folder', { method: 'POST', body: JSON.stringify({ name }) }),
  openLogs: () => api<{ path: string }>('/diagnostics/open-logs', { method: 'POST' }),
  releaseVram: () => api<unknown>('/env/release-vram', { method: 'POST' }),
}
