/**
 * Three-state color scheme controller following modern-web-guidance:
 * - `dark-mode` & `dark-mode-toggle`
 * - Persists literal 'light' or 'dark' in localStorage; removes key for 'system'
 * - Updates <meta name="color-scheme"> which CSS maps to :root color-scheme
 * - Syncs across tabs via `storage` event and respects OS `matchMedia` changes
 */

export type ThemePreference = 'system' | 'light' | 'dark';
export type ResolvedTheme = 'light' | 'dark';

const STORAGE_KEY = 'color-scheme';

export function getSystemTheme(): ResolvedTheme {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return 'dark';
  }
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function readStoredPreference(): ThemePreference {
  try {
    const val = localStorage.getItem(STORAGE_KEY);
    if (val === 'light' || val === 'dark') return val;
  } catch {
    // ignore storage restrictions
  }
  return 'system';
}

export function resolveTheme(pref: ThemePreference, system: ResolvedTheme): ResolvedTheme {
  return pref === 'system' ? system : pref;
}

export function applyMetaColorScheme(pref: ThemePreference): void {
  if (typeof document === 'undefined') return;
  let meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
  if (!meta) {
    meta = document.createElement('meta');
    meta.name = 'color-scheme';
    document.head.appendChild(meta);
  }
  meta.content = pref === 'system' ? 'light dark' : pref;
}

export function setThemePreference(pref: ThemePreference): ThemePreference {
  try {
    if (pref === 'system') {
      localStorage.removeItem(STORAGE_KEY);
    } else {
      localStorage.setItem(STORAGE_KEY, pref);
    }
  } catch {
    // Still apply visually even if localStorage is blocked
  }
  applyMetaColorScheme(pref);
  return pref;
}

/**
 * Two-state quick toggle per modern-web-guidance `dark-mode-toggle`:
 * - Target = opposite of currently rendered scheme
 * - If target matches current system preference, remove stored override (revert to system)
 * - Otherwise store literal 'light' or 'dark'
 */
export function computeQuickTogglePreference(
  currentPref: ThemePreference,
  systemTheme: ResolvedTheme,
): ThemePreference {
  const rendered = resolveTheme(currentPref, systemTheme);
  const target: ResolvedTheme = rendered === 'dark' ? 'light' : 'dark';
  return target === systemTheme ? 'system' : target;
}
