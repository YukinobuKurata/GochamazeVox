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

export type ConvertMp3Request = {
  project_id?: string | null
  keep_adopted_wav?: boolean
  bitrate_kbps?: 128 | 192
}
export type ConvertMp3Preview = {
  ffmpeg_available: boolean
  bitrate_kbps: number
  wav_count: number
  skipped_adopted_count: number
  current_bytes: number
  estimated_mp3_bytes: number
  estimated_saved_bytes: number
}
export type ConvertMp3Result = {
  converted_count: number
  skipped_adopted_count: number
  before_bytes: number
  after_bytes: number
  saved_bytes: number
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
  previewConvertMp3: (body: ConvertMp3Request, signal?: AbortSignal) =>
    api<ConvertMp3Preview>('/diagnostics/convert-mp3/preview', {
      method: 'POST',
      body: JSON.stringify(body),
      ...(signal ? { signal } : {}),
    }),
  convertMp3: (body: ConvertMp3Request) =>
    api<ConvertMp3Result>('/diagnostics/convert-mp3', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
}
