import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { en } from './en';
import { ja, type TranslationKey } from './ja';
import {
  LOCALE_STORAGE_KEY,
  applyDocumentLang,
  computeQuickToggleLocale,
  detectBrowserLocale,
  readStoredLocalePreference,
  resolveLocale,
  setActiveRuntimeLocale,
  setLocalePreference,
  type Locale,
  type LocalePreference,
} from './locale';

export type TranslationParams = Record<string, string | number>;

const DICTS: Record<Locale, Record<string, string>> = {
  ja,
  en,
};

export function formatTemplate(template: string, params?: TranslationParams): string {
  if (!params) return template;
  return template.replace(/\{([a-zA-Z0-9_]+)\}/g, (match, key: string) => {
    const val = params[key];
    return val === undefined ? match : String(val);
  });
}

export function translate(
  locale: Locale,
  key: TranslationKey,
  params?: TranslationParams,
): string {
  const dict = DICTS[locale] ?? ja;
  const raw = dict[key] ?? ja[key] ?? key;
  return formatTemplate(raw, params);
}

export function translateDynamic(
  locale: Locale,
  key: string,
  fallback: string,
  params?: TranslationParams,
): string {
  const dict = DICTS[locale] ?? ja;
  const raw = dict[key] ?? ja[key as TranslationKey] ?? fallback;
  return formatTemplate(raw, params);
}

export interface I18nContextValue {
  locale: Locale;
  preference: LocalePreference;
  browserLocale: Locale;
  setPreference: (pref: LocalePreference) => void;
  toggleLocale: () => void;
  t: (key: TranslationKey, params?: TranslationParams) => string;
  td: (key: string, fallback: string, params?: TranslationParams) => string;
}

const DEFAULT_I18N_VALUE: I18nContextValue = {
  locale: 'ja',
  preference: 'ja',
  browserLocale: 'ja',
  setPreference: (pref) => {
    setLocalePreference(pref);
  },
  toggleLocale: () => {
    setLocalePreference('en');
  },
  t: (key, params) => translate('ja', key, params),
  td: (key, fallback, params) => translateDynamic('ja', key, fallback, params),
};

const I18nContext = createContext<I18nContextValue>(DEFAULT_I18N_VALUE);
const HasI18nProviderContext = createContext<boolean>(false);

interface I18nProviderProps {
  children: ReactNode;
  initialPreference?: LocalePreference;
}

export function I18nProvider({ children, initialPreference }: I18nProviderProps) {
  const [browserLocale, setBrowserLocale] = useState<Locale>(() => detectBrowserLocale());
  const [preference, setPrefState] = useState<LocalePreference>(
    () => initialPreference ?? readStoredLocalePreference(),
  );
  const locale = resolveLocale(preference, browserLocale);

  // Sync runtime locale synchronously so API calls fired on initial render carry Accept-Language
  setActiveRuntimeLocale(locale);

  useEffect(() => {
    applyDocumentLang(locale);
  }, [locale]);

  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === LOCALE_STORAGE_KEY || e.key === null) {
        const next = readStoredLocalePreference();
        setPrefState(next);
        applyDocumentLang(resolveLocale(next, detectBrowserLocale()));
      }
    };
    const onLanguageChange = () => {
      const nextBrowser = detectBrowserLocale();
      setBrowserLocale(nextBrowser);
    };
    window.addEventListener('storage', onStorage);
    window.addEventListener('languagechange', onLanguageChange);
    return () => {
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('languagechange', onLanguageChange);
    };
  }, []);

  const handleSetPreference = useCallback(
    (next: LocalePreference) => {
      const stored = setLocalePreference(next, browserLocale);
      setPrefState(stored);
    },
    [browserLocale],
  );

  const handleToggleLocale = useCallback(() => {
    const next = computeQuickToggleLocale(locale);
    handleSetPreference(next);
  }, [locale, handleSetPreference]);

  const t = useCallback(
    (key: TranslationKey, params?: TranslationParams) => translate(locale, key, params),
    [locale],
  );

  const td = useCallback(
    (key: string, fallback: string, params?: TranslationParams) =>
      translateDynamic(locale, key, fallback, params),
    [locale],
  );

  const value = useMemo<I18nContextValue>(
    () => ({
      locale,
      preference,
      browserLocale,
      setPreference: handleSetPreference,
      toggleLocale: handleToggleLocale,
      t,
      td,
    }),
    [locale, preference, browserLocale, handleSetPreference, handleToggleLocale, t, td],
  );

  return (
    <HasI18nProviderContext.Provider value={true}>
      <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
    </HasI18nProviderContext.Provider>
  );
}

/** Wraps children in I18nProvider only if no ancestor I18nProvider is already mounted. */
export function EnsureI18nProvider({ children }: { children: ReactNode }) {
  const hasProvider = useContext(HasI18nProviderContext);
  if (hasProvider) {
    return <>{children}</>;
  }
  return <I18nProvider>{children}</I18nProvider>;
}

export function useI18n(): I18nContextValue {
  return useContext(I18nContext);
}
