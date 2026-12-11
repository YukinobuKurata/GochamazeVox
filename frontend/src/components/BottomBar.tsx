import { useI18n } from '../i18n'

/** Place for the generation progress bar (stage 2 fills it; the layout slot is fixed from stage 1). */
export function BottomBar() {
  const { t } = useI18n()
  return (
    <footer className="bottombar" aria-live="polite">
      <span className="muted">{t('bottom.idle')}</span>
    </footer>
  )
}
