import { useEffect, useState } from 'react'
import { dictionaries, type Dictionary, type DictionaryProject } from '../../api/dictionaries'
import { ApiError } from '../../api/client'
import { useI18n } from '../../i18n'
import { Dialog } from '../ui/Dialog'

type Choice = { id: string; name: string }
type Props = {
  title: string
  options: Choice[]
  selected: string[]
  useForNew?: boolean
  onClose: () => void
  onSave: (ids: string[], useForNew: boolean) => Promise<void>
}

function Choices({ title, options, selected, useForNew, onClose, onSave }: Props) {
  const { t } = useI18n()
  const [query, setQuery] = useState('')
  const [ids, setIds] = useState(selected)
  const [future, setFuture] = useState(useForNew ?? false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const labels = new Map(options.map((item) => [item.id, item.name]))
  const shown = options.filter((item) => item.name.toLowerCase().includes(query.trim().toLowerCase()))

  async function save() {
    setBusy(true)
    setError('')
    try {
      await onSave(ids, future)
      onClose()
    } catch (err) {
      setError(t(err instanceof ApiError ? err.messageKey : 'error.internal_error'))
    } finally {
      setBusy(false)
    }
  }

  function move(index: number, offset: number) {
    const next = [...ids]
    const [item] = next.splice(index, 1)
    next.splice(index + offset, 0, item)
    setIds(next)
  }

  return (
    <Dialog open title={title} onClose={onClose} footer={<>
      <button type="button" className="btn" onClick={onClose}>{t('dict.cancel')}</button>
      <button type="button" className="btn primary" disabled={busy} onClick={() => { void save() }}>{t('dict.save')}</button>
    </>}>
      <label className="dict-field">{t('dict.search')}
        <input autoFocus autoComplete="off" type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
      </label>
      <div className="dict-actions">
        <button type="button" className="btn" onClick={() => setIds([...new Set([...ids, ...options.map((item) => item.id)])])}>{t('dict.selectAll')}</button>
        <button type="button" className="btn" onClick={() => setIds([])}>{t('dict.clearAll')}</button>
      </div>
      <ul className="dict-choices">{shown.map((item) => (
        <li key={item.id}><label><input type="checkbox" checked={ids.includes(item.id)} onChange={(e) => {
          setIds(e.target.checked ? [...ids, item.id] : ids.filter((id) => id !== item.id))
        }} /> {item.name}</label></li>
      ))}</ul>
      {useForNew !== undefined
        ? <label><input type="checkbox" checked={future} onChange={(e) => setFuture(e.target.checked)} /> {t('dict.future')}</label>
        : ids.length > 0 && <section className="dict-choice-order">
          <h3>{t('dict.order')}</h3>
          <ol>{ids.map((id, index) => <li key={id}>
            <span>{labels.get(id)}</span>
            <button type="button" className="btn" aria-label={t('dict.moveUp', { name: labels.get(id) ?? '' })} disabled={!index} onClick={() => move(index, -1)}>↑</button>
            <button type="button" className="btn" aria-label={t('dict.moveDown', { name: labels.get(id) ?? '' })} disabled={index === ids.length - 1} onClick={() => move(index, 1)}>↓</button>
          </li>)}</ol>
        </section>}
      {error && <p role="alert" className="error">{error}</p>}
    </Dialog>
  )
}

export function ChooseDictionaryProjects({ item, projects, onClose, onSaved }: {
  item: Dictionary; projects: DictionaryProject[]; onClose: () => void; onSaved: () => Promise<void>
}) {
  const { t } = useI18n()
  return <Choices title={t('dict.chooseProjects')} options={projects} selected={item.project_ids} useForNew={item.use_for_new_projects}
    onClose={onClose} onSave={async (ids, future) => { await dictionaries.setDictionaryChoices(item.id, ids, future); await onSaved() }} />
}

export function ChooseProjectDictionaries({ projectId, onClose, onSaved }: {
  projectId: string; onClose: () => void; onSaved: () => Promise<void>
}) {
  const { t } = useI18n()
  const [data, setData] = useState<{ options: Dictionary[]; selected: string[] }>()
  const [error, setError] = useState<ApiError>()
  useEffect(() => {
    let active = true
    Promise.all([dictionaries.catalog(), dictionaries.projectChoices(projectId)]).then(([catalog, selected]) => {
      const options = catalog.dictionaries.filter((item) => item.kind === 'common')
      if (active) setData({ options, selected: selected.filter((id) => options.some((item) => item.id === id)) })
    }).catch((err: ApiError) => { if (active) setError(err) })
    return () => { active = false }
  }, [projectId])

  if (!data) return <Dialog open title={t('dict.chooseCommon')} onClose={onClose}
    footer={<button type="button" className="btn" onClick={onClose}>{t('dict.cancel')}</button>}>
    {error ? <p role="alert" className="error">{t(error.messageKey)}</p> : <p role="status">{t('dict.loading')}</p>}
  </Dialog>
  return <Choices title={t('dict.chooseCommon')} {...data} onClose={onClose}
    onSave={async (ids) => { await dictionaries.setProjectChoices(projectId, ids); await onSaved() }} />
}
