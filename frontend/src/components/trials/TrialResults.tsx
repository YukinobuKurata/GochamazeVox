import { useEffect, useRef, useState, type ReactNode } from 'react'
import { trials as trialsApi, type Trial, type TrialJob } from '../../api/trials'
import { useI18n, type MessageKey } from '../../i18n'
import { Dialog } from '../ui/Dialog'
import type { TrialsState } from './useTrials'

type Props = {
  /** Heading of the list, e.g. 「試し生成の結果」. */
  title: string
  state: TrialsState
  /** Name of one result. ``number`` counts from the oldest shown result (1, 2, 3 …), so it stays put as new ones arrive. */
  label: (trial: Trial, number: number) => string
  /** Extra control at the right end of a row (e.g. 「この声を、参照音声グループに追加する…」). */
  action?: (trial: Trial) => ReactNode
}

/** The shared result list of trial voices and try-reads (docs/STAGE5B.md K-0). */
export function TrialResults({ title, state, label, action }: Props) {
  const { t } = useI18n()
  const audio = useRef<HTMLAudioElement | null>(null)
  const [playing, setPlaying] = useState<string | null>(null)
  const [confirm, setConfirm] = useState(false)
  const { trials, jobs } = state

  useEffect(() => () => { audio.current?.pause() }, [])
  // A result that was deleted while playing stops.
  useEffect(() => {
    if (playing && !trials.some((trial) => trial.id === playing)) { audio.current?.pause(); setPlaying(null) }
  }, [playing, trials])

  const toggle = (trial: Trial) => {
    if (audio.current === null) {
      if (typeof Audio === 'undefined') return
      audio.current = new Audio()
      audio.current.addEventListener('ended', () => setPlaying(null))
    }
    const element = audio.current
    if (playing === trial.id) { element.pause(); setPlaying(null); return }
    element.pause()
    element.src = trialsApi.audioUrl(trial.id)
    setPlaying(trial.id)
    void element.play().catch(() => setPlaying(null))
  }

  const jobText = (job: TrialJob) => {
    if (job.status === 'queued') return t('trial.queued')
    if (job.status === 'paused') return t('trial.paused')
    return t('trial.running', { done: job.done, total: job.requested })
  }
  const pending = jobs.filter((job) => job.status !== 'failed')
  const failed = jobs.filter((job) => job.status === 'failed')

  return (
    <section className="trial-results" aria-label={title}>
      <div className="trial-results-head">
        <h3>{title} <span className="trial-count">{t('trial.count', { n: trials.length })}</span></h3>
        <button type="button" className="btn small" disabled={state.busy} onClick={() => { void state.openFolder() }}>{t('trial.openFolder')}</button>
      </div>
      {pending.map((job) => (
        <div key={job.job_id} className="trial-row trial-pending">
          <span>{jobText(job)}</span>
          <progress max={Math.max(job.requested, 1)} value={job.status === 'running' ? job.done : undefined} aria-label={jobText(job)} />
        </div>
      ))}
      <div aria-live="polite">
        {failed.map((job) => (
          <div key={job.job_id} className="trial-row trial-failed">
            <span>{t('trial.failed', { reason: t(`error.gen.${job.error_code ?? 'generation_failed'}` as MessageKey) })}</span>
            <button type="button" className="btn small" onClick={() => { void state.dismissJob(job.job_id) }}>{t('trial.dismiss')}</button>
          </div>
        ))}
        {state.error && <p className="trial-error" role="alert">{t(state.error)}</p>}
      </div>
      {trials.length === 0 && pending.length === 0 && state.loaded && <p className="trial-empty">{t('trial.empty')}</p>}
      {trials.length > 0 && (
        <ul className="trial-list">
          {trials.map((trial, index) => {
            const name = label(trial, trials.length - index)
            const isPlaying = playing === trial.id
            return (
              <li key={trial.id} className="trial-row">
                <button type="button" className="play" aria-label={`${t(isPlaying ? 'trial.pause' : 'trial.play')} ${name}`} onClick={() => toggle(trial)}>
                  {isPlaying ? '❚❚' : '▶'}
                </button>
                <span className="trial-name" title={trial.sent_text}>{name}</span>
                <span className="trial-duration">{trial.duration == null ? '' : t('trial.seconds', { n: trial.duration.toFixed(1) })}</span>
                {action && <span className="trial-action">{action(trial)}</span>}
              </li>
            )
          })}
        </ul>
      )}
      <div className="trial-results-foot">
        <button type="button" className="btn small" disabled={state.busy || (trials.length === 0 && failed.length === 0)} onClick={() => setConfirm(true)}>{t('trial.removeAll')}</button>
        <span className="trial-note">{t('trial.note')}</span>
      </div>
      {confirm && (
        <Dialog open title={t('trial.removeAllTitle')} onClose={() => setConfirm(false)} footer={<>
          <button autoFocus type="button" className="btn" onClick={() => setConfirm(false)}>{t('trial.cancel')}</button>
          <button type="button" className="btn danger" disabled={state.busy} onClick={() => { void state.removeAll().then(() => setConfirm(false)) }}>{t('trial.remove')}</button>
        </>}>
          <p>{t('trial.removeAllConfirm', { n: trials.length })}</p>
        </Dialog>
      )}
    </section>
  )
}
