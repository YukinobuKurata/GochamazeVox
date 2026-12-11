import { useState } from 'react'
import type { ColorMode, NotifyMethod, Settings } from '../../api/settings'
import {
  playCompletionChime,
  requestNotificationPermission,
  type NotificationPermissionState,
} from '../../app/notify'
import { useI18n, type Locale } from '../../i18n'

const COLOR_MODES: readonly ColorMode[] = ['system', 'light', 'dark']
const LOCALES: readonly Locale[] = ['ja', 'en']
const NOTIFY_METHODS: readonly NotifyMethod[] = ['sound', 'windows', 'both']

type Props = {
  settings: Settings
  permission: NotificationPermissionState
  onPermissionChange: (next: NotificationPermissionState) => void
  onChange: (changes: Partial<Settings>) => void
}

export function GeneralSection({ settings, permission, onPermissionChange, onChange }: Props) {
  const { t } = useI18n()
  const notifyEnabled = settings.notify_enabled ?? true
  const notifyMethod: NotifyMethod = settings.notify_method ?? 'both'
  const notifyOnStop = settings.notify_on_stop ?? true
  const needsWindowsPerm = notifyEnabled && notifyMethod !== 'sound' && permission !== 'granted'

  // Q-12 R-18: in the app window (no address bar) Edge may show its permission request only as a small
  // icon that cannot be seen, so nothing seems to happen. After asking, if it is still not allowed, say how
  // to allow it in Edge's settings.
  const [asked, setAsked] = useState(false)
  const askPermission = () => {
    void requestNotificationPermission().then((result) => { setAsked(true); onPermissionChange(result) })
  }

  return (
    <section id="s-general" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.general')}</h2>
      </div>
      <div className="settings-rows">
        <div className="settings-row">
          <div className="settings-label">
            <label htmlFor="language">{t('settings.language')}</label>
          </div>
          <div className="settings-control">
            <select
              id="language"
              value={settings.language}
              onChange={(e) => onChange({ language: e.target.value as Locale })}
            >
              {LOCALES.map((locale) => (
                <option key={locale} value={locale}>
                  {t(`settings.language.${locale}`)}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <label htmlFor="color-mode">{t('settings.colorMode')}</label>
          </div>
          <div className="settings-control">
            <select
              id="color-mode"
              value={settings.color_mode}
              onChange={(e) => onChange({ color_mode: e.target.value as ColorMode })}
            >
              {COLOR_MODES.map((mode) => (
                <option key={mode} value={mode}>
                  {t(`settings.colorMode.${mode}`)}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.notify.title')}</span>
          </div>
          <div className="settings-control">
            <label className="settings-check-label">
              <input
                id="notify-enabled"
                type="checkbox"
                checked={notifyEnabled}
                onChange={(e) => onChange({ notify_enabled: e.target.checked })}
              />
              <span>{t('settings.notify.enabled')}</span>
            </label>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <label htmlFor="notify-method">{t('settings.notify.method')}</label>
            <small>{t('settings.notify.soundNote')}</small>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <select
                id="notify-method"
                disabled={!notifyEnabled}
                title={!notifyEnabled ? t('settings.notify.enabled') : undefined}
                value={notifyMethod}
                onChange={(e) => onChange({ notify_method: e.target.value as NotifyMethod })}
              >
                {NOTIFY_METHODS.map((method) => (
                  <option key={method} value={method}>
                    {t(`settings.notify.method.${method}`)}
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn small"
                onClick={() => playCompletionChime()}
              >
                {t('settings.notify.test')}
              </button>
            </div>
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.notify.onStop')}</span>
            <small>{t('settings.notify.onStop.desc')}</small>
          </div>
          <div className="settings-control">
            <label className="settings-check-label">
              <input
                id="notify-on-stop"
                type="checkbox"
                checked={notifyOnStop}
                disabled={!notifyEnabled}
                onChange={(e) => onChange({ notify_on_stop: e.target.checked })}
              />
              <span>{notifyOnStop ? t('settings.toggle.on') : t('settings.toggle.off')}</span>
            </label>
          </div>
        </div>
      </div>

      {needsWindowsPerm && (
        <div className="settings-notice" role="status">
          <span>
            {permission === 'default'
              ? t('settings.notify.perm.default')
              : permission === 'denied'
                ? t('settings.notify.perm.denied')
                : t('settings.notify.perm.unsupported')}
          </span>
          {permission === 'default' && (
            <button type="button" className="btn small" onClick={askPermission}>
              {t('settings.notify.perm.request')}
            </button>
          )}
        </div>
      )}
      {needsWindowsPerm && (asked || permission === 'denied') && permission !== 'unsupported' && (
        <div className="settings-notice notify-help" role="note">
          <p>{t('settings.notify.perm.help')}</p>
          <ol>
            <li>{t('settings.notify.perm.help1')}<code>edge://settings/content/notifications</code></li>
            <li>{t('settings.notify.perm.help2', { origin: window.location.origin })}</li>
            <li>{t('settings.notify.perm.help3')}</li>
          </ol>
        </div>
      )}
    </section>
  )
}
