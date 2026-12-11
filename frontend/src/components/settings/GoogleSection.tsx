import { useEffect, useState } from 'react'
import { ApiError } from '../../api/client'
import { googleSignOut, type Settings } from '../../api/settings'
import { files, google, type GoogleStatus } from '../../api/work'
import { useI18n } from '../../i18n'

const GOOGLE_OAUTH_GUIDE_URL = {
  ja: 'https://developers.google.com/workspace/guides/create-credentials?hl=ja#oauth-client-id',
  en: 'https://developers.google.com/workspace/guides/create-credentials#oauth-client-id',
} as const

// The Google Sheets setup guide; its path stays the same even when the README changes (0.9.0 linked to the README).
const SHEETS_SETUP_GUIDE_URL = {
  ja: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/ja/GOOGLE_SHEETS_SETUP.md',
  en: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/GOOGLE_SHEETS_SETUP.md',
} as const

type Props = {
  settings: Settings
  account: GoogleStatus | null
  onAccountChange: (next: GoogleStatus | null) => void
  onChange: (changes: Partial<Settings>) => void
}

export function GoogleSection({ settings, account, onAccountChange, onChange }: Props) {
  const { t, locale } = useI18n()
  const [busy, setBusy] = useState(false)
  const [showGuide, setShowGuide] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const writebackEnabled = settings.writeback_enabled ?? true

  useEffect(() => {
    if (account?.sign_in !== 'pending') return
    const timer = window.setInterval(() => {
      google.status().then(onAccountChange).catch(() => undefined)
    }, 2000)
    return () => window.clearInterval(timer)
  }, [account?.sign_in, onAccountChange])

  const formatError = (err: unknown): string =>
    err instanceof ApiError
      ? t(err.messageKey, err.params as Record<string, string | number>)
      : String(err)

  const chooseSecret = async () => {
    setError(null)
    const picked = await files.choose('file', 'json').catch(() => ({ path: null }))
    if (!picked.path) return
    setBusy(true)
    try {
      onAccountChange(await google.clientSecret(picked.path))
    } catch (err) {
      setError(formatError(err))
    } finally {
      setBusy(false)
    }
  }

  const signIn = async () => {
    setError(null)
    setBusy(true)
    try {
      onAccountChange(await google.signIn())
    } catch (err) {
      setError(formatError(err))
    } finally {
      setBusy(false)
    }
  }

  const signOut = async () => {
    setError(null)
    setBusy(true)
    try {
      onAccountChange(await googleSignOut())
    } catch (err) {
      setError(formatError(err))
    } finally {
      setBusy(false)
    }
  }

  const hasSecret = Boolean(account?.has_client_secret)
  const signedIn = Boolean(account?.signed_in)
  const pending = account?.sign_in === 'pending'

  return (
    <section id="s-google" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.google.title')}</h2>
      </div>
      <div className="settings-rows">
        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.google.secret')}</span>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <span className={`b${hasSecret ? ' adopt' : ''}`}>
                {hasSecret ? t('settings.google.secret.registered') : t('settings.google.secret.missing')}
              </span>
              <button
                type="button"
                className="btn small"
                disabled={busy}
                onClick={() => {
                  void chooseSecret()
                }}
              >
                {hasSecret ? t('settings.google.secret.replace') : t('settings.google.secret.choose')}
              </button>
              <button
                type="button"
                className="btn small help-btn"
                aria-expanded={showGuide}
                aria-controls="settings-oauth-guide"
                onClick={() => setShowGuide((v) => !v)}
              >
                {t('np.google.howto')}
              </button>
            </div>
            {showGuide && (
              <div id="settings-oauth-guide" className="oauth-guide">
                <h4>{t('np.google.howto.title')}</h4>
                <ol>
                  <li>{t('np.google.howto.step1')}</li>
                  <li>{t('np.google.howto.step2')}</li>
                  <li>{t('np.google.howto.step3')}</li>
                  <li>{t('np.google.howto.step4')}</li>
                  <li>{t('np.google.howto.step5')}</li>
                </ol>
                <div className="guide-links">
                  <a href={GOOGLE_OAUTH_GUIDE_URL[locale]} target="_blank" rel="noopener noreferrer">
                    {t('np.google.howto.official')}
                  </a>
                  <a href={SHEETS_SETUP_GUIDE_URL[locale]} target="_blank" rel="noopener noreferrer">
                    {t('np.google.howto.readme')}
                  </a>
                </div>
              </div>
            )}
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.google.account')}</span>
          </div>
          <div className="settings-control">
            <div className="settings-inline">
              <span>
                {pending
                  ? t('settings.google.account.pending')
                  : signedIn
                    ? account?.can_write
                      ? t('settings.google.account.signedInWrite')
                      : t('settings.google.account.signedInRead')
                    : t('settings.google.account.signedOut')}
              </span>
              {signedIn ? (
                <button
                  type="button"
                  className="btn small"
                  disabled={busy}
                  onClick={() => {
                    void signOut()
                  }}
                >
                  {t('settings.google.signOut')}
                </button>
              ) : (
                <button
                  type="button"
                  className="btn small"
                  disabled={busy || pending || !hasSecret}
                  title={!hasSecret ? t('settings.google.signIn.needSecret') : undefined}
                  onClick={() => {
                    void signIn()
                  }}
                >
                  {t('settings.google.signIn')}
                </button>
              )}
            </div>
            {!hasSecret && !signedIn && (
              <p className="muted" style={{ margin: 0, fontSize: '12px' }}>
                {t('settings.google.signIn.needSecret')}
              </p>
            )}
            {(error || account?.error) && (
              <p role="alert" className="field-error">
                {error ?? account?.error}
              </p>
            )}
          </div>
        </div>

        <div className="settings-row">
          <div className="settings-label">
            <span>{t('settings.google.writeback')}</span>
            <small>{t('settings.google.writeback.desc')}</small>
          </div>
          <div className="settings-control">
            <label className="settings-check-label">
              <input
                id="writeback-enabled"
                type="checkbox"
                checked={writebackEnabled}
                onChange={(e) => onChange({ writeback_enabled: e.target.checked })}
              />
              <span>{writebackEnabled ? t('settings.toggle.on') : t('settings.toggle.off')}</span>
            </label>
          </div>
        </div>
      </div>
    </section>
  )
}
