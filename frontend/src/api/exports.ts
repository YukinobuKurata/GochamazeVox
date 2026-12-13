
import { api } from './client'

export interface ExportPreferences {
  folder: string
  audio_format?: 'wav' | 'mp3'
  combined_srt: boolean
  combined_wav: boolean
  gap_sec: number
  speaker_names: boolean
  per_line_srt: boolean
}

export interface AudioExportRequest extends Partial<ExportPreferences> {
  scope: 'all' | 'selected'
  line_ids?: string[]
}

interface AudioExportPreview {
  folder: string
  preferences: ExportPreferences
  audio_count: number
  unadopted_count: number
  stale_count: number
  examples: string[]
  estimated_bytes: number
}

interface AudioExportResult {
  id: string
  folder: string
  audio_count: number
  files: string[]
}

const path = (id: string) => `/projects/${encodeURIComponent(id)}/exports/audio`
const post = (body: AudioExportRequest): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })

export const audioExport = {
  preview: (id: string, body: AudioExportRequest, signal: AbortSignal) =>
    api<AudioExportPreview>(`${path(id)}/preview`, { ...post(body), signal }),
  save: (id: string, body: AudioExportRequest) => api<AudioExportResult>(path(id), post(body)),
}
