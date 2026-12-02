import { Globe, Monitor } from 'lucide-react';
import { useI18n, type Locale, type LocalePreference } from '../../i18n';

interface QuickLanguageToggleProps {
  preference?: LocalePreference;
  locale?: Locale;
  onQuickToggle?: () => void;
}

/** Compact header quick toggle (switches between JA and EN). */
export function QuickLanguageToggle({
  preference: prefProp,
  locale: localeProp,
  onQuickToggle,
}: QuickLanguageToggleProps = {}) {
  const i18n = useI18n();
  const preference = prefProp ?? i18n.preference;
  const locale = localeProp ?? i18n.locale;
  const handleToggle = onQuickToggle ?? i18n.toggleLocale;

  const nextLabel = locale === 'ja' ? i18n.t('lang.switchToEn') : i18n.t('lang.switchToJa');
  const currentLangName = locale === 'ja' ? i18n.t('lang.jaName') : i18n.t('lang.enName');
  const stateHint =
    preference === 'auto'
      ? i18n.t('lang.autoWith', { lang: currentLangName })
      : locale === 'ja'
        ? i18n.t('lang.jaPinned')
        : i18n.t('lang.enPinned');

  return (
    <button
      type="button"
      className="ghost small lang-toggle-btn"
      data-testid="language-toggle"
      title={i18n.t('lang.toggleTitle', { next: nextLabel, state: stateHint })}
      aria-label={nextLabel}
      onClick={handleToggle}
    >
      <Globe size={13} aria-hidden="true" />
      <span className={locale === 'ja' ? 'lang-active' : 'lang-muted'}>JA</span>
      <span className="lang-sep" aria-hidden="true">/</span>
      <span className={locale === 'en' ? 'lang-active' : 'lang-muted'}>EN</span>
    </button>
  );
}

interface LanguagePreferenceSelectorProps {
  preference?: LocalePreference;
  browserLocale?: Locale;
  onChange?: (pref: LocalePreference) => void;
}

/** Explicit three-state language selector for the Settings surface. */
export function LanguagePreferenceSelector({
  preference: prefProp,
  browserLocale: browserProp,
  onChange,
}: LanguagePreferenceSelectorProps = {}) {
  const i18n = useI18n();
  const preference = prefProp ?? i18n.preference;
  const browserLocale = browserProp ?? i18n.browserLocale;
  const handleChange = onChange ?? i18n.setPreference;

  const browserLangName =
    browserLocale === 'ja' ? i18n.t('lang.jaName') : i18n.t('lang.enName');

  return (
    <div className="segmented" role="group" aria-label={i18n.t('lang.selectorAria')}>
      <button
        type="button"
        className={preference === 'auto' ? 'active' : ''}
        onClick={() => handleChange('auto')}
      >
        <Monitor size={13} /> {i18n.t('lang.autoOption', { lang: browserLangName })}
      </button>
      <button
        type="button"
        className={preference === 'ja' ? 'active' : ''}
        onClick={() => handleChange('ja')}
      >
        <Globe size={13} /> {i18n.t('lang.jaName')}
      </button>
      <button
        type="button"
        className={preference === 'en' ? 'active' : ''}
        onClick={() => handleChange('en')}
      >
        <Globe size={13} /> {i18n.t('lang.enName')}
      </button>
    </div>
  );
}
