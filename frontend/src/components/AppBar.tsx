import { useState } from 'react'
import { TABS, type TabId } from '../app/routes'
import { useI18n } from '../i18n'
import { TagSheet } from './tags/TagSheet'
import { Item, Menu } from './ui/Menu'

export type EngineView = { state: string; last_error: string | null } | null

// Q-12 R-20: show the engine only when there is something to know (getting ready, loading the model,
// generating, or a problem). Idle, stopped or not yet checked shows nothing.
const BUSY: Record<string, 'engine.starting' | 'engine.loading' | 'engine.generating'> = {
  starting: 'engine.starting', loading: 'engine.loading', generating: 'engine.generating',
}

export function AppBar({ current, engine = null }: { current: TabId; engine?: EngineView }) {
  const { t } = useI18n()
  const [tagSheetOpen, setTagSheetOpen] = useState(false)
  return (
    <header className="appbar">
      <nav className="tabs" aria-label={t('nav.label')}>
        {TABS.map((tab) => (
          <a key={tab.id} href={`#/${tab.id}`} aria-current={tab.id === current ? 'page' : undefined}>
            {t(tab.labelKey)}
          </a>
        ))}
      </nav>
      <div className="appbar-right">
        {engine && BUSY[engine.state] && <span className="engine" role="status">
          <span className="spin" aria-hidden="true" />{t(BUSY[engine.state])}
        </span>}
        {engine && engine.state === 'stopped' && engine.last_error && <a className="engine problem" href="#/settings" title={engine.last_error}>
          <span className="dot bad" aria-hidden="true" />{t('engine.problem')}
        </a>}
        <Menu id="help-menu" triggerClassName="btn small" label={t('help.menu')} trigger={`${t('help.menu')} ▾`}>
          <Item onClick={() => setTagSheetOpen(true)}>{t('tags.sheet.title')}</Item>
        </Menu>
      </div>
      <TagSheet open={tagSheetOpen} onClose={() => setTagSheetOpen(false)} />
    </header>
  )
}
