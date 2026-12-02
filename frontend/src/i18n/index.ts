export {
  EnsureI18nProvider,
  I18nProvider,
  formatTemplate,
  translate,
  translateDynamic,
  useI18n,
  type I18nContextValue,
  type TranslationParams,
} from './I18nContext';
export { en } from './en';
export { ja, type TranslationDict, type TranslationKey } from './ja';
export {
  LOCALE_STORAGE_KEY,
  applyDocumentLang,
  computeQuickToggleLocale,
  detectBrowserLocale,
  getActiveLocale,
  normalizeLocaleTag,
  readStoredLocalePreference,
  resolveLocale,
  setActiveRuntimeLocale,
  setLocalePreference,
  type Locale,
  type LocalePreference,
} from './locale';
