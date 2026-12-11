import { api } from './client'

export type DictionaryKind = 'common' | 'character' | 'project'
export type MatchMode = 'exact' | 'word_boundary' | 'case_insensitive'
export type Dictionary = {
  id: string; kind: DictionaryKind; owner_id: string | null; name: string
  project_ids: string[]; use_for_new_projects: boolean
  /** How many words are registered (docs/STAGE_S.md S-2c). */
  entry_count: number
  /** For a speaker's dictionary: the speaker's speaker group, if any (S-2d). */
  speaker_group_id?: string | null
}
export type DictionaryProject = { id: string; name: string }
export type Catalog = { dictionaries: Dictionary[]; projects: DictionaryProject[]; speaker_groups?: { id: string; name: string }[] }
export type EntryInput = { surface: string; reading: string; match_mode: MatchMode; enabled: boolean; memo: string }
export type Entry = EntryInput & { id: string; usage: number }
export type Impact = {
  count: number
  projects: { id: string; name: string; lines: { id: string; source_id: string; text: string; before: string; after: string }[] }[]
}
/** S-8: what moving or copying an entry would do (or did, with `apply`). */
export type TransferLook = { conflict: boolean; impact: Impact; id: string | null }
export type AppliedText = { text: string; spans: [start: number, end: number][] }
type EditResult = { id: string; impact: Impact; usage: Record<string, number> }
export type ImportPreview = { add: number; replace: number; entries: EntryInput[]; token: string }
export type ImportSource =
  | { format: 'csv' | 'json'; content: string }
  | { format: 'google'; locator: string; tab_name: string }
export type FileFormat = 'csv' | 'json'

function request(method: string, body?: unknown): RequestInit {
  return { method, body: body === undefined ? undefined : JSON.stringify(body) }
}
const root = '/dictionaries'
const dictionary = (id: string) => `${root}/${encodeURIComponent(id)}`
const entry = (id: string, entryId: string) => `${dictionary(id)}/entries/${encodeURIComponent(entryId)}`
const project = (id: string) => `/projects/${encodeURIComponent(id)}/dictionaries`

export const dictionaries = {
  catalog: () => api<Catalog>(root),
  create: (name: string) => api<{ id: string }>(root, request('POST', { name })),
  rename: (id: string, name: string) => api<null>(dictionary(id), request('PATCH', { name })),
  delete: (id: string) => api<null>(dictionary(id), request('DELETE')),
  order: (ids: string[]) => api<null>(`${root}/order`, request('PUT', { ids })),
  entries: (id: string) => api<Entry[]>(`${dictionary(id)}/entries`),
  addEntry: (id: string, body: EntryInput) => api<EditResult>(`${dictionary(id)}/entries`, request('POST', body)),
  editEntry: (id: string, entryId: string, body: EntryInput) => api<EditResult>(entry(id, entryId), request('PUT', body)),
  deleteEntry: (id: string, entryId: string) => api<EditResult>(entry(id, entryId), request('DELETE')),
  entryOrder: (id: string, ids: string[]) => api<null>(`${dictionary(id)}/entries/order`, request('PUT', { ids })),
  transfer: (id: string, entryId: string, body: { target_id: string; mode: 'move' | 'copy'; overwrite?: boolean; apply?: boolean }) =>
    api<TransferLook>(`${entry(id, entryId)}/transfer`, request('POST', body)),
  impact: (id: string, entryId: string) =>
    api<Impact>(`${dictionary(id)}/impact?entry_id=${encodeURIComponent(entryId)}`, request('POST')),
  applyText: (id: string, text: string) =>
    api<AppliedText>(`${dictionary(id)}/apply-text`, request('POST', { text })),
  projectChoices: (id: string) => api<string[]>(project(id)),
  setProjectChoices: (id: string, ids: string[]) => api<string[]>(project(id), request('PUT', { ids })),
  setDictionaryChoices: (id: string, project_ids: string[], use_for_new_projects: boolean) =>
    api<null>(`${dictionary(id)}/projects`, request('PUT', { project_ids, use_for_new_projects })),
  export: (id: string, format: FileFormat) => api<{ content: string }>(`${dictionary(id)}/export?format=${format}`),
  importPreview: (id: string, source: ImportSource) =>
    api<ImportPreview>(`${dictionary(id)}/import/preview`, request('POST', source)),
  importApply: (id: string, { entries, token }: ImportPreview) =>
    api<ImportPreview>(`${dictionary(id)}/import/apply`, request('POST', { entries, token })),
}
