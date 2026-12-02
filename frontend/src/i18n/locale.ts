/**
 * Locale controller mirroring `utils/theme.ts`:
 * - Auto-detects browser language (`navigator.languages` / `navigator.language`) on first visit
 * - Persists explicit manual override ('ja' | 'en') in localStorage; removes key for 'auto'
 * - Updates `<html lang="ja|en">`
 * - Tracks active runtime locale for non-React callers (`api/http.ts`, `ErrorBoundary`)
 */

export type Locale = 'ja' | 'en';
export type LocalePreference = 'auto' | 'ja' | 'en';

export const LOCALE_STORAGE_KEY = 'ui-locale';

let activeRuntimeLocale: Locale = 'ja';

export function normalizeLocaleTag(tag: string | null | undefined): Locale {
  const s = (tag ?? '').trim().toLowerCase();
  if (s === 'ja' || s.startsWith('ja-') || s.startsWith('ja_')) {
    return 'ja';
  }
  return 'en';
}

export function detectBrowserLocale(): Locale {
  if (typeof navigator === 'undefined') {
    return 'ja';
  }
  const langs = Array.isArray(navigator.languages) ? navigator.languages : [];
  if (langs.length > 0 && langs[0]) {
    return normalizeLocaleTag(langs[0]);
  }
  if (navigator.language) {
    return normalizeLocaleTag(navigator.language);
  }
  return 'ja';
}

export function readStoredLocalePreference(): LocalePreference {
  try {
    const val = localStorage.getItem(LOCALE_STORAGE_KEY);
    if (val === 'ja' || val === 'en') return val;
  } catch {
    // ignore storage restrictions
  }
  return 'auto';
}

export function resolveLocale(pref: LocalePreference, browserLocale: Locale): Locale {
  return pref === 'auto' ? browserLocale : pref;
}

export function applyDocumentLang(locale: Locale): void {
  activeRuntimeLocale = locale;
  if (typeof document !== 'undefined' && document.documentElement) {
    document.documentElement.lang = locale;
  }
}

export function getActiveLocale(): Locale {
  return activeRuntimeLocale;
}

export function setActiveRuntimeLocale(locale: Locale): void {
  activeRuntimeLocale = locale;
}

export function setLocalePreference(pref: LocalePreference, browserLocale: Locale = detectBrowserLocale()): LocalePreference {
  try {
    if (pref === 'auto') {
      localStorage.removeItem(LOCALE_STORAGE_KEY);
    } else {
      localStorage.setItem(LOCALE_STORAGE_KEY, pref);
    }
  } catch {
    // Still apply visually even if localStorage is blocked
  }
  applyDocumentLang(resolveLocale(pref, browserLocale));
  return pref;
}

/**
 * Two-state quick toggle for the topbar JA / EN button:
 * Always persists the chosen explicit locale ('ja' or 'en') to localStorage.
 */
export function computeQuickToggleLocale(currentRendered: Locale): Locale {
  return currentRendered === 'ja' ? 'en' : 'ja';
}
