import { useEffect, useState } from 'react';
import {
  applyMetaColorScheme,
  computeQuickTogglePreference,
  getSystemTheme,
  readStoredPreference,
  resolveTheme,
  setThemePreference,
  type ResolvedTheme,
  type ThemePreference,
} from '../utils/theme';

export function useThemePreference() {
  const [themePref, setThemePref] = useState<ThemePreference>(() => readStoredPreference());
  const [systemTheme, setSystemTheme] = useState<ResolvedTheme>(() => getSystemTheme());
  const resolvedTheme = resolveTheme(themePref, systemTheme);

  useEffect(() => {
    applyMetaColorScheme(themePref);
  }, [themePref]);

  useEffect(() => {
    const mq = window.matchMedia('(prefers-color-scheme: dark)');
    const onMediaChange = (e: MediaQueryListEvent) => {
      setSystemTheme(e.matches ? 'dark' : 'light');
    };
    const onStorage = (e: StorageEvent) => {
      if (e.key === 'color-scheme' || e.key === null) {
        const next = readStoredPreference();
        setThemePref(next);
        applyMetaColorScheme(next);
      }
    };
    mq.addEventListener('change', onMediaChange);
    window.addEventListener('storage', onStorage);
    return () => {
      mq.removeEventListener('change', onMediaChange);
      window.removeEventListener('storage', onStorage);
    };
  }, []);

  const handleSetTheme = (next: ThemePreference) => {
    setThemePref(setThemePreference(next));
  };

  const handleQuickToggleTheme = () => {
    handleSetTheme(computeQuickTogglePreference(themePref, systemTheme));
  };

  return {
    themePref,
    systemTheme,
    resolvedTheme,
    handleSetTheme,
    handleQuickToggleTheme,
  };
}
