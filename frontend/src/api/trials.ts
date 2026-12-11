import { api } from './client'

// Trial voices and dictionary try-reads (docs/STAGE5A.md "試し生成の API", docs/STAGE5B.md K-0).

export type TrialKind = 'trial' | 'try_read'
export type TrialRequest = {
  kind?: TrialKind
  character_id?: string
  speaker?: string
  text: string
  reading?: string
  style_caption?: string
  ref_set_name?: string
  voice_caption?: string
  speed?: number | null
  seed?: number | null
  cfg_override?: Record<string, number>
  count?: number
  project_id?: string
  dictionary_id?: string
  use_dictionaries?: boolean
  location?: 'local' | 'colab'
}
export type Trial = {
  id: string
  job_id: string
  kind: TrialKind
  character_id: string | null
  dictionary_id: string | null
  project_id: string | null
  input: Partial<TrialRequest>
  sent_text: string
  duration: number | null
  sample_rate: number | null
  seed: number | null
  created_at: string
}
export type TrialJobStatus = 'queued' | 'running' | 'paused' | 'failed'
export type TrialJob = {
  job_id: string
  kind: TrialKind
  status: TrialJobStatus
  requested: number
  done: number
  error_code: string | null
  created_at: string
  character_id: string | null
  dictionary_id: string | null
}
export type TrialFilter = { kind?: TrialKind; character_id?: string; dictionary_id?: string }

function query(filter: TrialFilter): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filter)) if (value) params.set(key, value)
  const text = params.toString()
  return text ? `?${text}` : ''
}

/** Whether a waiting or failed job belongs to the trials shown for this filter. */
export function jobMatches(job: TrialJob, filter: TrialFilter): boolean {
  return (!filter.kind || job.kind === filter.kind)
    && (!filter.character_id || job.character_id === filter.character_id)
    && (!filter.dictionary_id || job.dictionary_id === filter.dictionary_id)
}

const one = (id: string) => `/trials/${encodeURIComponent(id)}`

export const trials = {
  create: (body: TrialRequest) => api<{ job_id: string }>('/trials', { method: 'POST', body: JSON.stringify(body) }),
  list: (filter: TrialFilter = {}) => api<{ trials: Trial[]; jobs: TrialJob[] }>(`/trials${query(filter)}`),
  audioUrl: (id: string) => `/api/v1${one(id)}/audio`,
  remove: (id: string) => api<{ id: string }>(one(id), { method: 'DELETE' }),
  removeAll: (filter: TrialFilter = {}) => api<{ deleted: number }>(`/trials${query(filter)}`, { method: 'DELETE' }),
  dismissJob: (jobId: string) => api<{ job_id: string }>(`/trials/jobs/${encodeURIComponent(jobId)}`, { method: 'DELETE' }),
  openFolder: () => api<{ path: string }>('/trials/open-folder', { method: 'POST' }),
}
