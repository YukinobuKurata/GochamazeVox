import { useI18n, type MessageKey } from '../../i18n'

export type SettingsSectionId =
  | 's-general'
  | 's-engine'
  | 's-files'
  | 's-google'
  | 's-generation'
  | 's-backup'
  | 's-diagnostics'
  | 's-transfer'
  | 's-about'

export const SETTINGS_SECTIONS: readonly { id: SettingsSectionId; labelKey: MessageKey }[] = [
  { id: 's-general', labelKey: 'settings.nav.general' },
  { id: 's-engine', labelKey: 'settings.nav.engine' },
  { id: 's-files', labelKey: 'settings.nav.files' },
  { id: 's-google', labelKey: 'settings.nav.google' },
  { id: 's-generation', labelKey: 'settings.nav.generation' },
  { id: 's-backup', labelKey: 'settings.nav.backup' },
  { id: 's-diagnostics', labelKey: 'settings.nav.diagnostics' },
  { id: 's-transfer', labelKey: 'settings.nav.transfer' },
  { id: 's-about', labelKey: 'settings.nav.about' },
]

type Props = {
  activeId: SettingsSectionId
  issues: Partial<Record<SettingsSectionId, boolean>>
  onSelect: (id: SettingsSectionId) => void
}

export function SettingsNav({ activeId, issues, onSelect }: Props) {
  const { t } = useI18n()
  return (
    <nav className="settings-nav" aria-label={t('settings.nav.label')}>
      {SETTINGS_SECTIONS.map((section) => (
        <button
          key={section.id}
          type="button"
          className="settings-nav-btn"
          aria-current={activeId === section.id ? 'location' : undefined}
          onClick={() => onSelect(section.id)}
        >
          <span>{t(section.labelKey)}</span>
          {issues[section.id] && (
            <span
              className="settings-nav-issue"
              title={t('settings.nav.issue')}
              aria-label={t('settings.nav.issue')}
            >
              ●
            </span>
          )}
        </button>
      ))}
    </nav>
  )
}
