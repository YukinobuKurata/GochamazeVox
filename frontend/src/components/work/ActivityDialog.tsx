import { useEffect, useMemo, useState } from 'react'
import { listActivity, type Activity } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { Dialog } from '../ui/Dialog'

const PAGE = 50
const fields: Record<string, MessageKey> = {
  text: 'col.text', reading: 'col.reading', speaker: 'col.speaker', generate: 'col.generate',
  voice_caption: 'col.voice_caption', ref_set_name: 'col.ref_set_name', style_caption: 'col.style_caption',
  seed: 'col.seed', speed: 'col.speed', dict_enabled: 'activity.dict_enabled',
  dict_on_reading: 'activity.dict_on_reading', cfg_override_json: 'activity.cfg_override_json',
}

function Changes({ item }: { item: Activity }) {
  const { t } = useI18n()
  const d = item.details
  if (item.action === 'edit') {
    return <><dt>{t('activity.changed')}</dt><dd>{Object.keys(d).filter((k) => d[k])
      .map((k) => fields[k] ? t(fields[k]) : k).join(' / ')}</dd></>
  }
  if (item.action !== 'take' && item.action !== 'adopt') return null
  const value = (key: 'before' | 'after') => {
    const v = d[key]
    if (item.action === 'adopt') {
      const n = d[key + '_no']
      return n ? <>{t('activity.takeNo', { n })} <code>{v}</code></> : v || t('activity.none')
    }
    const rating = v ? t('activity.rating', { n: v }) : t('activity.none')
    return d[key === 'before' ? 'was_rejected' : 'rejected'] ? rating + ' / ' + t('activity.rejected') : rating
  }
  return <><dt>{t('activity.before')}</dt><dd>{value('before')}</dd>
    <dt>{t('activity.after')}</dt><dd>{value('after')}</dd></>
}

type Props = { projectId: string; onClose: () => void; onShow: (lineId: string) => void }

export default function ActivityDialog({ projectId, onClose, onShow }: Props) {
  const { t, locale } = useI18n()
  const work = useWork()
  const lines = useMemo(() => new Map(work.lines.map((l) => [l.id, l])), [work.lines])
  const date = useMemo(() => new Intl.DateTimeFormat(locale, { dateStyle: 'short', timeStyle: 'medium' }), [locale])
  const [origin, setOrigin] = useState('')
  const [days, setDays] = useState(0)
  const [failed, setFailed] = useState(false)
  const [request, setRequest] = useState<string | null>(null)
  const [start, setStart] = useState(() => Date.now())
  const [cursors, setCursors] = useState<number[]>([])
  const [data, setData] = useState<Activity[] | 'error' | null>(null)
  const [saveFailed, setSaveFailed] = useState(false)
  const reset = () => { setStart(Date.now()); setCursors([]) }

  useEffect(() => {
    const controller = new AbortController()
    const params = new URLSearchParams({ limit: String(PAGE + 1) })
    if (origin) params.set('origin', origin)
    if (days) params.set('since', new Date(start - days * 86400000).toISOString())
    if (failed) params.set('failed', 'true')
    if (request) params.set('request_id', request)
    if (cursors.length) params.set('before', String(cursors.at(-1)))
    setData(null)
    listActivity(projectId, params, controller.signal).then(
      (rows) => { if (!controller.signal.aborted) setData(rows) },
      () => { if (!controller.signal.aborted) setData('error') },
    )
    return () => controller.abort()
  }, [projectId, days, start, origin, failed, request, cursors])

  const show = async (id: string) => {
    try {
      if (await work.saveDetail.current?.() === false) { setSaveFailed(true); return }
      onShow(id)
    } catch { setSaveFailed(true) }
  }
  const rows = Array.isArray(data) ? data.slice(0, PAGE) : []
  const offset = cursors.length * PAGE
  const originName = (name: string) => name === 'unknown' ? t('activity.unknown') : name
  return (
    <Dialog open wide title={t('activity.title')} subtitle={work.project?.name} onClose={onClose} footer={<>
      <button type="button" className="btn" onClick={reset}>{t('activity.refresh')}</button>
      <span className="spacer" />
      <span role="status">{rows.length > 0 && t('activity.page', { n: offset + 1, end: offset + rows.length })}</span>
      <button type="button" className="btn" disabled={!cursors.length || !data}
        onClick={() => setCursors(cursors.slice(0, -1))}>{t('activity.newer')}</button>
      <button type="button" className="btn" disabled={!Array.isArray(data) || data.length <= PAGE}
        onClick={() => setCursors([...cursors, rows[PAGE - 1].seq])}>{t('activity.older')}</button>
      <button type="button" className="btn primary" onClick={onClose}>{t('common.close')}</button>
    </>}>
      <div className="activity-filters">
        <label>{t('activity.period')}
          <select value={days} onChange={(e) => { setDays(Number(e.target.value)); reset() }}>
            <option value={0}>{t('activity.all')}</option>
            <option value={1}>{t('activity.today')}</option>
            <option value={7}>{t('activity.week')}</option>
            <option value={30}>{t('activity.month')}</option>
          </select>
        </label>
        <label>{t('activity.origin')}
          <select value={origin} onChange={(e) => { setOrigin(e.target.value); reset() }}>
            <option value="">{t('activity.all')}</option>
            {['GUI', 'MCP', 'CLI', 'unknown'].map((name) => <option key={name} value={name}>{originName(name)}</option>)}
          </select>
        </label>
        <label><input type="checkbox" checked={failed} onChange={(e) => { setFailed(e.target.checked); reset() }} />
          {t('activity.failedOnly')}</label>
        {request && <div className="activity-request">{t('activity.request')} <code>{request}</code>
          <button type="button" className="btn small" onClick={() => { setRequest(null); reset() }}>{t('activity.clear')}</button>
        </div>}
      </div>
      {saveFailed && <p role="alert">{t('activity.saveError')}</p>}
      {!data ? <p role="status">{t('work.loading')}</p> : data === 'error' ? <p role="alert">{t('activity.error')}</p>
        : !rows.length ? <p role="status">{t('activity.empty')}</p>
        : <ol className="activity-list">
          {rows.map((item) => {
            const line = item.line_id ? lines.get(item.line_id) : null
            const job = ['generate', 'job', 'retry', 'resume'].includes(item.action)
            return <li key={item.seq}><details>
              <summary>
                <time dateTime={item.at}>{date.format(new Date(item.at))}</time>
                <span className="activity-origin">{originName(item.origin)}</span>
                <strong>{t(`activity.action.${item.action}`)}</strong>
                <span>{line && t('activity.line', { id: line.source_id })}</span>
                <span>{item.details.count != null && t(item.details.count === 1 ? 'activity.one' : 'activity.count', { n: item.details.count })}</span>
                <span className={`activity-result ${item.result}`}>{t(`activity.result.${item.result}`)}</span>
              </summary>
              <div className="activity-detail">
                <dl>
                  {item.details.error && <><dt>{t('activity.errorCode')}</dt><dd>{item.details.error}</dd></>}
                  <Changes item={item} />
                  <dt>{job ? t('activity.job') : t('activity.target')}</dt><dd>{item.target_id}</dd>
                  {item.request_id && <><dt>{t('activity.request')}</dt><dd>{item.request_id}</dd></>}
                </dl>
                {line && <button type="button" className="btn small" onClick={() => void show(line.id)}>
                  {work.visible.includes(line) ? t('activity.show') : t('activity.reveal')}
                </button>}
                {item.request_id && !request && <button type="button" className="btn small" onClick={() => {
                  setRequest(item.request_id); setFailed(false); setOrigin(''); setDays(0); reset()
                }}>{t('activity.related')}</button>}
              </div>
            </details></li>
          })}
        </ol>}
    </Dialog>
  )
}
