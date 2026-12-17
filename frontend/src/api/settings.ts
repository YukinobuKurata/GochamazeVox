import { api } from './client'
import type { Locale } from '../i18n'
import type { GoogleStatus } from './work'

export type ColorMode = 'system' | 'light' | 'dark'
export type ModelKind = 'normal' | 'int8' | 'pdd4'
export type GenerationLocation = 'local' | 'colab'
export type NotifyMethod = 'sound' | 'windows' | 'both'
export type ColabGpu = 'A100' | 'L4' | 'T4' | 'G4' | 'H100'
export type AudioFormat = 'wav' | 'mp3'
export type Mp3BitrateKbps = 128 | 192

export const COLAB_GPUS: readonly ColabGpu[] = ['A100', 'L4', 'T4', 'G4', 'H100']

export type Settings = {
  language: Locale
  color_mode: ColorMode
  itts_v5_dir?: string
  itts_v5_python?: string
  model_kind?: ModelKind
  model_normal_path?: string
  pdd4_dir?: string
  pdd4_python?: string
  model_pdd4_path?: string
  model_int8_path?: string
  take_filename_template?: string
  export_filename_template?: string
  last_take_count?: number
  writeback_enabled?: boolean
  generation_location?: GenerationLocation
  colab_consented?: boolean
  colab_cli_path?: string
  colab_gpu_order?: ColabGpu[]
  colab_wait_limit_min?: number
  colab_retry_wait_sec?: number
  colab_idle_stop_min?: number
  colab_max_units_per_run?: number
  notify_enabled?: boolean
  notify_method?: NotifyMethod
  notify_on_stop?: boolean
  take_audio_format?: AudioFormat
  take_mp3_bitrate_kbps?: Mp3BitrateKbps
  ffmpeg_path?: string
}

export type AppInfo = {
  app_name: string
  version: string
  schema_version: number
  latest_schema_version: number
  python_version: string
  data_dir: string
}

export type EnvCheckItem = {
  key: string
  ok: boolean
  value: unknown
  hint: string | null
}

export type EnvCheckResult = {
  ok: boolean
  verified_commit: string
  items: EnvCheckItem[]
  worker: { versions?: Record<string, string | null> } | null
  ffmpeg?: { available: boolean; path: string | null }
}

export const getSettings = () => api<Settings>('/settings')
export const patchSettings = (changes: Partial<Settings>) =>
  api<Settings>('/settings', { method: 'PATCH', body: JSON.stringify(changes) })
export const getAppInfo = () => api<AppInfo>('/app/info')
export const getEnvCheck = (deep = false) =>
  api<EnvCheckResult>(`/env/check${deep ? '?deep=true' : ''}`)
export const googleSignOut = () =>
  api<GoogleStatus>('/google/sign-out', { method: 'POST' })
