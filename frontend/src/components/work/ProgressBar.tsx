import { useEffect, useState } from 'react'
import { colab, generation, type Job } from '../../api/work'
import { useI18n, type MessageKey } from '../../i18n'
import { useWork } from '../../state/WorkProvider'
import { Dialog } from '../ui/Dialog'

const minutes = (s: number | null) => (s == null ? null : Math.max(1, Math.round(s / 60)))

/** The bar at the bottom: overall progress, the current generation, pause / cancel and the details (decisions 7-11, 22-2). */
export function ProgressBar() {
  const { t } = useI18n()
  const work = useWork()
  const status = work.status
  const [details, setDetails] = useState(false)
  const [jobs, setJobs] = useState<Job[]>([])
  const active = status && (status.jobs.queued + status.jobs.running + status.jobs.paused > 0 || status.current)
  useEffect(() => { if (details) generation.jobs().then(setJobs).catch(() => undefined) }, [details, status?.takes.done, status?.jobs.failed])
  const doing = <T,>(fn: () => Promise<T>) => { void work.run(async () => { await fn(); await work.reload() }) }
  const current = status?.current
  // Pressing cancel / switch shows at once that it is being stopped (G-1); it clears when the job changes.
  const [stopping, setStopping] = useState<string | null>(null)
  useEffect(() => { setStopping(null) }, [current?.job_id, current?.stage])
  const stopThen = <T,>(fn: () => Promise<T>) => { setStopping(current?.job_id ?? 'x'); doing(fn) }
  const currentLine = current ? work.lines.find((l) => l.id === current.line_id) : null
  const stepPct = current?.step ? (current.step.done / Math.max(1, current.step.total)) * 100 : 0
  const total = status?.takes.total ?? 0
  const done = status?.takes.done ?? 0
  const pct = total ? (done / total) * 100 : 0
  const engine = status?.engine
  const onColab = current?.location === 'colab'
  const colabState = status?.colab
  const units = colabState && colabState.units_est > 0 ? `・${t('work.colab.units', { n: colabState.units_est })}` : ''
  const balance = colabState?.balance != null ? `・${t('work.colab.balance', { n: colabState.balance })}` : ''
  // Q-12 R-19: right after starting the app, the worker and the model take a while to load before the
  // first take. Until a take is done on this PC, say that it is getting ready instead of a still bar.
  const warming = active && !onColab && !status?.paused && done === 0 && engine?.state !== 'generating'
  const runningLabel = () => {
    if (stopping) return t('work.prog.stopping')
    if (status?.paused) return t('work.prog.paused')
    if (onColab && current?.stage === 'colab_provisioning') return t('work.colab.prov', { gpu: current.gpu ?? '', n: current.attempt ?? 1, m: minutes(current.waited_sec ?? 0) ?? 1 })
    if (onColab && current?.stage === 'colab_setup') return t('work.colab.setup', { gpu: current.gpu ?? '' })
    if (onColab && current?.stage === 'colab_upload') return t('work.colab.upload')
    if (warming) return <><span className="spin" aria-hidden="true" />{t('work.prog.warming')}</>
    return onColab ? t('work.colab.running', { gpu: current?.gpu ?? '' }) : t('work.prog.running')
  }
  return (
    <footer className="progress" aria-live="polite">
      {!active ? (
        <span className="lbl muted" style={{ gridColumn: '1 / -1' }}>{status?.interrupted ? t('work.prog.interrupted') : !status?.jobs.failed && t('bottom.idle')}
          {status && status.jobs.failed > 0 && <>
            <b>{done}/{total}</b> {t('work.prog.takes')}・<b>{status.lines.done}/{status.lines.total}</b> {t('work.prog.lines')}
            <span style={{ color: 'var(--bad)' }}> ・{t('work.prog.failed', { n: status.jobs.failed })}</span>{' '}
            <button className="btn small" type="button" aria-expanded={details} onClick={() => setDetails(true)}>{t('work.prog.details')}</button>
          </>}
          {engine?.state === 'loading' && ` ${t('work.prog.loading')}`}
          {colabState?.state === 'ready' && <> {t('work.colab.rented', { gpu: colabState.gpu ?? '' })}{units}{balance}{' '}
            <button className="btn small" type="button" onClick={() => doing(colab.stop)}>{t('work.colab.stop')}</button></>}
          {colabState?.state === 'stopping' && <> {t('work.colab.stopping')}</>}</span>
      ) : (
        <>
          <div className="lbl">
            {runningLabel()}{' '}
            <b>{done}/{total}</b> {t('work.prog.takes')}・<b>{status?.lines.done}/{status?.lines.total}</b> {t('work.prog.lines')}
            {status?.eta_sec != null && `・${t('work.prog.eta', { n: minutes(status.eta_sec) ?? 1 })}`}{onColab && units}
            {status && status.jobs.failed > 0 && <span style={{ color: 'var(--bad)' }}> ・{t('work.prog.failed', { n: status.jobs.failed })}</span>}
          </div>
          <div className="meter" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label={t('work.prog.all')}><i style={{ width: `${pct}%` }} /></div>
          <div className="actions">
            {status?.paused || status?.interrupted
              ? <button className="btn" type="button" onClick={() => doing(generation.resume)}>{t('work.prog.resume')}</button>
              : <button className="btn" type="button" disabled={!active || stopping !== null} onClick={() => stopThen(generation.pause)}>{t('work.prog.pause')}</button>}
            <button className="btn" type="button" disabled={!active || stopping !== null} onClick={() => stopThen(generation.cancel)}>{t('work.prog.cancel')}</button>
            {onColab && <button className="btn" type="button" disabled={stopping !== null} title={t('work.colab.tolocal.hint')} onClick={() => stopThen(generation.switchToLocal)}>{t('work.colab.tolocal')}</button>}
            <button className="btn" type="button" aria-expanded={details} onClick={() => setDetails(true)}>{t('work.prog.details')} ▾</button>
          </div>
          <div className="sublbl">{current ? t('work.prog.now', { id: currentLine?.source_id ?? '', speaker: currentLine?.speaker ?? '', a: (current.done_in_job ?? 0) + 1, b: current.requested_in_job ?? 0 }) : ''}</div>
          <div className="meter sub" role="progressbar" aria-valuenow={Math.round(stepPct)} aria-valuemin={0} aria-valuemax={100} aria-label={t('work.prog.step')}><i style={{ width: `${stepPct}%` }} /></div>
        </>
      )}
      <Dialog open={details} onClose={() => setDetails(false)} title={t('work.prog.details')} wide
        footer={<><span className="spacer" /><button className="btn" type="button" onClick={() => setDetails(false)}>{t('common.close')}</button></>}>
        {jobs.length === 0 ? <p className="muted">{t('work.prog.nojobs')}</p> : (
          <table><thead><tr><th>ID</th><th>{t('work.col.speaker')}</th><th>{t('work.col.text')}</th><th>{t('work.prog.takes')}</th><th>{t('work.col.state')}</th><th /></tr></thead>
            <tbody>{jobs.map((j) => (
              <tr key={j.id}><td className="num">{j.source_id_text}</td><td>{j.speaker}</td><td className="text">{j.text}</td><td className="num">{j.done_count}/{j.requested_count}</td>
                <td>{t(`work.job.${j.status}` as MessageKey)}{j.error_code && <span style={{ color: 'var(--bad)' }}> {t(`error.gen.${j.error_code}` as MessageKey)}</span>}</td>
                <td>{j.status === 'failed' && j.can_retry !== false && j.error_code !== 'preview_changed' &&
                  <button className="btn small" type="button" onClick={() => { void generation.retry(j.id).then(() => generation.jobs().then(setJobs)) }}>{t('work.prog.retry')}</button>}
                  {(j.status === 'queued' || j.status === 'paused') && <button className="btn small" type="button" onClick={() => { void generation.remove(j.id).then(() => generation.jobs().then(setJobs)) }}>{t('work.prog.remove')}</button>}</td></tr>
            ))}</tbody></table>
        )}
        {engine && <p className="muted">{t('work.prog.engine', { state: t(`work.engine.${engine.state}` as MessageKey), chunk: engine.chunk_size })}</p>}
        {colabState && (colabState.state !== 'stopped' || colabState.last_error) && <p className="muted">
          {t('work.colab.detail', { state: t(`work.colab.state.${colabState.state}` as MessageKey), gpu: colabState.gpu ?? '—' })}{units}{balance}
          {colabState.last_error && <span style={{ color: 'var(--bad)' }}> {t(`error.gen.${colabState.last_error}` as MessageKey)}</span>}
          {colabState.last_error === 'colab_login_required' && <> <button className="btn small" type="button" onClick={() => doing(colab.login)}>{t('work.colab.login')}</button></>}
        </p>}
      </Dialog>
    </footer>
  )
}
