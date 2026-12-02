import { Monitor, Moon, Sun } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { ResolvedTheme, ThemePreference } from '../../utils/theme';

interface QuickThemeToggleProps {
  preference: ThemePreference;
  resolved: ResolvedTheme;
  onQuickToggle: () => void;
}

/** Compact header quick toggle (switches between rendered scheme and its opposite). */
export function QuickThemeToggle({
  preference,
  resolved,
  onQuickToggle,
}: QuickThemeToggleProps) {
  const { t } = useI18n();
  const nextLabel = resolved === 'dark' ? t('theme.switchToLight') : t('theme.switchToDark');
  const modeLabel = resolved === 'dark' ? t('theme.dark') : t('theme.light');
  const stateHint =
    preference === 'system'
      ? t('theme.systemWith', { mode: modeLabel })
      : resolved === 'dark'
        ? t('theme.darkPinned')
        : t('theme.lightPinned');

  return (
    <button
      type="button"
      className="ghost icon-btn"
      title={t('theme.toggleTitle', { next: nextLabel, state: stateHint })}
      aria-label={nextLabel}
      onClick={onQuickToggle}
    >
      {resolved === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
    </button>
  );
}

interface ThemePreferenceSelectorProps {
  preference: ThemePreference;
  systemTheme: ResolvedTheme;
  onChange: (pref: ThemePreference) => void;
}

/** Explicit three-state selector for the Settings surface. */
export function ThemePreferenceSelector({
  preference,
  systemTheme,
  onChange,
}: ThemePreferenceSelectorProps) {
  const { t } = useI18n();
  const sysLabel = systemTheme === 'dark' ? t('theme.dark') : t('theme.light');
  return (
    <div className="segmented" role="group" aria-label={t('theme.selectorAria')}>
      <button
        type="button"
        className={preference === 'system' ? 'active' : ''}
        onClick={() => onChange('system')}
      >
        <Monitor size={13} /> {t('theme.systemOption', { mode: sysLabel })}
      </button>
      <button
        type="button"
        className={preference === 'light' ? 'active' : ''}
        onClick={() => onChange('light')}
      >
        <Sun size={13} /> {t('theme.light')}
      </button>
      <button
        type="button"
        className={preference === 'dark' ? 'active' : ''}
        onClick={() => onChange('dark')}
      >
        <Moon size={13} /> {t('theme.dark')}
      </button>
    </div>
  );
}
