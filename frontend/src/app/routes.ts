import type { MessageKey } from '../i18n'

export const TABS = [
  { id: 'projects', labelKey: 'tab.projects' },
  { id: 'characters', labelKey: 'tab.characters' },
  { id: 'dictionary', labelKey: 'tab.dictionary' },
  { id: 'settings', labelKey: 'tab.settings' },
] as const satisfies readonly { id: string; labelKey: MessageKey }[]

export type TabId = (typeof TABS)[number]['id']

export function tabFromHash(hash: string): TabId {
  const id = hash.replace(/^#\/?/, '')
  return TABS.find((tab) => tab.id === id)?.id ?? 'projects'
}
