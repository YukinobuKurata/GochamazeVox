import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../api/client'
import {
  getAppInfo,
  getEnvCheck,
  type AppInfo,
  type EnvCheckResult,
  type Settings,
} from '../api/settings'
import { google, type GoogleStatus } from '../api/work'
import { getNotificationPermission, type NotificationPermissionState } from '../app/notify'
import { AppInfoSection } from '../components/settings/AppInfoSection'
import { BackupSection } from '../components/settings/BackupSection'
import { DiagnosticsSection } from '../components/settings/DiagnosticsSection'
import { EngineSection } from '../components/settings/EngineSection'
import { FileNameSection } from '../components/settings/FileNameSection'
import { GeneralSection } from '../components/settings/GeneralSection'
import { GenerationSection } from '../components/settings/GenerationSection'
import { GoogleSection } from '../components/settings/GoogleSection'
import {
  SETTINGS_SECTIONS,
  SettingsNav,
  type SettingsSectionId,
} from '../components/settings/SettingsNav'
import { SettingsTransfer } from '../components/settings/SettingsTransfer'
import { useI18n } from '../i18n'

type Props = { settings: Settings; onChange: (changes: Partial<Settings>) => Promise<void> }

const ENGINE_KEYS: (keyof Settings)[] = [
  'itts_v5_dir',
  'itts_v5_python',
  'model_kind',
  'model_normal_path',
  'pdd4_dir',
  'pdd4_python',
  'model_pdd4_path',
  'model_int8_path',
  'take_audio_format',
  'ffmpeg_path',
]

export function SettingsScreen({ settings, onChange }: Props) {
  const { t } = useI18n()
  const contentRef = useRef<HTMLDivElement>(null)
  const [activeId, setActiveId] = useState<SettingsSectionId>('s-general')
  const [info, setInfo] = useState<AppInfo | null>(null)
  const [envCheck, setEnvCheck] = useState<EnvCheckResult | null>(null)
  const [envChecking, setEnvChecking] = useState(false)
  const [envError, setEnvError] = useState(false)
  const [googleStatus, setGoogleStatus] = useState<GoogleStatus | null>(null)
  const [permission, setPermission] = useState<NotificationPermissionState>(() =>
    getNotificationPermission(),
  )
  const [errorKey, setErrorKey] = useState<ApiError['messageKey'] | null>(null)
  const [savedNotice, setSavedNotice] = useState(false)
  const savedTimerRef = useRef<number | undefined>(undefined)

  const runEnvCheck = useCallback((deep: boolean) => {
    setEnvChecking(true)
    setEnvError(false)
    return getEnvCheck(deep)
      .then((value) => {
        setEnvCheck(value)
      })
      .catch(() => {
        setEnvError(true)
      })
      .finally(() => {
        setEnvChecking(false)
      })
  }, [])

  useEffect(() => {
    let alive = true
    getAppInfo()
      .then((value) => alive && setInfo(value))
      .catch((error: unknown) => {
        if (alive && error instanceof ApiError) setErrorKey(error.messageKey)
      })
    getEnvCheck(false)
      .then((value) => {
        if (alive) setEnvCheck(value)
      })
      .catch(() => {
        if (alive) setEnvError(true)
      })
    google
      .status()
      .then((value) => {
        if (alive) setGoogleStatus(value)
      })
      .catch(() => undefined)
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    return () => {
      window.clearTimeout(savedTimerRef.current)
    }
  }, [])

  // Track which section is currently visible in the scrollable settings content (ST-1).
  useEffect(() => {
    const root = contentRef.current
    if (!root || typeof IntersectionObserver === 'undefined') return
    const sections = SETTINGS_SECTIONS.map((s) => root.querySelector<HTMLElement>(`#${s.id}`)).filter(
      (el): el is HTMLElement => el !== null,
    )
    if (sections.length === 0) return
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
        if (visible[0]?.target.id) {
          setActiveId(visible[0].target.id as SettingsSectionId)
        }
      },
      { root, rootMargin: '-10% 0px -70% 0px', threshold: 0 },
    )
    for (const section of sections) observer.observe(section)
    return () => observer.disconnect()
  }, [])

  const selectSection = useCallback((id: SettingsSectionId) => {
    setActiveId(id)
    const section = contentRef.current?.querySelector<HTMLElement>(`#${id}`)
    if (!section) return
    const reduce =
      typeof window.matchMedia === 'function' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches
    if (typeof section.scrollIntoView === 'function') {
      section.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
    }
    section.focus({ preventScroll: true })
  }, [])

  const applyChanges = useCallback(
    async (changes: Partial<Settings>) => {
      setErrorKey(null)
      try {
        await onChange(changes)
        setSavedNotice(true)
        window.clearTimeout(savedTimerRef.current)
        savedTimerRef.current = window.setTimeout(() => setSavedNotice(false), 2500)
        if (ENGINE_KEYS.some((key) => key in changes)) {
          void runEnvCheck(false)
        }
      } catch (error: unknown) {
        if (error instanceof ApiError) setErrorKey(error.messageKey)
        throw error
      }
    },
    [onChange, runEnvCheck],
  )

  const change = useCallback(
    (changes: Partial<Settings>) => {
      void applyChanges(changes).catch(() => undefined)
    },
    [applyChanges],
  )

  const notifyEnabled = settings.notify_enabled ?? true
  const notifyMethod = settings.notify_method ?? 'both'
  const issues: Partial<Record<SettingsSectionId, boolean>> = {
    's-general': notifyEnabled && notifyMethod !== 'sound' && permission !== 'granted',
    's-engine': envCheck !== null && !envCheck.ok,
    's-files': settings.take_audio_format === 'mp3' && envCheck?.ffmpeg?.available === false,
    's-google': Boolean(googleStatus?.error),
  }

  return (
    <div className="settings-layout">
      <SettingsNav activeId={activeId} issues={issues} onSelect={selectSection} />
      <div
        ref={contentRef}
        className="settings-content"
        role="region"
        aria-label={t('settings.title')}
        tabIndex={0}
      >
        <div className="settings-inner">
          <div className="settings-head">
            <h1>{t('settings.title')}</h1>
            {savedNotice && (
              <span className="settings-saved" role="status">
                ✓ {t('settings.saved')}
              </span>
            )}
          </div>
          {errorKey && (
            <p role="alert" className="error" style={{ margin: 0 }}>
              {t(errorKey)}
            </p>
          )}

          <GeneralSection
            settings={settings}
            permission={permission}
            onPermissionChange={setPermission}
            onChange={change}
          />

          <EngineSection
            settings={settings}
            envCheck={envCheck}
            envChecking={envChecking}
            envError={envError}
            onRecheck={(deep) => {
              void runEnvCheck(deep)
            }}
            onChange={change}
          />

          <FileNameSection settings={settings} envCheck={envCheck} onChange={change} />

          <GoogleSection
            settings={settings}
            account={googleStatus}
            onAccountChange={setGoogleStatus}
            onChange={change}
          />

          <GenerationSection settings={settings} onChange={change} />

          <section id="s-backup" tabIndex={-1} className="card settings-section">
            <div className="card-head">
              <h2>{t('settings.backup')}</h2>
            </div>
            <div className="settings-placeholder-body">
              <BackupSection />
            </div>
          </section>

          <section id="s-diagnostics" tabIndex={-1} className="card settings-section">
            <div className="card-head">
              <h2>{t('settings.diagnostics')}</h2>
            </div>
            <div className="settings-placeholder-body">
              <DiagnosticsSection />
            </div>
          </section>

          <SettingsTransfer settings={settings} onApply={applyChanges} />

          <AppInfoSection info={info} envCheck={envCheck} />
        </div>
      </div>
    </div>
  )
}
