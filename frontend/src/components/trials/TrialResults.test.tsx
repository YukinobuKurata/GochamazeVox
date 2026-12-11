import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Trial, TrialFilter, TrialJob } from '../../api/trials'
import { TrialResults } from './TrialResults'
import { TRIAL_POLL_MS, useTrials } from './useTrials'

const trial = (id: string, extra: Partial<Trial> = {}): Trial => ({
  id, job_id: 'j1', kind: 'trial', character_id: 'akari', dictionary_id: null, project_id: null,
  input: { text: 'おはよう', ref_set_name: 'ふだん用' }, sent_text: 'おはよう', duration: 2.345, sample_rate: 24000,
  seed: 1, created_at: '2026-12-10T00:00:00Z', ...extra,
})
const job = (extra: Partial<TrialJob>): TrialJob => ({
  job_id: 'j9', kind: 'trial', status: 'queued', requested: 3, done: 0, error_code: null, created_at: '',
  character_id: 'akari', dictionary_id: null, ...extra,
})

function Harness({ filter }: { filter: TrialFilter | null }) {
  const state = useTrials(filter)
  return (
    <>
      <button type="button" onClick={() => { void state.create({ kind: 'trial', character_id: 'akari', text: 'x', count: 2 }) }}>頼む</button>
      <TrialResults title="試し生成の結果" state={state} label={(item, n) => `試し ${n}（${item.input.ref_set_name}）`}
        action={(item) => <button type="button">足す {item.id}</button>} />
    </>
  )
}

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('shared trial results (stage 5b K-0)', () => {
  it('lists the filtered trials with numbers from the oldest, shows waiting and failed jobs of this filter only', async () => {
    const calls: string[] = []
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`)
      return Response.json({
        trials: [trial('t2'), trial('t1', { duration: null })],
        jobs: [job({}), job({ job_id: 'j8', status: 'failed', error_code: 'ref_set_empty' }), job({ job_id: 'other', character_id: 'uki' })],
      })
    }))
    render(<Harness filter={{ kind: 'trial', character_id: 'akari' }} />)
    expect(await screen.findByText('試し 2（ふだん用）')).toBeTruthy()
    expect(screen.getByText('試し 1（ふだん用）')).toBeTruthy()
    expect(screen.getByText('2.3 秒')).toBeTruthy()
    expect(screen.getByRole('button', { name: '足す t2' })).toBeTruthy()
    expect(screen.getAllByText('順番待ち…')).toHaveLength(1)
    expect(screen.getByText('作れませんでした：参照音声グループに参照音声がありません')).toBeTruthy()
    expect(calls[0]).toBe('GET /api/v1/trials?kind=trial&character_id=akari')
  })

  it('asks for a trial, dismisses a failed job and deletes all results after confirming', async () => {
    const calls: string[] = []
    let failed = true
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      calls.push(`${method} ${url}${init?.body ? ` ${String(init.body)}` : ''}`)
      if (method === 'POST' && url.endsWith('/trials')) return Response.json({ job_id: 'new' })
      if (method === 'DELETE' && url.includes('/trials/jobs/')) { failed = false; return Response.json({ job_id: 'j8' }) }
      if (method === 'DELETE') return Response.json({ deleted: 1 })
      return Response.json({ trials: [trial('t1')], jobs: failed ? [job({ job_id: 'j8', status: 'failed', error_code: 'oom' })] : [] })
    }))
    render(<Harness filter={{ kind: 'trial', character_id: 'akari' }} />)
    await screen.findByText('試し 1（ふだん用）')
    fireEvent.click(screen.getByRole('button', { name: '頼む' }))
    await waitFor(() => expect(calls.some((c) => c.startsWith('POST /api/v1/trials {"kind":"trial","character_id":"akari","text":"x","count":2}'))).toBe(true))
    fireEvent.click(screen.getByRole('button', { name: '閉じる' }))
    await waitFor(() => expect(screen.queryByText(/作れませんでした/)).toBeNull())
    fireEvent.click(screen.getByRole('button', { name: '結果をすべて削除…' }))
    expect(screen.getByText('ここに出ている試しの音声 1 件を、「試し」フォルダの音声ファイルごと削除します。元に戻せません。よろしいですか？')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '削除する' }))
    await waitFor(() => expect(calls).toContain('DELETE /api/v1/trials?kind=trial&character_id=akari'))
  })

  it('reads the list again while a job is pending, and shows nothing without a filter', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    let reads = 0
    vi.stubGlobal('fetch', vi.fn(async () => {
      reads += 1
      return Response.json({ trials: [], jobs: reads < 3 ? [job({ status: 'running', done: 1 })] : [] })
    }))
    const { rerender } = render(<Harness filter={{ kind: 'trial', character_id: 'akari' }} />)
    expect(await screen.findByText('生成中… 1/3')).toBeTruthy()
    await act(async () => { await vi.advanceTimersByTimeAsync(TRIAL_POLL_MS * 3) })
    expect(screen.getByText('まだありません')).toBeTruthy()
    const settled = reads
    expect(settled).toBeGreaterThanOrEqual(3)
    await act(async () => { await vi.advanceTimersByTimeAsync(TRIAL_POLL_MS * 3) })
    expect(reads).toBe(settled) // no job pending: no more reads
    rerender(<Harness filter={null} />)
    await waitFor(() => expect(screen.getByText('まだありません')).toBeTruthy())
    expect(reads).toBe(settled)
  })
})
