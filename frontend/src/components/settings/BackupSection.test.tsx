import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { BackupSection } from './BackupSection'

const name = 'GochamazeVox-backup_20261211_120000.zip'
const entry = {
  name, path: `/backup/${name}`, size: 1024, token: 'confirmed-zip',
  created_at: '2026-12-11T12:00:00Z', projects: 3, takes: 10, app_version: '0.9.0', db_version: 7,
}

describe('バックアップと復元', () => {
  let pending: string | null
  let items: typeof entry[]
  const fetchBackup = vi.fn()

  beforeEach(() => {
    pending = null
    items = [entry]
    fetchBackup.mockReset().mockImplementation(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      if (url.endsWith('/backups/estimate')) return Response.json({ bytes: 4096 })
      if (url.endsWith('/backups/progress')) return Response.json({ progress: { done: 2048, total: 4096 } })
      if (url.endsWith('/backups') && method === 'POST') return Response.json(entry)
      if (url.endsWith('/backups')) return Response.json({
        items, pending, result: null, directory: '/backup', backup_dir: '', daily_backup_keep: 14,
      })
      if (method === 'POST' && url.endsWith('/restore')) {
        pending = name
        return Response.json({ pending })
      }
      if (method === 'DELETE' && url.endsWith('/backups/restore')) {
        pending = null
        return Response.json({ pending })
      }
      if (method === 'DELETE' && url.includes(name)) {
        items = []
        return Response.json({ name })
      }
      throw new Error(url)
    })
    vi.stubGlobal('fetch', fetchBackup)
  })

  afterEach(() => vi.unstubAllGlobals())

  it('shows the archive summary before scheduling and can cancel the scheduled restore', async () => {
    render(<BackupSection />)
    expect(await screen.findByText(name)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: '復元する' }))
    const confirmation = within(screen.getByRole('dialog', { name: '復元する内容を確認する' }))
    expect(confirmation.getByText('プロジェクトの数')).toBeTruthy()
    expect(confirmation.getByText('3')).toBeTruthy()
    expect(confirmation.getByText('テイクの数')).toBeTruthy()
    expect(confirmation.getByText('10')).toBeTruthy()
    expect(confirmation.getByText('1 KB')).toBeTruthy()
    expect(pending).toBeNull()
    fireEvent.click(confirmation.getByRole('button', { name: '次に起動した時に復元する' }))
    const cancel = await screen.findByRole('button', { name: '予約を取り消す' })
    expect(screen.getByText(/起動し直してください/)).toBeTruthy()
    expect((screen.getByRole('button', { name: '削除する' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(cancel)
    await waitFor(() => expect(screen.queryByRole('button', { name: '予約を取り消す' })).toBeNull())
  })

  it('shows the size estimate and waits for confirmation before creating', async () => {
    render(<BackupSection />)
    fireEvent.click(await screen.findByRole('button', { name: 'いま作る' }))
    const confirmation = within(await screen.findByRole('dialog', { name: '全体のバックアップを作る' }))
    expect(confirmation.getByText(/4 KB/)).toBeTruthy()
    expect(fetchBackup.mock.calls.some(([url, init]) => url.endsWith('/backups') && init?.method === 'POST')).toBe(false)
    fireEvent.click(confirmation.getByRole('button', { name: 'いま作る' }))
    expect(await screen.findByText(/バックアップを作りました。/)).toBeTruthy()
  })

  it('shows details and asks for confirmation before deleting the ZIP', async () => {
    render(<BackupSection />)
    fireEvent.click(await screen.findByRole('button', { name: '内容を確認する' }))
    const details = within(screen.getByRole('dialog', { name: 'バックアップの中身' }))
    expect(details.getByText(name)).toBeTruthy()
    fireEvent.click(details.getByRole('button', { name: '閉じる' }))
    fireEvent.click(screen.getByRole('button', { name: '削除する' }))
    const confirmation = within(screen.getByRole('dialog', { name: 'バックアップを削除する' }))
    expect(confirmation.getByText('このバックアップのファイルを削除します。元に戻せません。')).toBeTruthy()
    expect(items).toHaveLength(1)
    fireEvent.click(confirmation.getByRole('button', { name: '削除する' }))
    expect(await screen.findByText('保存先に全体のバックアップがありません。')).toBeTruthy()
  })
})
