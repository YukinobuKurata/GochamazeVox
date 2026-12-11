import type { MessageKey } from '../i18n'
import { useI18n } from '../i18n'

export function EmptyScreen({ messageKey }: { messageKey: MessageKey }) {
  const { t } = useI18n()
  return (
    <div className="empty">
      <p>{t(messageKey)}</p>
    </div>
  )
}
