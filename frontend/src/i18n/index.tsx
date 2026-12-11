import { createContext, useCallback, useContext, useEffect, useMemo, type ReactNode } from 'react'
import { en } from './en'
import { ja, type MessageKey } from './ja'

export type Locale = 'ja' | 'en'
export type { MessageKey }

const catalogs: Record<Locale, Record<MessageKey, string>> = { ja, en }

export function translate(locale: Locale, key: MessageKey, params?: Record<string, string | number>): string {
  const template = catalogs[locale][key] ?? ja[key]
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => (name in params ? String(params[name]) : whole))
}

type I18n = { locale: Locale; t: (key: MessageKey, params?: Record<string, string | number>) => string }
const I18nContext = createContext<I18n>({ locale: 'ja', t: (key, params) => translate('ja', key, params) })

export function I18nProvider({ locale, children }: { locale: Locale; children: ReactNode }) {
  useEffect(() => {
    document.documentElement.lang = locale
    try {
      localStorage.setItem('ui-locale', locale)
    } catch {
      /* storage may be blocked */
    }
  }, [locale])
  const t = useCallback((key: MessageKey, params?: Record<string, string | number>) => translate(locale, key, params), [locale])
  const value = useMemo(() => ({ locale, t }), [locale, t])
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n(): I18n {
  return useContext(I18nContext)
}
