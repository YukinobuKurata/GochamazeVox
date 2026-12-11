import type { AppInfo, EnvCheckResult } from '../../api/settings'
import { useI18n } from '../../i18n'

const GUIDE_URLS = {
  setup: {
    ja: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/ja/GETTING_STARTED.md',
    en: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/GETTING_STARTED.md',
  },
  userGuide: {
    ja: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/ja/USER_GUIDE.md',
    en: 'https://github.com/YukinobuKurata/GochamazeVox/blob/main/docs/USER_GUIDE.md',
  },
  releases: 'https://github.com/YukinobuKurata/GochamazeVox/releases',
} as const

type Props = {
  info: AppInfo | null
  envCheck: EnvCheckResult | null
}

export function AppInfoSection({ info, envCheck }: Props) {
  const { t, locale } = useI18n()
  const commitItem = envCheck?.items.find((item) => item.key === 'itts_v5_commit')
  const commitText =
    commitItem && typeof commitItem.value === 'string' && commitItem.value
      ? commitItem.value.slice(0, 7)
      : null

  return (
    <section id="s-about" tabIndex={-1} className="card settings-section">
      <div className="card-head">
        <h2>{t('settings.appInfo')}</h2>
      </div>
      {info && (
        <dl className="fields">
          <dt>{t('settings.appInfo.version')}</dt>
          <dd>
            {info.app_name} {info.version}
          </dd>
          <dt>{t('settings.appInfo.address')}</dt>
          <dd className="path">{window.location.origin}</dd>
          <dt>{t('settings.appInfo.schema')}</dt>
          <dd>{info.schema_version}</dd>
          <dt>{t('settings.appInfo.dataDir')}</dt>
          <dd className="path">{info.data_dir}</dd>
          <dt>{t('settings.appInfo.irodori')}</dt>
          <dd>{commitText ? `v5 (${commitText})` : t('settings.appInfo.irodori.unknown')}</dd>
        </dl>
      )}
      <div className="settings-links" role="group" aria-label={t('settings.appInfo.links')}>
        <a
          className="btn small"
          href={GUIDE_URLS.setup[locale]}
          target="_blank"
          rel="noopener noreferrer"
        >
          {t('settings.appInfo.link.setup')}
        </a>
        <a
          className="btn small"
          href={GUIDE_URLS.userGuide[locale]}
          target="_blank"
          rel="noopener noreferrer"
        >
          {t('settings.appInfo.link.userGuide')}
        </a>
        <a
          className="btn small"
          href={GUIDE_URLS.releases}
          target="_blank"
          rel="noopener noreferrer"
        >
          {t('settings.appInfo.link.releases')}
        </a>
      </div>
    </section>
  )
}
