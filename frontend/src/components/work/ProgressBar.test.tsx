import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ProgressBar } from './ProgressBar'

vi.mock('../../state/WorkProvider', () => ({
  useWork: () => ({ status: { jobs: { failed: 2, queued: 0, running: 0, paused: 0 }, eta_sec: 60, takes: { done: 0, total: 2 }, lines: { done: 0, total: 2 } } }),
}))

afterEach(() => vi.unstubAllGlobals())

it('only offers a retry when the failed job can still be retried', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => Response.json([
    { id: 'changed', status: 'failed', error_code: 'preview_changed', can_retry: false },
    { id: 'retry', status: 'failed', can_retry: true },
  ])))
  render(<ProgressBar />)
  expect(screen.queryByText(/生成中|残り約/)).toBeNull()
  expect(screen.getByText(/失敗 2/)).toBeTruthy()
  expect(screen.getAllByRole('button', { name: /詳細/ })).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: '詳細' }))
  await screen.findByText(/生成条件が変わりました/)
  expect(screen.getAllByRole('button', { name: 'もう一度生成する' })).toHaveLength(1)
})
