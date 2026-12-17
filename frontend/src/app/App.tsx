import { PddMode } from './PddMode'
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import { getSettings, patchSettings, type Settings } from '../api/settings'
import { openExternalUrl, saveAppWindow, type GenStatus } from '../api/work'
import { AppBar, type EngineView } from '../components/AppBar'
import { BottomBar } from '../components/BottomBar'
import { I18nProvider, useI18n, type Locale } from '../i18n'
import { WorkScreen } from '../screens/WorkScreen'
import { createHistoryStore } from '../state/history'
import { applyColorMode } from './colorMode'
import { createCompletionTracker, dispatchCompletionNotice, extractNotifySettings, type CompletionEvent } from './notify'
import { tabFromHash, type TabId } from './routes'

// S-6: the work screen comes with the page; the other screens load when their tab is first opened.
const SpeakersScreen = lazy(() => import('../screens/SpeakersScreen').then((module) => ({ default: module.SpeakersScreen })))
const DictionaryScreen = lazy(() => import('../screens/DictionaryScreen').then((module) => ({ default: module.DictionaryScreen })))
const SettingsScreen = lazy(() => import('../screens/SettingsScreen').then((module) => ({ default: module.SettingsScreen })))

const DEFAULT_SETTINGS: Settings = { language: 'ja', color_mode: 'system' }

export function formatDocumentTitle(_port?: string, _locale?: Locale): string {
  return 'GochamazeVox'
}

function useTab(): TabId {
  const [tab, setTab] = useState<TabId>(() => tabFromHash(window.location.hash))
  useEffect(() => {
    const onHash = () => setTab(tabFromHash(window.location.hash))
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  return tab
}

export function App() {
  const [loaded, setLoaded] = useState<Settings | null>(null)
  const settings = loaded ?? DEFAULT_SETTINGS
  const [loadError, setLoadError] = useState<ApiError | null>(null)

  useEffect(() => {
    let alive = true
    getSettings()
      .then((value) => alive && setLoaded(value))
      .catch((error: unknown) => alive && error instanceof ApiError && setLoadError(error))
    return () => {
      alive = false
    }
  }, [])

  // Until the saved settings arrive, keep the mode the page already has (set by index.html from the last visit).
  useEffect(() => {
    if (loaded) applyColorMode(loaded.color_mode)
  }, [loaded])

  useEffect(() => {
    document.title = formatDocumentTitle()
  }, [])

  // P-14: open external https:// links in the OS default browser rather than inside the --app window.
  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const target = event.target
      if (!(target instanceof Element)) return
      const anchor = target.closest('a[target="_blank"][href]') as HTMLAnchorElement | null
      if (!anchor) return
      const href = anchor.href
      if (!href.startsWith('https://')) return
      event.preventDefault()
      openExternalUrl(href).catch(() => {
        window.open(href, '_blank', 'noopener,noreferrer')
      })
    }
    document.addEventListener('click', onClick)
    return () => document.removeEventListener('click', onClick)
  }, [])

  // P-12: remember the window size after the user changes it; start.ps1 applies it at the next launch.
  useEffect(() => {
    let timer = 0
    const onResize = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => {
        const maximized = window.outerWidth >= window.screen.availWidth && window.outerHeight >= window.screen.availHeight
        void saveAppWindow({ width: Math.round(window.outerWidth), height: Math.round(window.outerHeight), maximized }).catch(() => undefined)
      }, 800)
    }
    window.addEventListener('resize', onResize)
    return () => { window.clearTimeout(timer); window.removeEventListener('resize', onResize) }
  }, [])

  const change = useCallback(async (changes: Partial<Settings>) => {
    setLoaded(await patchSettings(changes))
  }, [])

  return (
    <I18nProvider locale={settings.language}>
      <PddMode.Provider value={settings.model_kind === 'pdd4'}>
        <Shell settings={settings} onChange={change} loadError={loadError} />
      </PddMode.Provider>
    </I18nProvider>
  )
}

function Shell({
  settings,
  onChange,
  loadError,
}: {
  settings: Settings
  onChange: (changes: Partial<Settings>) => Promise<void>
  loadError: ApiError | null
}) {
  const { t } = useI18n()
  const tab = useTab()
  const [notice, setNotice] = useState<{ kind: CompletionEvent['kind']; message: string } | null>(null)
  const [engine, setEngine] = useState<EngineView>(null)
  const [history] = useState(createHistoryStore)
  const settingsRef = useRef(settings)
  settingsRef.current = settings
  const tRef = useRef(t)
  tRef.current = t

  // NT-2 / NT-3: watch generation status across all tabs and notify once when all requested jobs finish or stop.
  useEffect(() => {
    if (typeof EventSource === 'undefined' || new URLSearchParams(window.location.search).get('sse') === '0') return
    const tracker = createCompletionTracker()
    const source = new EventSource('/api/v1/events')
    const onStatus = (event: MessageEvent) => {
      try {
        const parsed = JSON.parse(String(event.data)) as { status?: GenStatus }
        const e = parsed.status?.engine
        setEngine(e ? { state: e.state, last_error: e.last_error } : null)
        const completion = tracker.update(parsed.status ?? null)
        if (!completion) return
        const tr = tRef.current
        const body =
          completion.kind === 'completed'
            ? completion.failed > 0
              ? tr('notify.completedWithFailed', { done: completion.done, failed: completion.failed })
              : tr('notify.completed', { done: completion.done })
            : completion.failed > 0
              ? tr('notify.stoppedWithFailed', { done: completion.done, failed: completion.failed })
              : tr('notify.stopped', { done: completion.done })
        dispatchCompletionNotice(completion, extractNotifySettings(settingsRef.current), tr('notify.title'), body, {
          showBanner: (ev, message) => setNotice({ kind: ev.kind, message }),
        })
      } catch {
        /* ignore malformed event payload */
      }
    }
    source.addEventListener('status', onStatus)
    return () => {
      source.removeEventListener('status', onStatus)
      source.close()
    }
  }, [])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(null), 8000)
    return () => window.clearTimeout(timer)
  }, [notice])

  return (
    <div className="shell">
      <AppBar current={tab} engine={engine} />
      <main className="main">
        {loadError && (
          <p role="alert" className="error">
            {t(loadError.messageKey)}
          </p>
        )}
        {tab === 'projects' && <WorkScreen historyStore={history} />}
        <Suspense fallback={<ScreenLoading />}>
          {tab === 'characters' && <SpeakersScreen normalModel={(settings.model_kind ?? 'normal') === 'normal'} />}
          {tab === 'dictionary' && <DictionaryScreen />}
          {tab === 'settings' && <SettingsScreen settings={settings} onChange={onChange} />}
        </Suspense>
      </main>
      {tab !== 'projects' && <BottomBar />}
      {notice && (
        <div className={`notify-banner${notice.kind === 'stopped' ? ' stopped' : ''}`} role="status">
          <span className={notice.kind === 'stopped' ? 'warning-icon' : 'toast-icon'} aria-hidden="true">
            {notice.kind === 'stopped' ? '!' : '✓'}
          </span>
          <span>{notice.message}</span>
          <button
            className="btn small"
            type="button"
            aria-label={t('notify.dismiss')}
            onClick={() => setNotice(null)}
          >
            ×
          </button>
        </div>
      )}
    </div>
  )
}

function ScreenLoading() {
  const { t } = useI18n()
  return <p className="screen-loading" role="status">{t('common.loading')}</p>
}
