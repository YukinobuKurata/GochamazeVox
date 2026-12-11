import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { WorkScreen } from './WorkScreen'

const original = {
  id: 'p1', name: '朝の公園', folder_name: '朝の公園', folder_path: '/data/projects/story',
  project_code: 'p001', description: '', last_opened_at: null, source_kind: null, source_name: null,
}

describe('プロジェクトの複製と ZIP', () => {
  let projects: typeof original[]
  const request = vi.fn()

  beforeEach(() => {
    projects = [original]
    request.mockReset().mockImplementation(async (url: string) => {
      if (url.endsWith('/projects')) return Response.json(projects)
      if (url.endsWith('/duplicate') || url.endsWith('/from-archive')) {
        const project = { ...original, id: 'p2', name: '新しい台本' }
        projects = [...projects, project]
        return Response.json(project)
      }
      if (url.endsWith('/archive')) return Response.json({ path: '/backup/朝の公園_20261211_120000.zip' })
      if (url.endsWith('/backups')) return Response.json({ directory: '/backup' })
      if (url.endsWith('/choose/zip')) return Response.json({ path: '/backup/story.zip' })
      if (url.endsWith('/lines')) return Response.json({ lines: [], model: { kind: 'normal', label: '' } })
      if (url.endsWith('/p1') || url.endsWith('/p2')) return Response.json({ ...original, source: null })
      if (url.endsWith('/characters')) return Response.json([])
      return Response.json(null)
    })
    vi.stubGlobal('fetch', request)
  })

  afterEach(() => vi.unstubAllGlobals())

  function menu() {
    fireEvent.click(screen.getByRole('button', { name: 'プロジェクトの操作' }))
    return within(screen.getByRole('menu', { name: 'プロジェクトの操作' }))
  }

  it('uses the project menu to duplicate with audio unchecked by default', async () => {
    render(<WorkScreen />)
    await screen.findByRole('button', { name: /朝の公園/ })
    fireEvent.click(menu().getByRole('menuitem', { name: '複製する…' }))
    const dialog = within(screen.getByRole('dialog', { name: '複製する…' }))
    const audio = dialog.getByRole('checkbox', { name: 'テイクの音声もコピーする' })
    expect((audio as HTMLInputElement).checked).toBe(false)
    fireEvent.click(audio)
    fireEvent.click(dialog.getByRole('button', { name: '複製する' }))
    await waitFor(() => expect(request).toHaveBeenCalledWith('/api/v1/projects/p1/duplicate', expect.objectContaining({
      method: 'POST', body: JSON.stringify({ copy_takes: true }),
    })))
    expect(await screen.findByRole('button', { name: /新しい台本/ })).toBeTruthy()
  })

  it('uses the default backup folder for the project ZIP', async () => {
    render(<WorkScreen />)
    await screen.findByRole('button', { name: /朝の公園/ })
    fireEvent.click(menu().getByRole('menuitem', { name: 'このプロジェクトを ZIP に保存する…' }))
    const dialog = within(screen.getByRole('dialog', { name: 'このプロジェクトを ZIP に保存する…' }))
    expect(await dialog.findByText('/backup')).toBeTruthy()
    fireEvent.click(dialog.getByRole('button', { name: '保存する' }))
    expect(await dialog.findByText(/ZIP ファイルに保存しました/)).toBeTruthy()
  })

  it('imports a selected ZIP from the new project dialog', async () => {
    render(<WorkScreen />)
    await screen.findByRole('button', { name: /朝の公園/ })
    fireEvent.click(menu().getByRole('menuitem', { name: /新しいプロジェクト/ }))
    const create = within(screen.getByRole('dialog', { name: '新しいプロジェクト' }))
    fireEvent.click(create.getByRole('button', { name: 'ZIP から読み込む' }))
    const importer = within(screen.getByRole('dialog', { name: 'ZIP から読み込む' }))
    expect((importer.getByRole('button', { name: '読み込む' }) as HTMLButtonElement).disabled).toBe(true)
    fireEvent.click(importer.getByRole('button', { name: 'ZIP を選ぶ' }))
    expect(await importer.findByText('/backup/story.zip')).toBeTruthy()
    fireEvent.click(importer.getByRole('button', { name: '読み込む' }))
    expect(await screen.findByRole('button', { name: /新しい台本/ })).toBeTruthy()
  })
})
