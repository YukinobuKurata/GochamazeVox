import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError } from '../../api/client'
import { jobMatches, trials as trialsApi, type Trial, type TrialFilter, type TrialJob, type TrialRequest } from '../../api/trials'
import type { MessageKey } from '../../i18n'

/** How often the list is read again while a trial job is waiting or running (also covers ?sse=0). */
export const TRIAL_POLL_MS = 2000

export type TrialsState = {
  trials: Trial[]
  jobs: TrialJob[]
  loaded: boolean
  error: MessageKey | null
  busy: boolean
  reload: () => Promise<void>
  /** Ask for a trial; resolves with the job id, or null when the request was refused (see ``error``). */
  create: (body: TrialRequest) => Promise<string | null>
  removeAll: () => Promise<void>
  dismissJob: (jobId: string) => Promise<void>
  openFolder: () => Promise<void>
}

const messageOf = (err: unknown): MessageKey => (err instanceof ApiError ? err.messageKey : 'error.internal_error')

/**
 * Trials and waiting/failed trial jobs for one filter (a speaker's trials, a dictionary's try-reads).
 * Reloads on the server's "trial" and "job" events and, while a job is pending, every few seconds.
 * Pass ``null`` while there is nothing to show (no speaker or dictionary chosen).
 */
export function useTrials(filter: TrialFilter | null): TrialsState {
  const enabled = filter !== null
  const kind = filter?.kind
  const characterId = filter?.character_id
  const dictionaryId = filter?.dictionary_id
  const wanted = useMemo<TrialFilter | null>(
    () => (enabled ? { kind, character_id: characterId, dictionary_id: dictionaryId } : null),
    [enabled, kind, characterId, dictionaryId],
  )
  const [trials, setTrials] = useState<Trial[]>([])
  const [jobs, setJobs] = useState<TrialJob[]>([])
  const [loaded, setLoaded] = useState(false)
  const [error, setError] = useState<MessageKey | null>(null)
  const [busy, setBusy] = useState(false)
  const current = useRef(wanted)
  current.current = wanted

  const reload = useCallback(async () => {
    if (!wanted) { setTrials([]); setJobs([]); setLoaded(true); return }
    try {
      const result = await trialsApi.list(wanted)
      if (current.current !== wanted) return
      setTrials(result.trials)
      setJobs(result.jobs.filter((job) => jobMatches(job, wanted)))
      setLoaded(true)
    } catch (err) {
      if (current.current === wanted) setError(messageOf(err))
    }
  }, [wanted])

  useEffect(() => {
    setLoaded(false)
    setTrials([])
    setJobs([])
    setError(null)
    void reload()
  }, [reload])

  // Live updates from the server (the work screen's own stream is closed while another tab is open).
  useEffect(() => {
    if (!wanted || typeof EventSource === 'undefined' || new URLSearchParams(window.location.search).get('sse') === '0') return
    let timer: number | undefined
    const source = new EventSource('/api/v1/events')
    const refresh = () => { window.clearTimeout(timer); timer = window.setTimeout(() => { void reload() }, 250) }
    source.addEventListener('trial', refresh)
    source.addEventListener('job', refresh)
    return () => { window.clearTimeout(timer); source.close() }
  }, [wanted, reload])

  const pending = jobs.some((job) => job.status !== 'failed')
  useEffect(() => {
    if (!pending) return
    const timer = window.setInterval(() => { void reload() }, TRIAL_POLL_MS)
    return () => window.clearInterval(timer)
  }, [pending, reload])

  const guard = useCallback(async <T,>(work: () => Promise<T>): Promise<T | null> => {
    setBusy(true)
    setError(null)
    try {
      return await work()
    } catch (err) {
      setError(messageOf(err))
      return null
    } finally {
      setBusy(false)
    }
  }, [])

  const create = useCallback((body: TrialRequest) => guard(async () => {
    const { job_id } = await trialsApi.create(body)
    await reload()
    return job_id
  }), [guard, reload])

  const removeAll = useCallback(async () => {
    if (!wanted) return
    await guard(async () => { await trialsApi.removeAll(wanted); await reload() })
  }, [guard, wanted, reload])

  const dismissJob = useCallback(async (jobId: string) => {
    await guard(async () => { await trialsApi.dismissJob(jobId); await reload() })
  }, [guard, reload])

  const openFolder = useCallback(async () => { await guard(() => trialsApi.openFolder()) }, [guard])

  return { trials, jobs, loaded, error, busy, reload, create, removeAll, dismissJob, openFolder }
}
