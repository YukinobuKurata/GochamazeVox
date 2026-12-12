import { timestampSuffix } from '../app/fileNames'
import { api, apiResponse } from './client'

export type VoiceMode = 'reference' | 'voice_caption' | 'speaker_inversion' | 'none'
export type SpeakerSummary = {
  id: string
  slug: string
  display_name: string
  image_url: string | null
  voice_mode: VoiceMode
  ref_sets: string[]
  default_ref_set: string | null
  /** The speaker group the speaker is in; null for 「話者グループなし」 (docs/STAGE_S.md S-3). */
  speaker_group_id?: string | null
}
/** A box of registered speakers (S-3). Not a reference audio group (RefGroup). */
export type SpeakerGroup = { id: string; name: string }
export type SpeakerSettings = {
  slug: string
  display_name: string
  voice_mode: VoiceMode
  voice_caption: string
  default_style_caption: string
  default_speed: number | null
  seed_mode: 'random' | 'fixed'
  fixed_seed: number | null
  cfg: Record<string, number>
}
export type Clip = { id: string; name: string; verified: boolean; duration_sec: number | null }
export type RefGroup = { id: string; name: string; is_default: boolean; clips: Clip[] }
export type Speaker = SpeakerSettings & {
  id: string
  image_url: string | null
  si_name: string | null
  lora_name: string | null
  ref_sets: RefGroup[]
  speaker_group_id?: string | null
}

const url = (id: string) => `/characters/${encodeURIComponent(id)}`
const group = (id: string, groupId: string) => `${url(id)}/ref-sets/${encodeURIComponent(groupId)}`
const json = (method: string, value: object) => ({ method, body: JSON.stringify(value) })
const remove = { method: 'DELETE' }
const binary = (method: string, body: Blob) => ({ method, body, headers: { 'Content-Type': 'application/octet-stream' } })
const query = (params: Record<string, string>) => new URLSearchParams(params).toString()
let currentSelection: string | null = null
export const selectedSpeakerId = () => currentSelection
export function rememberSpeaker(id: string) {
  currentSelection = id
}
export function goToSpeaker(id: string) {
  rememberSpeaker(id)
  window.location.hash = 'characters'
}

export const speakers = {
  list: () => api<SpeakerSummary[]>('/characters'),
  detail: (id: string) => api<Speaker>(url(id)),
  add: (display_name: string, default_group_name: string) => api<Speaker>('/characters', json('POST', { display_name, default_group_name })),
  patch: (id: string, fields: Partial<SpeakerSettings> & { speaker_group_id?: string | null }) => api<Speaker>(url(id), json('PATCH', fields)),
  reorder: (ids: string[]) => api<{ saved: boolean }>('/characters/reorder', json('POST', { ids })),
  delete: (id: string) => api<{ deleted: boolean }>(url(id), remove),
  duplicate: (id: string, default_group_name: string) => api<Speaker>(`${url(id)}/duplicate?${query({ default_group_name })}`, { method: 'POST' }),
  download: async ({ id, slug }: Speaker) => {
    const response = await apiResponse(`${url(id)}/export`)
    const objectUrl = URL.createObjectURL(await response.blob())
    const anchor = document.createElement('a')
    anchor.href = objectUrl
    anchor.download = `${slug}${timestampSuffix()}.speaker.zip`
    anchor.click()
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
  },
  import: (file: File, default_group_name: string) => api<Speaker>(`/characters/import?${query({ default_group_name })}`, binary('POST', file)),
  open: (id: string) => api<{ opened: boolean }>(`${url(id)}/open`, { method: 'POST' }),
  image: (id: string, blob: Blob) => api<Speaker>(`${url(id)}/image`, binary('PUT', blob)),
  inversion: (id: string, file: File, model: string) => api<Speaker>(`${url(id)}/si?${query({ name: file.name, model })}`, binary('PUT', file)),
  lora: (id: string, body: Blob) => api<Speaker>(`${url(id)}/lora`, binary('PUT', body)),
  removeAsset: (id: string, kind: 'image' | 'si' | 'lora') => api<Speaker>(`${url(id)}/${kind}`, remove),
  addGroup: (id: string, name: string) => api<Speaker>(`${url(id)}/ref-sets`, json('POST', { name })),
  /** STAGE5B V-1: a trial voice or a take, into an existing group (`group_id`) or a new one (`new_group`). */
  addVoice: (id: string, body: ({ trial_id: string } | { take_id: string }) & ({ group_id: string } | { new_group: string }) & { use_reference?: boolean }) =>
    api<Speaker>(`${url(id)}/ref-sets/add-voice`, json('POST', body)),
  reorderGroups: (id: string, ids: string[]) => api<Speaker>(`${url(id)}/ref-sets/reorder`, json('POST', { ids })),
  patchGroup: (id: string, groupId: string, fields: { name?: string; is_default?: boolean }) => api<Speaker>(group(id, groupId), json('PATCH', fields)),
  deleteGroup: (id: string, groupId: string) => api<Speaker>(group(id, groupId), remove),
  addClip: (id: string, groupId: string, file: File, duration: number) => api<Speaker>(`${group(id, groupId)}/clips?${query({ name: file.name, duration: String(duration) })}`, binary('POST', file)),
  reorderClips: (id: string, groupId: string, ids: string[]) => api<Speaker>(`${group(id, groupId)}/clips/reorder`, json('POST', { ids })),
  revealClip: (id: string, groupId: string, clipId: string) =>
    api<{ opened: boolean }>(`${group(id, groupId)}/clips/${encodeURIComponent(clipId)}/reveal`, { method: 'POST' }),
  deleteClip: (id: string, groupId: string, clipId: string) => api<Speaker>(`${group(id, groupId)}/clips/${encodeURIComponent(clipId)}`, remove),
}

const speakerGroupUrl = (id: string) => `/speaker-groups/${encodeURIComponent(id)}`
/** Speaker groups (S-3b). Each call answers with the whole list, in order. */
export const speakerGroups = {
  list: () => api<SpeakerGroup[]>('/speaker-groups'),
  add: (name: string) => api<SpeakerGroup[]>('/speaker-groups', json('POST', { name })),
  rename: (id: string, name: string) => api<SpeakerGroup[]>(speakerGroupUrl(id), json('PATCH', { name })),
  reorder: (ids: string[]) => api<SpeakerGroup[]>('/speaker-groups/reorder', json('POST', { ids })),
  delete: (id: string) => api<SpeakerGroup[]>(speakerGroupUrl(id), remove),
}

/**
 * Speakers under their speaker group, in the groups' order, then 「話者グループなし」 (id '').
 * Empty groups stay so a new group can be seen; 「話者グループなし」 only when it has someone.
 */
export function bySpeakerGroup<T extends { speaker_group_id?: string | null }>(items: T[], groups: SpeakerGroup[]) {
  const known = new Set(groups.map((group) => group.id))
  const loose = items.filter((item) => !item.speaker_group_id || !known.has(item.speaker_group_id))
  return [
    ...groups.map((group) => ({ id: group.id, name: group.name as string | null, items: items.filter((item) => item.speaker_group_id === group.id) })),
    ...(loose.length ? [{ id: '', name: null as string | null, items: loose }] : []),
  ]
}
