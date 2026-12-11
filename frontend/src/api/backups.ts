import { api } from './client'

type Preferences = { backup_dir: string; daily_backup_keep: number }
export type BackupEntry = { name: string; path: string; size: number; token: string } & (
  { invalid: true } |
  { invalid?: false; created_at: string; projects: number; takes: number; app_version: string; db_version: number }
)
export type BackupList = Preferences & {
  directory: string
  items: BackupEntry[]
  pending: string | null
  result: 'restored' | 'failed' | null
}
export type BackupProgress = { done: number; total: number }

function json(method: string, body: object) {
  return { method, body: JSON.stringify(body) }
}

export const backups = {
  list: () => api<BackupList>('/backups'),
  estimate: () => api<{ bytes: number }>('/backups/estimate'),
  progress: () => api<{ progress: BackupProgress | null }>('/backups/progress'),
  create: () => api<BackupEntry>('/backups', { method: 'POST' }),
  // start: where the dialog opens. A file path opens the folder that holds it (Q-12b).
  choose: (kind: 'folder' | 'zip', start = '') => api<{ path: string | null }>(
    `/backups/choose/${kind}`, json('POST', { start }),
  ),
  openFolder: () => api<{ path: string }>('/backups/open-folder', { method: 'POST' }),
  save: (preferences: Partial<Preferences>) => api<Preferences>('/backups/preferences', json('PATCH', preferences)),
  remove: (item: BackupEntry) => api<{ name: string }>(
    `/backups/${encodeURIComponent(item.name)}?token=${encodeURIComponent(item.token)}`, { method: 'DELETE' },
  ),
  restore: (item: BackupEntry) => api<{ pending: string }>(
    `/backups/${encodeURIComponent(item.name)}/restore`, json('POST', { token: item.token }),
  ),
  cancelRestore: () => api<{ pending: null }>('/backups/restore', { method: 'DELETE' }),
}

export const projectArchives = {
  duplicate: (id: string, copyTakes: boolean) => api<{ id: string }>(
    `/projects/${id}/duplicate`, json('POST', { copy_takes: copyTakes }),
  ),
  save: (id: string, directory: string) => api<{ path: string }>(`/projects/${id}/archive`, json('POST', { directory })),
  read: (path: string) => api<{ id: string }>('/projects/from-archive', json('POST', { path })),
}

// KB / MB as Windows Explorer shows them (1 KB = 1,024 bytes). Q-12 R-16.
export function formatBytes(bytes: number, locale: string) {
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let index = 0
  while (bytes >= 1024 && index < units.length - 1) {
    bytes /= 1024
    index += 1
  }
  return `${new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }).format(bytes)} ${units[index]}`
}
