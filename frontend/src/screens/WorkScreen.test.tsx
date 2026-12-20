import { act, createEvent, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { HistoryChange, Line, Take } from '../api/work'
import { DEFAULT_FILTERS, visibleLines } from '../state/filters'
import { passesRating } from '../components/work/TakePanel'
import { warningsFor } from '../components/work/LineDetail'
import { WorkScreen } from './WorkScreen'
import { I18nProvider } from '../i18n'

const line = (over: Partial<Line>): Line => ({
  id: 'l1', source_id: '1', order: 10, generate: true, speaker: 'あかり', text: 'おはよう', reading: '', voice_caption: '', ref_set_name: '', style_caption: '',
  speed: null, seed: null, origin: 'source', in_source: true, passthrough: [['シーン', '朝の公園']], cfg_override: {}, adopted_take_id: null, adopted_take_no: null,
  duration: null, takes: 0, unrated: 0, rejected: 0, best_rating: null, stale: [], unsynced: [], generating: false, voice: { mode: 'reference', error: null, warnings: [] },
  playback: null, failed: false,
  character: { slug: 'akari', image: false, voice_mode: 'reference' }, dict_enabled: true, dict_on_reading: true, ...over,
})
const take = (over: Partial<Take>): Take => ({
  id: 't1', take_no: 1, duration: 3.2, rating: null, rejected: false, adopted: false, seed: 5, base_seed: 5, candidate_index: 0, created_at: '2026-12-09', file_deleted: false, location: 'local', gpu_name: null,
  path: 'X:\\data\\a.wav', conditions: { model: 'normal', text: 'おはよう', style_caption: null, voice: null, speed: 1, warnings: [], irodori_commit: 'abc1234', messages: [], cfg: {} }, ...over,
})

describe('filters and sorting', () => {
  const lines = [
    line({ id: 'a', source_id: '10', speaker: 'うき', duration: 2, takes: 3, best_rating: 4, adopted_take_id: 'x' }),
    line({ id: 'b', source_id: '2', speaker: 'あかり', stale: ['text'], takes: 1 }),
    line({ id: 'c', source_id: '3', speaker: 'あかり', generate: false }),
    line({ id: 'd', source_id: '4', speaker: 'ナレ', unsynced: ['text'], passthrough: [['シーン', '雨の日'], ['カット', '3']] }),
  ]
  const ids = (f = {}) => visibleLines(lines, { ...DEFAULT_FILTERS, ...f }).map((l) => l.id)
  it('keeps script order by default', () => expect(ids()).toEqual(['a', 'b', 'c', 'd']))
  it('filters by state', () => {
    expect(ids({ status: 'stale' })).toEqual(['b'])
    expect(ids({ status: 'unsynced' })).toEqual(['d'])
    expect(ids({ status: 'hide_skip' })).toEqual(['a', 'b', 'd'])
    expect(ids({ status: 'not_adopted' })).toEqual(['b', 'd'])  // "no good take yet" (7-3): b has takes but none rated 3+, d has none
    expect(ids({ status: 'no_good' })).toEqual(['b', 'd'])
  })
  it('filters by speaker and by any pass-through column (25-4)', () => {
    expect(ids({ speakers: ['あかり'] })).toEqual(['b', 'c'])
    expect(ids({ column: { name: 'シーン', value: '雨' } })).toEqual(['d'])
    expect(ids({ column: { name: 'カット', value: '' } })).toEqual(['a', 'b', 'c', 'd'])
  })
  it('sorts by id number, speaker and length', () => {
    expect(ids({ sort: 'id' })).toEqual(['b', 'c', 'd', 'a'])
    expect(ids({ sort: 'duration' })[0]).toBe('a')
    expect(ids({ sort: 'speaker' })[0]).toBe('b')
  })
})

describe('rating filter (decision 25-16)', () => {
  const rated = (rating: number | null) => take({ rating })
  it('matches exact, at-least and unrated', () => {
    expect(passesRating(rated(null), 'unrated')).toBe(true)
    expect(passesRating(rated(3), 'unrated')).toBe(false)
    expect(passesRating(rated(4), 'min4')).toBe(true)
    expect(passesRating(rated(3), 'min4')).toBe(false)
    expect(passesRating(rated(null), 'min1')).toBe(false)
    expect(passesRating(rated(2), 'eq2')).toBe(true)
    expect(passesRating(rated(3), 'eq2')).toBe(false)
  })
})

describe('warnings on a line', () => {
  const draft = (over: object) => ({ speaker: '', text: 'a', reading: '', voice_caption: '', ref_set_name: '', style_caption: '', speed: '', seed: '', ...over })
  it('flags Japanese free-form tags, unclosed range tags and tags in the line', () => {
    expect(warningsFor(line({}), draft({ reading: '[小さく笑って]はい' }))).toContain('work.warn.tag_japanese')
    expect(warningsFor(line({}), draft({ reading: '<whisper>はい' }))).toContain('work.warn.tag_unclosed')
    expect(warningsFor(line({}), draft({ text: '[laugh]はい' }))).toContain('work.warn.tag_in_text')
    expect(warningsFor(line({}), draft({ reading: '[soft breathy sigh]はい<whisper>x</whisper>' }))).toEqual([])
  })
  it('explains voice problems', () => {
    const l = line({ voice: { mode: 'voice_caption', error: null, warnings: ['voice_varies_per_line'] } })
    expect(warningsFor(l, draft({}))).toContain('work.warn.vc')
    expect(warningsFor(line({ voice: { mode: 'reference', error: 'ref_set_not_found', warnings: [] } }), draft({}))).toContain('work.warn.ref_missing')
  })
})

describe('Work screen', () => {
  let lines: Line[]
  let takes: Take[]
  let removed: Line[]
  let projectList: { id: string; name: string; folder_name: string; folder_path: string; project_code: string; description: string; last_opened_at: string | null; source_kind: string | null; source_name: string | null }[]
  let removedProjects: typeof projectList
  let projectSource: { kind: string; locator: string; tab_name: string; display_name: string; id_prefix: string; last_imported_at: string | null; last_written_at: string | null; can_write: boolean; write_blocker: string | null } | null
  let folderMissing = false
  let googleAccount: { has_client_secret: boolean; signed_in: boolean; can_write: boolean; sign_in: string; error: string | null; writeback_enabled: boolean }
  let exportFailCode: 'file_exists' | 'file_locked' | null = null
  const calls: { url: string; method: string; body: unknown }[] = []
  let consented = true
  let location: 'local' | 'colab'
  let holdHistory: (() => Promise<void>) | undefined
  let waitForLineSave: (() => Promise<Response | undefined>) | undefined
  const setAdopted = (id: string | null) => {
    lines = lines.map((line) => line.id === 'l1' ? { ...line, adopted_take_id: id } : line)
    takes = takes.map((take) => ({ ...take, adopted: take.id === id }))
  }
  beforeEach(() => {
    calls.length = 0
    localStorage.clear()
    removed = []
    removedProjects = []
    projectSource = null
    folderMissing = false
    googleAccount = { has_client_secret: false, signed_in: false, can_write: false, sign_in: 'idle', error: null, writeback_enabled: true }
    exportFailCode = null
    holdHistory = undefined
    waitForLineSave = undefined
    consented = true
    location = 'local'
    projectList = [{ id: 'p1', name: '朝の公園', folder_name: '朝の公園', folder_path: 'X:\\user-data-itts-v5\\projects\\朝の公園', project_code: 'p001', description: '', last_opened_at: null, source_kind: null, source_name: null }]
    lines = [
      line({ id: 'l1', source_id: '1', takes: 2, unrated: 2, adopted_take_id: 't1', adopted_take_no: 1, duration: 3.2, playback: { id: 't1', take_no: 1, kind: 'adopted', rejected: false } }),
      line({ id: 'l2', source_id: '2', order: 20, speaker: 'うき', text: 'ねえ', stale: ['text'], takes: 1, unrated: 1, playback: { id: 't2', take_no: 2, kind: 'latest', rejected: false } }),
      line({ id: 'l3', source_id: '3', order: 30, speaker: 'SE', text: '（鳥）', generate: false, character: null }),
    ]
    takes = [take({ id: 't2', take_no: 2, rating: 3 }), take({ id: 't1', take_no: 1, adopted: true })]
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const body = init?.body ? JSON.parse(String(init.body)) : undefined
      calls.push({ url, method, body })
      if (url.endsWith('/generation/jobs') && method === 'POST' && (body?.location ?? location) === 'colab' && !consented)
        return Response.json({ error: { code: 'colab_consent_required', params: {} } }, { status: 409 })
      if (url.endsWith('/settings') && method === 'PATCH') {
        consented = body?.colab_consented ?? consented
        location = body?.generation_location ?? location
      }
      if (url.includes('/colab/status')) return Response.json({ runner: { state: 'stopped' }, consented, tested_cli_version: '0.8.0', cli_found: true, logged_in: true, balance: 12.5 })
      if (url.endsWith('/projects') && method === 'GET') return Response.json(projectList)
      if (url.endsWith('/projects/p1') && method === 'DELETE') {
        removedProjects.push(...projectList.filter((p) => p.id === 'p1'))
        projectList = projectList.filter((p) => p.id !== 'p1')
        return Response.json({ id: 'p1' })
      }
      if (url.endsWith('/projects/p1/restore') && method === 'POST') {
        projectList = [...projectList, ...removedProjects]
        removedProjects = []
        return Response.json({ id: 'p1' })
      }
      if (url.endsWith('/projects/p1/open-folder') && method === 'POST') {
        if (folderMissing) return Response.json({ error: { code: 'project_folder_not_found', params: {} } }, { status: 404 })
        return Response.json({ id: 'p1' })
      }
      if (url.endsWith('/projects/p1/source/reveal') && method === 'POST') {
        if (!projectSource) return Response.json({ error: { code: 'source_not_connected', params: {} } }, { status: 404 })
        return Response.json({ id: 'p1', kind: projectSource.kind })
      }
      if (url.endsWith('/projects/p1')) return Response.json({ id: 'p1', name: '朝の公園', folder_name: '朝の公園', folder_path: 'X:\\user-data-itts-v5\\projects\\朝の公園', source: projectSource })
      if (url.endsWith('/projects/p1/lines')) return Response.json({ lines, model: { kind: 'normal', label: 'Irodori-TTS v5-Small' } })
      if (url.endsWith('/projects/p2/lines')) return Response.json({ lines: [], model: { kind: 'normal', label: 'Irodori-TTS v5-Small' } })
      if (url.endsWith('/projects/p1/open')) return Response.json({ id: 'p1' })
      if (url.endsWith('/projects/p1/history/apply') && method === 'POST') {
        await holdHistory?.()
        const changes = body.changes as HistoryChange[]
        for (const { target, id, expect } of changes) {
          const line = [...lines, ...removed].find((item) => item.id === id)
          const take = takes.find((item) => item.id === id)
          const current = target === 'line' && line
            ? { ...line, removed: removed.includes(line), order_value: line.order, cfg_override_json: line.cfg_override }
            : take
          if (!current || Object.entries(expect).some(([key, value]) => JSON.stringify(Reflect.get(current, key)) !== JSON.stringify(value))) {
            return Response.json({ error: { code: 'undo_conflict' } }, { status: 409 })
          }
        }
        for (const { target, id, set } of changes) {
          if (target === 'take') {
            takes = takes.map((item) => item.id === id ? { ...item, ...set } : item)
            continue
          }
          const { removed: hide, order_value: order, cfg_override_json: cfg, adopted_take_id: adopted, ...fields } = set
          if (typeof hide === 'boolean') {
            const from = hide ? lines : removed
            const moved = from.find((item) => item.id === id)!
            lines = hide ? lines.filter((item) => item !== moved) : [...lines, moved]
            removed = hide ? [...removed, moved] : removed.filter((item) => item !== moved)
          }
          if ('adopted_take_id' in set && id === 'l1') setAdopted(adopted as string | null)
          lines = lines.map((item) => item.id !== id ? item : {
            ...item, ...fields, order: typeof order === 'number' ? order : item.order,
            ...('adopted_take_id' in set && { adopted_take_id: adopted as string | null }),
            cfg_override: (cfg as Line['cfg_override'] | undefined) ?? item.cfg_override,
          }).sort((a, b) => a.order - b.order)
        }
        return Response.json({ ok: true })
      }
      if (url.endsWith('/projects/p1/lines/reorder')) {
        const order = body.after_id === null ? 0 : 40
        lines = lines.map((line) => line.id === body.line_id ? { ...line, order } : line).sort((a, b) => a.order - b.order)
        return Response.json({ id: body.line_id, order })
      }
      if (url.endsWith('/projects/p1/lines/bulk')) {
        const fields = body.action === 'set' ? body.values
          : body.action === 'ack_stale' ? {} : { generate: body.action === 'generate_on' }
        lines = lines.map((line) => body.line_ids.includes(line.id) ? { ...line, ...fields } : line)
        return Response.json({ changed: body.line_ids.length })
      }
      if (url.endsWith('/lines/l1/adopt') && method === 'POST') {
        setAdopted(body.take_id)
        return Response.json({ id: 'l1' })
      }
      if (url.includes('/takes/') && method === 'PATCH') {
        const id = url.split('/').at(-1)
        if (body.rejected && takes.some((take) => take.id === id && take.adopted)) setAdopted(null)
        takes = takes.map((take) => take.id === id ? { ...take, ...body } : take)
        return Response.json({ id })
      }
      if (url.endsWith('/speaker-groups')) return Response.json([])
      if (url.endsWith('/characters')) return Response.json([
        { display_name: 'あかり', ref_sets: ['ふだん用', '明るい演技用'] },
        { display_name: '登録のみ', ref_sets: [] },
      ])
      if (method === 'DELETE' && url.includes('/lines/')) {
        const id = url.split('/').at(-1)
        removed.push(...lines.filter((item) => item.id === id))
        lines = lines.filter((item) => item.id !== id)
        return Response.json({ id })
      }
      if (method === 'POST' && url.endsWith('/restore')) {
        const id = url.split('/').at(-2)
        lines = [...lines, ...removed.filter((item) => item.id === id)].sort((a, b) => a.order - b.order)
        removed = removed.filter((item) => item.id !== id)
        return Response.json({ id })
      }
      if (url.endsWith('/projects/p1/lines/paste/preview')) {
        const text = String(body?.text ?? '')
        const renumber = Boolean(body?.renumber_duplicates)
        if (text.includes('DUPLICATE_ALL')) {
          return Response.json(
            renumber
              ? { mode: 'table', add: 2, skip: 0, renumbered: 2, columns: ['ID', '話者', 'セリフ'], passthrough: ['シーン'] }
              : { mode: 'table', add: 0, skip: 2, renumbered: 0, columns: ['ID', '話者', 'セリフ'], passthrough: ['シーン'] },
          )
        }
        if (text.includes('ID,話者,セリフ')) {
          return Response.json(
            renumber
              ? { mode: 'table', add: 3, skip: 0, renumbered: 2, columns: ['ID', '話者', 'セリフ'], passthrough: ['シーン'] }
              : { mode: 'table', add: 1, skip: 2, renumbered: 0, columns: ['ID', '話者', 'セリフ'], passthrough: ['シーン'] },
          )
        }
        return Response.json({ mode: 'simple', add: text.split(/\r?\n/).filter((r: string) => r.trim()).length, skip: 0, renumbered: 0, columns: [], passthrough: [] })
      }
      if (url.endsWith('/sources/inspect')) return Response.json({ tabs: [] })
      if (url.endsWith('/sources/import/preview')) return Response.json({
        preview_id: 'prev-1', source: { kind: 'csv', display_name: '台本.csv', tab_name: '', last_imported_at: null },
        columns: { known: ['ID', '並び順', '話者', 'セリフ'], passthrough: [] },
        new: [{ id: '1', row: 2, speaker: 'あかり', text: 'おはよう', order: '10' }],
        changes: [], passthrough_only: [], gone: [], restored: [], conflicts: [], issues: [], next_id: 2,
      })
      if (url.endsWith('/google/status')) return Response.json(googleAccount)
      if (url.endsWith('/projects/p1/script/export') && method === 'POST') {
        if (exportFailCode === 'file_exists' && !body?.overwrite) {
          return Response.json({ error: { code: 'file_exists', params: { path: body?.path ?? '' } } }, { status: 409 })
        }
        if (exportFailCode === 'file_locked') {
          return Response.json({ error: { code: 'file_locked', params: { path: body?.path ?? '' } } }, { status: 409 })
        }
        const connected = Boolean(body?.connect_as_source)
        const nextSource = connected
          ? {
            kind: body.format, locator: body.format === 'google' ? '1SheetId1234567890' : body.path,
            tab_name: body.format === 'csv' ? '' : '台本', display_name: body.format === 'google' ? `${body.title} / 台本` : '朝の公園.csv',
            id_prefix: '', last_imported_at: '2026-12-10T00:00:00Z', last_written_at: '2026-12-10T00:00:00Z', can_write: true, write_blocker: null,
          }
          : null
        if (nextSource) projectSource = nextSource
        return Response.json({
          format: body.format, path: body.format === 'google' ? null : body.path,
          spreadsheet_id: body.format === 'google' ? '1SheetId1234567890' : null,
          url: body.format === 'google' ? 'https://docs.google.com/spreadsheets/d/1SheetId1234567890/edit#gid=0' : null,
          tab_name: body.format === 'csv' ? '' : '台本', lines: lines.length, connected, source: nextSource,
        })
      }
      if (method === 'PATCH' && url.includes('/lines/')) {
        const failure = await waitForLineSave?.()
        if (failure) return failure
        const id = url.split('/').at(-1)
        lines = lines.map((item) => {
          if (item.id !== id) return item
          const next = { ...item, ...body }
          if ('cfg_override_json' in (body ?? {})) next.cfg_override = body.cfg_override_json
          return next
        })
        return Response.json({ id })
      }
      if (url.includes('/lines/l1/takes') || url.includes('/lines/l2/takes')) return Response.json(takes)
      if (url.endsWith('/generation/status')) return Response.json(null)
      if (url.endsWith('/settings')) return Response.json({ language: 'ja', color_mode: 'system', generation_location: location })
      return Response.json({ id: 'x', job_ids: ['j'], skipped_line_ids: [], changed: 1 })
    }))
  })
  afterEach(() => vi.unstubAllGlobals())
  const open = async () => {
    render(<I18nProvider locale="ja"><WorkScreen /></I18nProvider>)
    await waitFor(() => expect(document.querySelector('.lrow.focus[data-line-id]')).toBeTruthy())
    return screen.getAllByRole('row')
  }
  const sent = (method: string, part: string) => calls.filter((c) => c.method === method && c.url.includes(part))
  it('filters activity, follows a request and opens the matching line without changing undo history', async () => {
    const fetchWork = globalThis.fetch
    const params: URLSearchParams[] = []
    const item = { at: '2026-12-12T00:00:00.000Z', action: 'job', line_id: 'l2', target_id: 'job-7', origin: 'CLI',
      request_id: 'sample', result: 'failed', details: { count: 2, error: 'worker_crashed' } }
    vi.stubGlobal('fetch', async (input: string, init?: RequestInit) => {
      if (!input.includes('/projects/p1/activity?')) return fetchWork(input, init)
      const query = new URL(input, 'http://127.0.0.1').searchParams
      params.push(query)
      if (query.has('before')) return Response.json([])
      if (query.get('origin') === 'MCP') return Response.json({}, { status: 500 })
      if (query.has('request_id') || query.has('failed')) return Response.json([{ ...item, seq: 2 }])
      return Response.json(Array.from({ length: 51 }, (_, i) => ({ ...item, seq: 51 - i })))
    })
    await open()
    fireEvent.click(screen.getByText('操作履歴を開く…'))
    const dialog = within(await screen.findByRole('dialog', { name: '操作履歴' }))
    await dialog.findByText('1〜50 件目')
    fireEvent.click(dialog.getByText('古い操作を見る'))
    await dialog.findByText('該当する操作はありません')
    expect(params.at(-1)?.get('before')).toBe('2')
    fireEvent.change(dialog.getByLabelText('操作元'), { target: { value: 'MCP' } })
    await dialog.findByRole('alert')
    fireEvent.change(dialog.getByLabelText('操作元'), { target: { value: 'CLI' } })
    fireEvent.change(dialog.getByLabelText('期間'), { target: { value: '7' } })
    fireEvent.click(dialog.getByLabelText('失敗のみ'))
    await dialog.findByText('1〜1 件目')
    expect(params.at(-1)?.has('since')).toBe(true)
    expect(params.at(-1)?.get('failed')).toBe('true')
    expect(params.at(-1)?.get('origin')).toBe('CLI')
    fireEvent.click(dialog.getByText('同じ依頼の操作を見る'))
    await waitFor(() => expect(params.at(-1)?.get('request_id')).toBe('sample'))
    expect(params.at(-1)?.has('failed')).toBe(false)
    fireEvent.click(await dialog.findByText('セリフを表示する'))
    await waitFor(() => expect(document.querySelector('.lrow.focus')?.getAttribute('data-line-id')).toBe('l2'))
    expect(screen.queryByRole('dialog', { name: '操作履歴' })).toBeNull()
    expect(sent('POST', '/history/apply')).toHaveLength(0)
  })

  const historyButton = (direction: 'undo' | 'redo') => screen.getByRole<HTMLButtonElement>('button', {
    name: direction === 'undo' ? '元に戻す（Ctrl＋Z）' : 'やり直す（Ctrl＋Shift＋Z または Ctrl＋Y）',
  })
  const historyRequests = () => sent('POST', '/history/apply').map((request) => (request.body as { changes: HistoryChange[] }).changes)
  const historyClick = async (direction: 'undo' | 'redo') => {
    await waitFor(() => expect(historyButton(direction).disabled).toBe(false))
    fireEvent.click(historyButton(direction))
    await screen.findByText(new RegExp(direction === 'undo' ? '^元に戻しました：' : '^やり直しました：'))
  }

  it('lists the lines with their states', async () => {
    await open()
    expect(await screen.findByText('採用済み')).toBeTruthy()
    expect(screen.getByRole('img', { name: /作り直し.*読み上げ文が変わった/ }).title).toMatch(/テイクを作り直す.*読み上げ文が変わった/)
    expect(screen.getByText('生成しない', { selector: '.b' })).toBeTruthy()
    expect(document.querySelector('.band')?.textContent).toContain('表示 3 / 3')
  })

  it('turns off browser autofill on every text field (K-1)', async () => {
    await open()
    await waitFor(() => expect(document.querySelector('#f-refset')).toBeTruthy())
    const fields = [...document.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('input, textarea')]
      .filter((el) => !['checkbox', 'radio', 'file', 'range', 'hidden'].includes(el.type))
    expect(fields.length).toBeGreaterThan(5)
    expect(fields.filter((el) => el.getAttribute('autocomplete') !== 'off').map((el) => el.id || el.outerHTML.slice(0, 60))).toEqual([])
  })

  it('generates the focused line, then only the checked lines, using a free-form count', async () => {
    await open()
    const rows = screen.getAllByRole('row')
    const l2 = rows.find((r) => r.getAttribute('data-line-id') === 'l2')!
    const l3 = rows.find((r) => r.getAttribute('data-line-id') === 'l3')!
    fireEvent.change(screen.getByRole('combobox', { name: '1セリフあたり' }), { target: { value: '7' } })
    fireEvent.click(screen.getByRole('button', { name: '生成する（ID 1）' }))
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    fireEvent.click(within(l2).getByRole('checkbox'))
    fireEvent.click(within(l3).getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: '生成する（2 セリフ）' }))
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(2))
    expect(sent('POST', '/generation/jobs')[0].body).toMatchObject({ project_id: 'p1', line_ids: ['l1'], count: 7 })
    expect(sent('POST', '/generation/jobs')[1].body).toMatchObject({ line_ids: ['l2', 'l3'], count: 7 })
    expect(localStorage.getItem('work.take-count')).toBe('7')
  })

  it.each([
    ['focused', ['l1']],
    ['row', ['l1']],
    ['checked', ['l1', 'l2']],
    ['ungenerated', ['l1']],
    ['additional', ['l1']],
    ['same seed', ['l1']],
  ])('waits for the edited line to save before %s generation', async (route, ids) => {
    if (route === 'ungenerated') lines[0] = { ...lines[0], takes: 0 }
    if (route === 'same seed') takes = takes.map((item) => ({ ...item, location: 'colab', seed: 123 }))
    const rows = await open()
    const row = (id: string) => rows.find((r) => r.dataset.lineId === id)!
    if (route === 'checked') {
      fireEvent.click(within(row('l1')).getByRole('checkbox'))
      fireEvent.click(within(row('l2')).getByRole('checkbox'))
    }
    const button = route === 'row' ? within(row('l1')).getByRole('button', { name: '生成' })
      : route === 'checked' ? screen.getByRole('button', { name: '生成する（2 セリフ）' })
        : route === 'ungenerated' ? screen.getByRole('button', { name: '未生成をまとめて生成' })
          : route === 'additional' ? within(screen.getByRole<HTMLInputElement>('spinbutton', { name: 'このセリフにさらに生成' }).form!).getByRole('button', { name: '生成' })
            : route === 'same seed' ? (await screen.findAllByRole('menuitem', { name: '同じシードで作り直す' }))[0]
              : screen.getByRole('button', { name: '生成する（ID 1）' })
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    waitForLineSave = async () => { await gate; return undefined }
    fireEvent.change(await screen.findByLabelText('セリフ', { selector: 'textarea' }), { target: { value: '保存してから生成' } })
    fireEvent.click(button)
    try {
      expect(sent('POST', '/generation/jobs')).toHaveLength(0)
      await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
      fireEvent.click(button)
      expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    } finally {
      release()
    }
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')[0].body).toMatchObject({
      project_id: 'p1', line_ids: ids,
      ...(route === 'same seed' ? { location: 'colab', base_seed: 123, count: 1 } : { location: 'local' }),
    })
    expect(lines[0].text).toBe('保存してから生成')
  })

  it('blocks generation on an in-flight autosave failure and retries the same edit', async () => {
    await open()
    let rejectSave!: (response: Response) => void
    const gate = new Promise<Response>((resolve) => { rejectSave = resolve })
    waitForLineSave = () => gate
    const field = await screen.findByLabelText<HTMLTextAreaElement>('セリフ', { selector: 'textarea' })
    fireEvent.change(field, { target: { value: '残す入力' } })
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1), { timeout: 2000 })
    const generate = () => fireEvent.click(screen.getByRole('button', { name: '生成する（ID 1）' }))
    generate()
    await act(async () => rejectSave(Response.json({}, { status: 500 })))
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    expect(field.value).toBe('残す入力')
    waitForLineSave = undefined
    generate()
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('PATCH', '/lines/l1').map((request) => request.body)).toEqual([{ text: '残す入力' }, { text: '残す入力' }])
  })

  it('retains newer input when saving fails after focus moves to another line', async () => {
    const rows = await open()
    const row = (id: string) => rows.find((r) => r.dataset.lineId === id)!
    const field = await screen.findByLabelText<HTMLTextAreaElement>('セリフ', { selector: 'textarea' })
    let fail!: (response: Response) => void
    const gate = new Promise<Response>((resolve) => { fail = resolve })
    waitForLineSave = () => gate
    fireEvent.change(field, { target: { value: '保存中の入力' } })
    fireEvent.click(screen.getByRole('button', { name: '生成する（ID 1）' }))
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    fireEvent.change(field, { target: { value: 'さらに新しい入力' } })
    fireEvent.click(row('l2'))
    await act(async () => fail(Response.json({}, { status: 500 })))
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    expect(field.value).toBe('ねえ')
    fireEvent.click(row('l1'))
    await waitFor(() => expect(field.value).toBe('さらに新しい入力'))
    waitForLineSave = undefined
    fireEvent.click(screen.getByRole('button', { name: '生成する（ID 1）' }))
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('PATCH', '/lines/l1').map(({ body }) => body)).toEqual([{ text: '保存中の入力' }, { text: 'さらに新しい入力' }])
    expect(sent('PATCH', '/lines/l2')).toHaveLength(0)
  })

  it('does not send the pending generation after switching projects', async () => {
    projectList.push({ ...projectList[0], id: 'p2', name: '別のプロジェクト' })
    await open()
    const field = await screen.findByLabelText('セリフ', { selector: 'textarea' })
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    waitForLineSave = async () => { await gate; return undefined }
    fireEvent.change(field, { target: { value: 'プロジェクト1の入力' } })
    fireEvent.click(screen.getByRole('button', { name: '生成する（ID 1）' }))
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    fireEvent.click(screen.getByRole('menuitemradio', { name: '別のプロジェクト' }))
    await screen.findByRole('button', { name: 'プロジェクトを切り替える：別のプロジェクト' })
    await act(async () => release())
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    expect(lines[0].text).toBe('プロジェクト1の入力')
  })

  it('validates the take count and confirms requests over 50', async () => {
    await open()
    const count = screen.getByRole('combobox', { name: '1セリフあたり' })
    for (const bad of ['0', '201']) {
      fireEvent.change(count, { target: { value: bad } })
      expect(screen.getByText('1〜200 の整数を入力してください')).toBeTruthy()
      expect((screen.getByRole('button', { name: '生成する（ID 1）' }) as HTMLButtonElement).disabled).toBe(true)
    }
    fireEvent.change(count, { target: { value: '51' } })
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    waitForLineSave = async () => { await gate; return undefined }
    fireEvent.change(await screen.findByLabelText('セリフ', { selector: 'textarea' }), { target: { value: '件数確認後に保存' } })
    fireEvent.click(screen.getByRole('button', { name: '生成する（ID 1）' }))
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    const dialog = await screen.findByRole('dialog', { name: '生成するテイク数を確認' })
    fireEvent.click(within(dialog).getByRole('button', { name: '生成する' }))
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    await act(async () => release())
    await waitFor(() => expect(sent('POST', '/generation/jobs')[0].body).toMatchObject({ count: 51, confirm_over_limit: true }))
  })

  it('opens count presets only with ▾ and allows stepping while they are visible', async () => {
    await open()
    const count = screen.getByRole<HTMLInputElement>('combobox', { name: '1セリフあたり' })
    fireEvent.click(count)
    expect(count.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(screen.getByRole('button', { name: 'テイク数の選択肢を表示' }))
    const list = screen.getByRole('listbox', { name: '1セリフあたり' })
    expect(within(list).getAllByRole('option').map((item) => item.textContent)).toEqual(['1', '5', '10', '20'])
    fireEvent.click(screen.getByRole('button', { name: 'テイク数を1つ増やす' }))
    expect(count.value).toBe('6')
    expect(count.getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(within(list).getByRole('option', { name: '10' }))
    expect(count.value).toBe('10')
    expect(count.getAttribute('aria-expanded')).toBe('false')
    const foot = document.querySelector('.listfoot')
    const childrenBefore = foot?.children.length
    fireEvent.change(count, { target: { value: '' } })
    expect(count.getAttribute('aria-invalid')).toBe('true')
    const warning = screen.getByText('1〜200 の整数を入力してください')
    expect(warning.className).toBe('count-error')
    expect(warning.parentElement?.className).toBe('take-count-field')
    expect(foot?.children.length).toBe(childrenBefore)
  })

  it('switches the place and LoRA from the menu without starting, then asks once before Colab (D-46, Q-10b)', async () => {
    consented = false
    localStorage.removeItem('work.no-lora')
    await open()
    expect(screen.getByText('この PC で生成').closest('[role="menuitemradio"]')?.getAttribute('aria-checked')).toBe('true')
    const l1 = (await screen.findAllByRole('row')).find((r) => r.getAttribute('data-line-id') === 'l1')!
    fireEvent.click(within(l1).getByRole('checkbox'))
    fireEvent.click(screen.getByText('Google Colab で生成'))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Colab で生成する（1 セリフ）' })).toBeTruthy())
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    expect(screen.getByText('Google Colab で生成').closest('[role="menuitemradio"]')?.getAttribute('aria-checked')).toBe('true')
    const noLora = screen.getByText('LoRA なしで生成').closest('[role="menuitemcheckbox"]')!
    expect(noLora.getAttribute('aria-checked')).toBe('false')
    fireEvent.click(noLora)
    expect(screen.getByRole('button', { name: 'Colab で生成する（1 セリフ・LoRA なし）' })).toBeTruthy()
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    fireEvent.click(screen.getByRole('button', { name: 'Colab で生成する（1 セリフ・LoRA なし）' }))
    expect(await screen.findByText('Google Colab で生成します')).toBeTruthy()
    expect(screen.getByText(/参照音声が Google の Colab に送られます/)).toBeTruthy()
    expect(await screen.findByText('今の Colab の残り：12.5 ユニット')).toBeTruthy()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    waitForLineSave = async () => { await gate; return undefined }
    fireEvent.change(await screen.findByLabelText('セリフ', { selector: 'textarea' }), { target: { value: '同意後の依頼に反映' } })
    location = 'local' // A change to the server default must not override the displayed choice.
    fireEvent.click(screen.getByRole('button', { name: '了解して生成する' }))
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')).toHaveLength(1)
    await act(async () => release())
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(2))
    expect(sent('PATCH', '/settings').map((request) => request.body)).toEqual([
      { generation_location: 'colab' }, { colab_consented: true },
    ])
    expect(sent('POST', '/generation/jobs')[1].body).toMatchObject({ line_ids: ['l1'], location: 'colab', no_lora: true })
    expect(lines[0].text).toBe('同意後の依頼に反映')
    // The LoRA switch stays on until it is turned off.
    expect(localStorage.getItem('work.no-lora')).toBe('1')
    expect(screen.getByRole('button', { name: 'Colab で生成する（1 セリフ・LoRA なし）' })).toBeTruthy()
    localStorage.removeItem('work.no-lora')
  })

  it('checks every line between the last clicked one and a Shift-clicked one (Q-10b)', async () => {
    await open()
    const rows = (await screen.findAllByRole('row')).filter((r) => r.getAttribute('data-line-id'))
    const box = (id: string) => within(rows.find((r) => r.getAttribute('data-line-id') === id)!).getByRole('checkbox') as HTMLInputElement
    fireEvent.click(box('l1'))
    fireEvent.click(box('l3'), { shiftKey: true })
    expect([box('l1').checked, box('l2').checked, box('l3').checked]).toEqual([true, true, true])
    fireEvent.click(box('l2'))
    fireEvent.click(box('l1'), { shiftKey: true })
    expect([box('l1').checked, box('l2').checked, box('l3').checked]).toEqual([false, false, true])
  })

  it('keeps the take count between visits', async () => {
    localStorage.setItem('work.take-count', '20')
    await open()
    expect(screen.getByRole<HTMLInputElement>('combobox', { name: '1セリフあたり' }).value).toBe('20')
  })

  it('moves focus and scrolls virtualized lines with arrow keys', async () => {
    lines = Array.from({ length: 24 }, (_, index) => line({ id: 'l' + (index + 1), source_id: String(index + 1), order: index + 1 }))
    await open()
    const list = document.querySelector('.lrows')!
    Object.defineProperty(list, 'clientHeight', { value: 140 })
    Object.defineProperty(list.querySelector('.lhead'), 'offsetHeight', { value: 32 })
    const row = (n: number) => list.querySelector<HTMLElement>('[data-line-id="l' + n + '"]')!
    fireEvent.click(row(1))
    fireEvent.keyDown(within(row(1)).getByRole('checkbox'), { key: 'ArrowDown' })
    expect(document.activeElement).toBe(row(1))
    for (let n = 1; n <= 15; n++) {
      fireEvent.keyDown(row(n), { key: 'ArrowDown' })
      expect(document.activeElement).toBe(row(n + 1))
    }
    expect(list.scrollTop).toBeGreaterThan(0)
    expect(list.querySelector('[data-line-id="l1"]')).toBeNull()
    expect(screen.getByRole('button', { name: '生成する（ID 16）' })).toBeTruthy()
  })

  it('removes from either entry point and restores through the notification', async () => {
    await open()
    const row = () => document.querySelector<HTMLElement>('[data-line-id="l2"]')
    fireEvent.click(within(row()!).getByRole('button', { name: '一覧から外す' }))
    const undo = await screen.findByRole('button', { name: '元に戻す' })
    expect(row()).toBeNull()
    fireEvent.click(undo)
    await waitFor(() => expect(row()).toBeTruthy())
    expect(historyRequests()).toEqual([[{ target: 'line', id: 'l2', expect: { removed: true }, set: { removed: false } }]])
    fireEvent.click(await screen.findByRole('button', { name: 'やり直す' }))
    await waitFor(() => expect(row()).toBeNull())
    await historyClick('undo')
    await waitFor(() => expect(row()).toBeTruthy())
    fireEvent.click(row()!)
    fireEvent.click(await screen.findByRole('button', { name: 'このセリフを一覧から外す' }))
    await waitFor(() => expect(row()).toBeNull())
    expect(sent('DELETE', '/lines/l2')).toHaveLength(2)
    expect(screen.getByRole('button', { name: '元に戻す' })).toBeTruthy()
  })

  it('keeps the warning visible while hovered or focused and expires after ten unheld seconds', async () => {
    await open()
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'performance'] })
    try {
      await act(async () => {
        const row = document.querySelector<HTMLElement>('[data-line-id="l2"]')!
        fireEvent.click(within(row).getByRole('button', { name: '一覧から外す' }))
      })
      const undo = screen.getByRole('button', { name: '元に戻す' })
      const toast = undo.closest<HTMLElement>('.toast.undo-warning')!
      expect(toast.querySelector('.warning-icon')).toBeTruthy()
      act(() => vi.advanceTimersByTime(1000))
      fireEvent.mouseEnter(toast)
      act(() => vi.advanceTimersByTime(11_000))
      expect(toast.isConnected).toBe(true)
      act(() => undo.focus())
      fireEvent.mouseLeave(toast)
      act(() => vi.advanceTimersByTime(11_000))
      expect(toast.isConnected).toBe(true)
      act(() => undo.blur())
      act(() => vi.advanceTimersByTime(8999))
      expect(toast.isConnected).toBe(true)
      act(() => vi.advanceTimersByTime(1))
      expect(toast.isConnected).toBe(false)
    } finally {
      vi.useRealTimers()
    }
  })

  it('labels playback with its source and plays the latest take without adoption', async () => {
    const play = vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
    const load = vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(() => {})
    try {
      await open()
      expect(screen.getByRole('button', { name: '採用のテイク t001 を再生' }).title).toBe('採用のテイク t001 を再生')
      expect((screen.getByRole('button', { name: '再生できるテイクがありません' }) as HTMLButtonElement).disabled).toBe(true)
      await act(async () => { fireEvent.click(screen.getByRole('button', { name: '最新のテイク t002 を再生' })) })
      expect(play).toHaveBeenCalledOnce()
      expect((play.mock.contexts[0] as HTMLMediaElement).src).toContain('/api/v1/takes/t2/audio')
    } finally {
      play.mockRestore()
      load.mockRestore()
    }
  })

  describe('take auto-next after moving to another line', () => {
    let audio: HTMLMediaElement
    let paused: boolean
    let ended: boolean
    let started: string[]
    let heldLineTakes: Promise<Take[]> | undefined
    const autoNext = () => screen.getByRole<HTMLInputElement>('checkbox', { name: '次のテイクを自動で再生' })
    const takeList = () => screen.getByRole('list', { name: 'テイク' })
    const playButton = (n: string) => within(takeList()).getByRole('button', { name: new RegExp(`^(再生|一時停止) ${n}$`) })
    const finish = () => {
      paused = true
      ended = true
      fireEvent(audio, new Event('pause'))
      fireEvent.ended(audio)
    }

    beforeEach(() => {
      started = []
      paused = true
      ended = false
      heldLineTakes = undefined
      lines[1] = { ...lines[1], adopted_take_id: 'b4', playback: { id: 'b4', take_no: 4, kind: 'adopted', rejected: false } }
      lines[2] = { ...lines[2], adopted_take_id: 'c1', playback: { id: 'c1', take_no: 1, kind: 'adopted', rejected: false } }
      const bTakes = [
        take({ id: 'b1', take_no: 1, rating: 3 }),
        take({ id: 'b2', take_no: 2, rating: 2 }),
        take({ id: 'b3', take_no: 3, rating: 4, rejected: true }),
        take({ id: 'b4', take_no: 4, rating: 4, adopted: true }),
      ]
      const fetchMock = vi.mocked(fetch)
      const fallback = fetchMock.getMockImplementation()!
      fetchMock.mockImplementation(async (url, init) => {
        if (String(url).endsWith('/lines/l1/takes') && heldLineTakes) return Response.json(await heldLineTakes)
        if (String(url).endsWith('/lines/l2/takes')) return Response.json(bTakes)
        if (/\/lines\/[^/]+\/takes$/.test(String(url)) && !String(url).endsWith('/lines/l1/takes')) return Response.json([])
        return fallback(url, init)
      })
      vi.spyOn(HTMLMediaElement.prototype, 'paused', 'get').mockImplementation(() => paused)
      vi.spyOn(HTMLMediaElement.prototype, 'ended', 'get').mockImplementation(() => ended)
      vi.spyOn(HTMLMediaElement.prototype, 'readyState', 'get').mockReturnValue(1)
      vi.spyOn(HTMLMediaElement.prototype, 'duration', 'get').mockReturnValue(4)
      vi.spyOn(HTMLMediaElement.prototype, 'load').mockImplementation(function (this: HTMLMediaElement) {
        paused = true
        ended = false
        this.currentTime = 0
        started.push(this.src.split('/').at(-2)!)
      })
      vi.spyOn(HTMLMediaElement.prototype, 'play').mockImplementation(function (this: HTMLMediaElement) {
        audio = this
        if (ended) this.currentTime = 0
        ended = false
        paused = false
        this.dispatchEvent(new Event('play'))
        return Promise.resolve()
      })
      vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(function (this: HTMLMediaElement) {
        paused = true
        this.dispatchEvent(new Event('pause'))
      })
    })
    afterEach(() => vi.restoreAllMocks())

    const playA = async () => {
      await open()
      await within(takeList()).findByRole('button', { name: '再生 t002' })
      fireEvent.click(autoNext())
      fireEvent.click(playButton('t002'))
      expect(started).toEqual(['t2'])
    }

    it('starts at the first displayed take on ordinary selection and ignores an old take list', async () => {
      await playA()
      let release!: (rows: Take[]) => void
      heldLineTakes = new Promise((resolve) => { release = resolve })
      fireEvent.click(screen.getByText('ねえ'))
      await within(takeList()).findByRole('button', { name: '再生 t004' })
      finish()
      expect(started).toEqual(['t2'])
      fireEvent.click(screen.getByText('おはよう', { selector: '.lrow *' }))
      expect(vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith('/lines/l1/takes'))).toHaveLength(2)
      fireEvent.click(screen.getByText('ねえ'))
      const first = await within(takeList()).findByRole('button', { name: '再生 t004' })
      expect(within(takeList()).getAllByRole('button', { name: /^再生 t/ })[0]).toBe(first)
      expect(autoNext().checked).toBe(true)
      fireEvent.click(first)
      await act(async () => { release([take({ id: 'obsolete', take_no: 99 })]) })
      expect(within(takeList()).queryByRole('button', { name: '再生 t099' })).toBeNull()
      finish()
      expect(started).toEqual(['t2', 'b4', 'b3'])
      fireEvent.ended(audio)
      expect(started).toEqual(['t2', 'b4', 'b3'])
    })

    it.each(['button', 'Space', 'waveform'])('attaches the displayed queue when the %s uses a take started by the line list', async (entry) => {
      await playA()
      fireEvent.click(screen.getByRole('button', { name: '採用のテイク t004 を再生' }))
      const first = await within(takeList()).findByRole('button', { name: '一時停止 t004' })
      expect(autoNext().checked).toBe(true)
      fireEvent.click(screen.getByRole('checkbox', { name: '✕も表示' }))
      expect(started).toEqual(['t2', 'b4'])
      audio.currentTime = 1
      if (entry === 'waveform') {
        const waveform = first.closest('li')!.querySelector<HTMLElement>('.take-waveform')!
        vi.spyOn(waveform, 'getBoundingClientRect').mockReturnValue({ left: 0, width: 100 } as DOMRect)
        fireEvent.click(waveform, { clientX: 50 })
        expect(audio.currentTime).toBe(2)
      } else {
        const press = () => entry === 'Space' ? fireEvent.keyDown(takeList(), { key: ' ' }) : fireEvent.click(first)
        press()
        expect(paused).toBe(true)
        press()
        expect(paused).toBe(false)
        expect(audio.currentTime).toBe(1)
      }
      fireEvent.change(screen.getByRole('combobox', { name: '評価で絞り込む' }), { target: { value: 'min3' } })
      expect(started).toEqual(['t2', 'b4'])
      finish()
      expect(started).toEqual(['t2', 'b4', 'b1'])
      finish()
      expect(started).toEqual(['t2', 'b4', 'b1'])
    })

    it('replays a finished single take started by dock navigation and honors auto-next off', async () => {
      await playA()
      fireEvent.click(screen.getByRole('button', { name: /次のセリフ/ }))
      await within(takeList()).findByRole('button', { name: '一時停止 t004' })
      finish()
      expect(started).toEqual(['t2', 'b4'])
      audio.currentTime = 4
      fireEvent.click(playButton('t004'))
      expect(audio.currentTime).toBe(0)
      expect(paused).toBe(false)
      fireEvent.click(autoNext())
      finish()
      expect(started.at(-1)).toBe('b4')
      fireEvent.click(autoNext())
      fireEvent.click(playButton('t004'))
      finish()
      expect(started.at(-1)).toBe('b3')
    })

    const dock = () => within(screen.getByRole('group', { name: '試聴' }))
    const dockMain = (name: '台本を通して聞く' | '一時停止する' | '続きから聞く' | 'もう一度聞く') =>
      dock().getByRole<HTMLButtonElement>('button', { name })
    const dockStatus = () => dock().getByRole('status')
    const dockMenuItem = (name: string | RegExp) => dock().getByRole<HTMLButtonElement>('menuitem', { name })
    const expectPlaybackMenu = () => {
      expect(dock().getAllByRole('menuitem')).toEqual([
        dockMenuItem('台本をここから聞き直す'),
        dockMenuItem(/表示中の採用済み/),
      ])
    }
    const row = (id: string) => document.querySelector<HTMLElement>(`[data-line-id="${id}"]`)!
    const checkBox = (n: number) => screen.getByRole<HTMLInputElement>('checkbox', { name: `選択 ${n}` })
    const through = () => dockMain('台本を通して聞く')
    const check = (n: number) => fireEvent.click(checkBox(n))
    const addFourthLine = () => {
      lines.push(line({
        id: 'l4', source_id: '4', order: 40, speaker: 'あかり', text: 'またね',
        adopted_take_id: 'd1', adopted_take_no: 1, duration: 2.5,
        playback: { id: 'd1', take_no: 1, kind: 'adopted', rejected: false },
      }))
    }

    it('plays unadopted row previews, skipping empty lines even at the starting position', async () => {
      lines[0] = { ...lines[0], adopted_take_id: null, playback: { id: 't2', take_no: 2, kind: 'best', rejected: false } }
      lines[1] = { ...lines[1], adopted_take_id: null, playback: null }
      lines[2] = { ...lines[2], adopted_take_id: null, playback: { id: 'c1', take_no: 1, kind: 'latest', rejected: false } }
      await open()
      fireEvent.click(through())
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['t2', 'c1'])
      fireEvent.click(screen.getByText('ねえ'))
      await act(async () => { fireEvent.click(through()) })
      finish()
      expect(started).toEqual(['t2', 'c1', 'c1'])
      expect(sent('POST', '/adopt')).toHaveLength(0)
      expect(historyRequests()).toHaveLength(0)
    })

    it('starts at focus inside checked lines or falls back to the first checked line when focus is outside', async () => {
      addFourthLine()
      await open()
      fireEvent.click(row('l2'))
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'c1', 'd1'])
      // Check lines 1, 2, 4 (leaving 3 unchecked); move blue focus to 2 inside the checks.
      check(4)
      check(2)
      check(1)
      fireEvent.click(row('l2'))
      expect(dockStatus().textContent).toBe('チェック済み · ID 2 から 2 件')
      expect(through().title).toBe('チェック済み · ID 2 から 2 件')
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'c1', 'd1', 'b4', 'd1'])
      expect([checkBox(1).checked, checkBox(2).checked, checkBox(3).checked, checkBox(4).checked]).toEqual([true, true, false, true])
      // Blue focus on unchecked line 3 falls back to the first checked line in display order without playing 3.
      fireEvent.click(row('l3'))
      expect(dockStatus().textContent).toBe('チェック済み · ID 1 から 3 件')
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'c1', 'd1', 'b4', 'd1', 't1', 'b4', 'd1'])
      // Unchecking 4 and 2 while focus stays on 4 leaves only line 1 checked, so playback starts at line 1.
      check(4)
      check(2)
      await act(async () => { fireEvent.click(through()) })
      finish()
      expect(started).toEqual(['b4', 'c1', 'd1', 'b4', 'd1', 't1', 'b4', 'd1', 't1'])
    })

    it('uses the top of the sorted list when focus is filtered out and never plays hidden checks', async () => {
      lines[0].generate = false
      lines[1].duration = 1
      lines[2].generate = true
      lines[2].duration = 2
      await open()
      check(1)
      fireEvent.change(screen.getByRole('combobox', { name: '状態' }), { target: { value: 'hide_skip' } })
      fireEvent.change(screen.getByRole('combobox', { name: '並べ替え' }), { target: { value: 'duration' } })
      expect(through().disabled).toBe(true)
      fireEvent.click(screen.getByRole('checkbox', { name: '選択' }))
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['c1', 'b4'])
    })

    it('excludes hidden and ungenerated lines from checked focus onward in sorted order without wrapping', async () => {
      addFourthLine()
      lines[0].generate = false
      lines[1].duration = 1
      lines[2] = { ...lines[2], generate: true, duration: 2, adopted_take_id: null, playback: null }
      lines[3].duration = 3
      await open()
      check(1)
      check(2)
      check(3)
      check(4)
      fireEvent.change(screen.getByRole('combobox', { name: '状態' }), { target: { value: 'hide_skip' } })
      fireEvent.change(screen.getByRole('combobox', { name: '並べ替え' }), { target: { value: 'duration' } })
      // Visible display order is l4 (3s) -> l3 (2s, ungenerated) -> l2 (1s); l1 is hidden.
      fireEvent.click(row('l3'))
      expect(dockStatus().textContent).toBe('チェック済み · ID 2 から 1 件')
      await act(async () => { fireEvent.click(through()) })
      finish()
      expect(started).toEqual(['b4'])
      // Starting at l4 skips ungenerated l3 and hidden l1, playing l4 -> l2 in sorted display order.
      fireEvent.click(row('l4'))
      expect(dockStatus().textContent).toBe('チェック済み · ID 4 から 2 件')
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'd1', 'b4'])
      // When nothing playable remains from the focused checked line onward, start is disabled without falling back to l4.
      check(2)
      await act(async () => { fireEvent.click(row('l3')) })
      expect(through().disabled).toBe(true)
      expect(dockMenuItem('台本をここから聞き直す').disabled).toBe(true)
      expect(dockStatus().textContent).toBe('再生範囲に音声がありません')
    })

    it('cycles the main dock button through play, pause, resume and replay without reloading on resume', async () => {
      addFourthLine()
      await open()
      check(1)
      check(2)
      check(4)
      fireEvent.click(row('l2'))
      const main = dockMain('台本を通して聞く')
      expectPlaybackMenu()
      expect(main.getAttribute('aria-describedby')).toBe(dockStatus().id)
      expect(dockStatus().textContent).toBe('チェック済み · ID 2 から 2 件')
      expect(main.title).toBe('チェック済み · ID 2 から 2 件')
      main.focus()

      await act(async () => { fireEvent.click(main) })
      expect(started).toEqual(['b4'])
      expect(dockMain('一時停止する')).toBe(main)
      expectPlaybackMenu()
      expect(document.activeElement).toBe(main)
      expect(dockStatus().textContent).toBe('連続再生 · 再生中　ID 2 うき t004')
      const slider = dock().getByRole<HTMLInputElement>('slider', { name: '再生位置（秒）' })
      fireEvent.loadedMetadata(audio)
      expect(slider.disabled).toBe(false)

      // Pause and resume keep the playback position without reloading the take.
      audio.currentTime = 1.5
      fireEvent(audio, new Event('timeupdate'))
      fireEvent.click(main)
      expect(paused).toBe(true)
      expect(dockMain('続きから聞く')).toBe(main)
      expectPlaybackMenu()
      expect(document.activeElement).toBe(main)
      expect(dockStatus().textContent).toBe('連続再生 · 一時停止中　ID 2 うき t004')
      // Seeking while paused updates only the resume position without clearing paused state.
      fireEvent.keyDown(slider, { key: 'ArrowRight' })
      expect(audio.currentTime).toBe(2.5)
      expect(paused).toBe(true)
      expect(dockMain('続きから聞く')).toBe(main)
      fireEvent.click(main)
      expect(paused).toBe(false)
      expect(audio.currentTime).toBe(2.5)
      expect(started).toEqual(['b4'])
      expect(dockMain('一時停止する')).toBe(main)

      // Space on the dock waveform stays in sync with the main button.
      fireEvent.keyDown(slider, { key: ' ' })
      expect(paused).toBe(true)
      expect(dockMain('続きから聞く')).toBe(main)
      fireEvent.keyDown(slider, { key: ' ' })
      expect(paused).toBe(false)
      expect(dockMain('一時停止する')).toBe(main)

      // Auto-advancing moves focus to l4; pausing and resuming there continues l4, then natural end offers replay of 2 -> 4.
      await act(async () => { finish() })
      expect(started).toEqual(['b4', 'd1'])
      expect(document.querySelector('.lrow.focus')?.getAttribute('data-line-id')).toBe('l4')
      audio.currentTime = 2.2
      fireEvent.click(main)
      expect(paused).toBe(true)
      expect(dockMain('続きから聞く')).toBe(main)
      expect(dockStatus().textContent).toBe('連続再生 · 一時停止中　ID 4 あかり t001')
      fireEvent.click(main)
      expect(paused).toBe(false)
      expect(audio.currentTime).toBe(2.2)
      expect(started).toEqual(['b4', 'd1'])

      finish()
      expect(dockMain('もう一度聞く')).toBe(main)
      expectPlaybackMenu()
      expect(dock().queryByRole('slider', { name: '再生位置（秒）' })).toBeNull()
      expect(dockStatus().textContent).toBe('チェック済み · ID 2 から 2 件')
      expect(main.title).toBe('チェック済み · ID 2 から 2 件')

      await act(async () => { fireEvent.click(main) })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'd1', 'b4', 'd1'])
      // An explicit click on the last, already outlined line overrides replay.
      fireEvent.click(row('l4'))
      expect(through().title).toBe('チェック済み · ID 4 から 1 件')
      await act(async () => { fireEvent.click(through()) })
      finish()
      expect(started.slice(4)).toEqual(['d1'])
    })

    it('finishes the running script but uses changed checks for the next run, and stops on project switch', async () => {
      projectList.push({ ...projectList[0], id: 'p2', name: '別のプロジェクト' })
      await open()
      check(1)
      check(2)
      await act(async () => { fireEvent.click(through()) })
      check(2)
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['t1', 'b4'])
      expect(through().title).toBe('チェック済み · ID 1 から 1 件')
      await act(async () => { fireEvent.click(through()) })
      expect(started.at(-1)).toBe('t1')
      await act(async () => { fireEvent.click(screen.getByRole('menuitemradio', { name: '別のプロジェクト' })) })
      expect(paused).toBe(true)
      expect(through()).toBeTruthy()
      expect(dock().queryByRole('slider', { name: '再生位置（秒）' })).toBeNull()
    })

    it('keeps the running queue during playback and switches back to a new run when selection changes while paused or ended', async () => {
      addFourthLine()
      await open()
      check(1)
      check(2)
      check(4)
      fireEvent.click(row('l2'))

      // Clicking another line while playing does not stop or rebuild the running sequence.
      await act(async () => { fireEvent.click(through()) })
      fireEvent.click(row('l1'))
      expect(paused).toBe(false)
      expect(started).toEqual(['b4'])
      expect(dockMain('一時停止する')).toBeTruthy()
      await act(async () => { finish() })
      expect(started).toEqual(['b4', 'd1'])
      finish()
      expect(dockMain('もう一度聞く')).toBeTruthy()

      // Moving blue focus while paused clears pause without auto-playing; one click starts from the newly focused line.
      fireEvent.click(row('l2'))
      await act(async () => { fireEvent.click(through()) })
      audio.currentTime = 1.5
      fireEvent.click(dockMain('一時停止する'))
      expect(dockMain('続きから聞く')).toBeTruthy()
      fireEvent.click(row('l1'))
      expect(paused).toBe(true)
      expect(started).toEqual(['b4', 'd1', 'b4'])
      expect(dock().queryByRole('slider', { name: '再生位置（秒）' })).toBeNull()
      expect(dockStatus().textContent).toBe('チェック済み · ID 1 から 3 件')
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'd1', 'b4', 't1', 'b4', 'd1'])

      // Toggling a checkbox while paused resets to a fresh run for the updated checks.
      fireEvent.click(row('l1'))
      await act(async () => { fireEvent.click(through()) })
      fireEvent.click(dockMain('一時停止する'))
      check(4)
      expect(paused).toBe(true)
      expect(dockStatus().textContent).toBe('チェック済み · ID 1 から 2 件')
      await act(async () => { fireEvent.click(through()) })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'd1', 'b4', 't1', 'b4', 'd1', 't1', 't1', 'b4'])

      // Changing focus after natural end clears replay, and changing filters while paused resets to a fresh run.
      expect(dockMain('もう一度聞く')).toBeTruthy()
      fireEvent.click(row('l1'))
      expect(dockMain('台本を通して聞く')).toBeTruthy()
      await act(async () => { fireEvent.click(through()) })
      fireEvent.click(dockMain('一時停止する'))
      fireEvent.change(screen.getByRole('combobox', { name: '状態' }), { target: { value: 'hide_skip' } })
      expect(dockMain('台本を通して聞く')).toBeTruthy()
    })

    it('separates single preview from script playback, supports menu restart, and handles empty range or errors', async () => {
      addFourthLine()
      lines[2] = { ...lines[2], adopted_take_id: null, playback: null }
      await open()
      check(1)
      check(2)
      check(4)
      fireEvent.click(row('l2'))

      // Single preview via row ▶ pauses and resumes only that line and returns to script start after natural end.
      await act(async () => { fireEvent.click(within(row('l2')).getByRole('button', { name: '採用のテイク t004 を再生' })) })
      expect(started).toEqual(['b4'])
      expect(dockMain('一時停止する')).toBeTruthy()
      expect(dockStatus().textContent).toBe('単独試聴 · 再生中　ID 2 うき t004')
      audio.currentTime = 1.2
      fireEvent.click(dockMain('一時停止する'))
      expect(dockMain('続きから聞く')).toBeTruthy()
      expect(dockStatus().textContent).toBe('単独試聴 · 一時停止中　ID 2 うき t004')
      fireEvent.click(dockMain('続きから聞く'))
      expect(audio.currentTime).toBe(1.2)
      expect(started).toEqual(['b4'])
      finish()
      expect(started).toEqual(['b4'])
      expect(dockMain('台本を通して聞く').title).toBe('チェック済み · ID 2 から 2 件')
      expect(dockStatus().textContent).toBe('チェック済み · ID 2 から 2 件')

      // Switching from paused single preview via "▾ -> 台本をここから聞き直す" starts 2 -> 4 from the beginning.
      await act(async () => { fireEvent.click(within(row('l2')).getByRole('button', { name: '採用のテイク t004 を再生' })) })
      audio.currentTime = 1.8
      fireEvent.click(dockMain('一時停止する'))
      await act(async () => { fireEvent.click(dockMenuItem('台本をここから聞き直す')) })
      expect(audio.currentTime).toBe(0)
      expect(dockStatus().textContent).toBe('連続再生 · 再生中　ID 2 うき t004')
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['b4', 'b4', 'b4', 'd1'])
      expect(dockMain('もう一度聞く').title).toBe('チェック済み · ID 2 から 2 件')
      expect(dockStatus().textContent).toBe('チェック済み · ID 2 から 2 件')

      // Restarting a paused replay keeps the checks and starts at the outlined line.
      await act(async () => { fireEvent.click(dockMain('もう一度聞く')) })
      audio.currentTime = 1.5
      fireEvent.click(dockMain('一時停止する'))
      expect(paused).toBe(true)
      await act(async () => { fireEvent.click(dockMenuItem('台本をここから聞き直す')) })
      expect(paused).toBe(false)
      expect(document.querySelector('.lrow.focus')?.getAttribute('data-line-id')).toBe('l2')
      expect([checkBox(1).checked, checkBox(2).checked, checkBox(4).checked]).toEqual([true, true, true])
      expect(audio.currentTime).toBe(0)

      // Playback error clears state, reports the error, and lets the user start again.
      fireEvent(audio, new Event('error'))
      expect(dockStatus().textContent).toBe('再生できませんでした。もう一度お試しください。 チェック済み · ID 2 から 2 件')
      expect(through().disabled).toBe(false)
      await act(async () => { fireEvent.click(through()) })
      expect(dockMain('一時停止する')).toBeTruthy()
      await act(async () => { finish() })
      finish()

      // Even when the script range is empty, a single preview can still be paused and resumed.
      check(1)
      check(2)
      check(4)
      check(3)
      expect(through().disabled).toBe(true)
      expect(dockMenuItem('台本をここから聞き直す').disabled).toBe(true)
      await act(async () => { fireEvent.click(within(row('l1')).getByRole('button', { name: '採用のテイク t001 を再生' })) })
      expect(dockMain('一時停止する').disabled).toBe(false)
      fireEvent.click(dockMain('一時停止する'))
      expect(dockMain('続きから聞く').disabled).toBe(false)
      fireEvent.click(dockMain('続きから聞く'))
      expect(paused).toBe(false)
      finish()
      expect(through().disabled).toBe(true)
    })

    it('does not fall back to unchecked lines and keeps adopted-only playback available', async () => {
      lines[1] = { ...lines[1], adopted_take_id: null, playback: null }
      await open()
      check(2)
      expect(through().disabled).toBe(true)
      await act(async () => { fireEvent.click(dockMenuItem(/表示中の採用済み/)) })
      expect(dockMain('一時停止する')).toBeTruthy()
      expect(dockStatus().textContent).toBe('採用済みのみ · 再生中　ID 1 あかり t001')
      fireEvent.click(dockMain('一時停止する'))
      expect(dockMain('続きから聞く')).toBeTruthy()
      expect(dockStatus().textContent).toBe('採用済みのみ · 一時停止中　ID 1 あかり t001')
      fireEvent.click(dockMain('続きから聞く'))
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['t1', 'c1'])
      expect(dockMain('もう一度聞く')).toBeTruthy()
      expect(dockStatus().textContent).toBe('採用済み · ID 1 から 2 件')
      await act(async () => { fireEvent.click(dockMain('もう一度聞く')) })
      await act(async () => { finish() })
      finish()
      expect(started).toEqual(['t1', 'c1', 't1', 'c1'])
      expect(sent('POST', '/adopt')).toHaveLength(0)
      expect(historyRequests()).toHaveLength(0)
    })

    it('plays the adopted script sequence independently of take auto-next', async () => {
      await playA()
      expect(dockMain('一時停止する')).toBeTruthy()
      expect(dockStatus().textContent).toBe('テイクの聴き比べ · 再生中　ID 1 あかり・t002')
      fireEvent.click(dockMenuItem('台本をここから聞き直す'))
      fireEvent.click(autoNext())
      fireEvent.click(playButton('t001'))
      expect(paused).toBe(true)
      fireEvent.click(playButton('t001'))
      finish()
      expect(started).toEqual(['t2', 't1', 'b4'])
      await within(takeList()).findByRole('button', { name: '一時停止 t004' })
      await act(async () => { finish() })
      expect(started).toEqual(['t2', 't1', 'b4', 'c1'])
      finish()
      expect(started).toHaveLength(4)
      expect(dockMain('もう一度聞く')).toBeTruthy()
    })

    it('returns the main dock button to script playback after take comparison finishes naturally', async () => {
      await playA()
      expect(dockStatus().textContent).toBe('テイクの聴き比べ · 再生中　ID 1 あかり・t002')
      finish()
      expect(started).toEqual(['t2', 't1'])
      finish()
      expect(started).toEqual(['t2', 't1'])
      expect(dockMain('台本を通して聞く')).toBeTruthy()
      expect(dockStatus().textContent).toBe('ID 1 から 3 件')
    })

    describe('line list Space key playback (D-53)', () => {
      const pressSpace = (target: Element, init: KeyboardEventInit = {}) => {
        const event = createEvent.keyDown(target, { key: ' ', ...init })
        fireEvent(target, event)
        return event
      }

      it('plays the same target take as row ▶ on Space for adopted, best, and all-rejected latest takes', async () => {
        lines[0] = { ...lines[0], adopted_take_id: 't1', playback: { id: 't1', take_no: 1, kind: 'adopted', rejected: false } }
        lines[1] = { ...lines[1], adopted_take_id: null, playback: { id: 'b2', take_no: 2, kind: 'best', rejected: false } }
        lines[2] = { ...lines[2], adopted_take_id: null, playback: { id: 'c1', take_no: 1, kind: 'latest', rejected: true } }
        await open()

        fireEvent.click(row('l1'))
        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1'])
        expect(paused).toBe(false)

        await act(async () => { fireEvent.keyDown(row('l1'), { key: 'ArrowDown' }) })
        expect(document.activeElement).toBe(row('l2'))
        expect(pressSpace(row('l2')).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1', 'b2'])
        expect(paused).toBe(false)

        await act(async () => { fireEvent.keyDown(row('l2'), { key: 'ArrowDown' }) })
        expect(document.activeElement).toBe(row('l3'))
        expect(pressSpace(row('l3')).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1', 'b2', 'c1'])
        expect(paused).toBe(false)
      })

      it('pauses and resumes the same line on repeated Space presses without reloading', async () => {
        await open()
        fireEvent.click(row('l1'))

        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1'])
        expect(paused).toBe(false)

        audio.currentTime = 1.4
        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(paused).toBe(true)
        expect(dockStatus().textContent).toBe('単独試聴 · 一時停止中　ID 1 あかり t001')
        expect(started).toEqual(['t1'])

        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(paused).toBe(false)
        expect(audio.currentTime).toBe(1.4)
        expect(started).toEqual(['t1'])
      })

      it('keeps the continuous playback queue when toggling the current row, and switches to single preview on another row', async () => {
        await open()
        await act(async () => { fireEvent.click(through()) })
        expect(started).toEqual(['t1'])
        expect(dockStatus().textContent).toBe('連続再生 · 再生中　ID 1 あかり t001')

        fireEvent.click(row('l1'))
        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(paused).toBe(true)
        expect(dockMain('続きから聞く')).toBeTruthy()
        expect(dockStatus().textContent).toBe('連続再生 · 一時停止中　ID 1 あかり t001')

        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(paused).toBe(false)
        expect(dockStatus().textContent).toBe('連続再生 · 再生中　ID 1 あかり t001')
        expect(started).toEqual(['t1'])

        await act(async () => { finish() })
        expect(started).toEqual(['t1', 'b4'])

        await act(async () => { fireEvent.click(row('l3')) })
        expect(pressSpace(row('l3')).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1', 'b4', 'c1'])
        expect(dockStatus().textContent).toBe('単独試聴 · 再生中　ID 3 SE t001')
        finish()
        expect(started).toEqual(['t1', 'b4', 'c1'])
      })

      it('restarts from the beginning when pressing Space on an ended line', async () => {
        await open()
        fireEvent.click(row('l1'))
        pressSpace(row('l1'))
        audio.currentTime = 3.2
        finish()
        expect(ended).toBe(true)
        expect(paused).toBe(true)

        expect(pressSpace(row('l1')).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1', 't1'])
        expect(audio.currentTime).toBe(0)
        expect(paused).toBe(false)
      })

      it('prevents default scroll without starting playback on an ungenerated line', async () => {
        lines[2] = { ...lines[2], takes: 0, adopted_take_id: null, playback: null }
        await open()
        await act(async () => { fireEvent.click(row('l3')) })

        const event = pressSpace(row('l3'))
        expect(event.defaultPrevented).toBe(true)
        expect(started).toEqual([])
        expect(paused).toBe(true)
      })

      it('ignores Space on interactive row children, modifiers, repeat, IME, right-pane inputs, popovers, and dialogs', async () => {
        lines[0] = { ...lines[0], failed: true, unsynced: ['speaker'], stale: ['text'], voice: { mode: 'none', error: null, warnings: ['no_voice'] } }
        await open()
        const l1 = row('l1')
        const checkbox = within(l1).getByRole('checkbox')
        const rowPlay = within(l1).getByRole('button', { name: '採用のテイク t001 を再生' })
        const rowGen = within(l1).getByRole('button', { name: '生成' })

        expect(pressSpace(checkbox).defaultPrevented).toBe(false)
        expect(pressSpace(rowPlay).defaultPrevented).toBe(false)
        expect(pressSpace(rowGen).defaultPrevented).toBe(false)

        for (const mod of [{ ctrlKey: true }, { altKey: true }, { shiftKey: true }, { metaKey: true }]) {
          expect(pressSpace(l1, mod).defaultPrevented).toBe(false)
        }
        const composing = createEvent.keyDown(l1, { key: ' ' })
        Object.defineProperty(composing, 'isComposing', { value: true })
        fireEvent(l1, composing)
        expect(composing.defaultPrevented).toBe(false)
        expect(started).toEqual([])

        // Key repeat suppresses scroll but does not start or toggle playback.
        expect(pressSpace(l1, { repeat: true }).defaultPrevented).toBe(true)
        expect(started).toEqual([])
        expect(pressSpace(l1).defaultPrevented).toBe(true)
        expect(started).toEqual(['t1'])
        expect(paused).toBe(false)
        expect(pressSpace(l1, { repeat: true }).defaultPrevented).toBe(true)
        expect(paused).toBe(false)

        // Popover inside the row does not toggle playback.
        const popover = l1.querySelector<HTMLElement>('[popover]')
        expect(popover).toBeTruthy()
        expect(pressSpace(popover!).defaultPrevented).toBe(false)
        expect(paused).toBe(false)

        // Right-pane textarea does not toggle playback.
        const textarea = await screen.findByLabelText('セリフ', { selector: 'textarea' })
        expect(pressSpace(textarea).defaultPrevented).toBe(false)
        expect(paused).toBe(false)

        // Dialog does not trigger line list playback.
        fireEvent.click(screen.getByRole('button', { name: 'キーボードショートカット' }))
        const dialog = screen.getByRole('dialog', { name: 'キーボードショートカット' })
        expect(pressSpace(dialog).defaultPrevented).toBe(false)
        expect(paused).toBe(false)
      })

      it('lists Space playback in the keyboard shortcuts dialog for line list', async () => {
        await open()
        fireEvent.click(screen.getByRole('button', { name: 'キーボードショートカット' }))
        const dialog = screen.getByRole('dialog', { name: 'キーボードショートカット' })
        const heading = within(dialog).getByRole('heading', { name: 'セリフの一覧' })
        const dl = heading.nextElementSibling as HTMLElement
        expect(dl.tagName).toBe('DL')
        expect(within(dl).getByText('Space')).toBeTruthy()
        expect(within(dl).getByText('セリフを再生・一時停止')).toBeTruthy()
      })
    })
  })

  it('groups lower-priority states and persists changes to the status column width', async () => {
    lines[1] = line({ ...lines[1], failed: true, unsynced: ['speaker'], voice: { mode: 'none', error: null, warnings: ['no_voice'] } })
    await open()
    await screen.findByRole('button', { name: '再生 t002' })
    const cell = document.querySelector<HTMLElement>('[data-line-id="l2"] .line-badges')!
    expect(Array.from(cell.querySelectorAll(':scope > .b'), (badge) => badge.textContent)).toEqual([
      '作り直し', '失敗', '声の指定なし',
    ])
    const more = within(cell).getByRole('button', { name: /状態の印をすべて表示/ })
    expect(more.textContent).toBe('…')
    expect(more.title).toContain('未採用・未反映')
    const popup = document.getElementById(more.getAttribute('aria-controls')!)!
    const show = vi.spyOn(popup, 'showPopover')
    fireEvent.mouseEnter(more)
    expect(show).toHaveBeenCalledWith({ source: more })
    expect(popup.textContent).toContain('未採用')
    expect(popup.textContent).toContain('未反映')
    const resizer = screen.getByRole('separator', { name: '状態の列の幅を変える' })
    fireEvent.keyDown(resizer, { key: 'ArrowRight' })
    expect(resizer.getAttribute('aria-valuenow')).toBe('176')
    expect(localStorage.getItem('work.state-width')).toBe('176')
  })

  it('opens with this project’s speakers first, then filters with prefix, substring and other matches (S-3e)', async () => {
    lines[1].speaker = '声あかり役'
    lines[2].speaker = 'あかり役'
    await open()
    const speaker = await screen.findByRole<HTMLInputElement>('combobox', { name: '話者' })
    fireEvent.click(speaker)
    const list = screen.getByRole('listbox', { name: '話者' })
    await waitFor(() => expect(within(list).getAllByRole('option')).toEqual(
      ['あかり (登録済みの話者)', '声あかり役 (未登録の話者)', 'あかり役 (未登録の話者)', '登録のみ (登録済みの話者)']
        .map((name) => within(list).getByRole('option', { name })),
    ))
    // Opened without typing: this project's speakers, then the other registered speakers, each under a heading.
    expect(within(within(list).getByRole('group', { name: 'このプロジェクトに出てくる話者' })).getAllByRole('option')).toHaveLength(3)
    expect(within(within(list).getByRole('group', { name: 'ほかの登録済みの話者' })).getByRole('option').textContent).toContain('登録のみ')
    // Typing filters as before: prefix matches, substring matches, then the others.
    fireEvent.change(speaker, { target: { value: 'あか' } })
    expect(within(list).queryByRole('group')).toBeNull()
    expect(within(list).getAllByRole('option')).toEqual(
      ['あかり (登録済みの話者)', 'あかり役 (未登録の話者)', '声あかり役 (未登録の話者)', '登録のみ (登録済みの話者)']
        .map((name) => within(list).getByRole('option', { name })))
    expect(list.querySelector('.combo-other')?.textContent).toContain('登録のみ')
    expect(within(list).getByRole('option', { name: /^あかり / }).querySelector('.speaker-tag')).toBeTruthy()
    fireEvent.change(speaker, { target: { value: '登録のみ' } })
    expect(speaker.parentElement?.classList.contains('registered')).toBe(true)
    fireEvent.keyDown(speaker, { key: 'ArrowDown' })
    expect(within(list).getByRole('option', { selected: true }).textContent).toContain('登録のみ')
    fireEvent.keyDown(speaker, { key: 'Enter', isComposing: true })
    expect(speaker.getAttribute('aria-expanded')).toBe('true')
    fireEvent.keyDown(speaker, { key: 'Enter' })
    expect(speaker.getAttribute('aria-expanded')).toBe('false')
    fireEvent.change(speaker, { target: { value: 'ナレーター' } })
    expect(speaker.parentElement?.classList.contains('registered')).toBe(false)
    fireEvent.keyDown(speaker, { key: 'Escape' })
    expect(speaker.getAttribute('aria-expanded')).toBe('false')
    await waitFor(() => expect(sent('PATCH', '/lines/l1')[0].body).toEqual({ speaker: 'ナレーター' }))
  })

  it('offers only the current speaker’s reference sets and flags a free-form invalid value', async () => {
    await open()
    const refset = await screen.findByRole<HTMLInputElement>('combobox', { name: '参照音声グループ' })
    fireEvent.click(refset)
    const list = screen.getByRole('listbox', { name: '参照音声グループ' })
    fireEvent.click(await within(list).findByRole('option', { name: 'ふだん用' }))
    expect(refset.value).toBe('ふだん用')
    expect(refset.getAttribute('aria-invalid')).toBeNull()
    fireEvent.change(screen.getByRole('combobox', { name: '話者' }), { target: { value: '未登録' } })
    fireEvent.click(refset)
    expect(within(list).getAllByRole('option').map((option) => option.textContent)).toEqual(['この話者には参照音声グループが登録されていません'])
    expect(refset.getAttribute('aria-invalid')).toBe('true')
    const warning = document.getElementById(refset.getAttribute('aria-describedby')!)
    expect(warning?.textContent).toContain('この話者に登録されていません')
    expect(warning?.querySelector('.warning-icon')).toBeTruthy()
    fireEvent.change(refset, { target: { value: '元の台本の値' } })
    expect(refset.value).toBe('元の台本の値')
    expect(refset.getAttribute('autocomplete')).toBe('off')
  })

  it('duplicates from the row button, right click and Ctrl+D and uses the checked lines for bulk duplication', async () => {
    await open()
    const l1 = document.querySelector<HTMLElement>('[data-line-id="l1"]')!
    const l2 = document.querySelector<HTMLElement>('[data-line-id="l2"]')!
    const text = await screen.findByRole('textbox', { name: 'セリフ' })
    fireEvent.change(text, { target: { value: '複製の直前に編集' } })
    fireEvent.keyDown(text, { key: 'd', ctrlKey: true })
    expect(sent('POST', '/duplicate')).toHaveLength(0)
    fireEvent.click(within(l1).getByRole('button', { name: 'セリフ ID 1 をすぐ下に複製する' }))
    await waitFor(() => expect(sent('POST', '/lines/l1/duplicate')).toHaveLength(1))
    expect(calls.findIndex((call) => call.method === 'PATCH' && call.url.endsWith('/lines/l1')))
      .toBeLessThan(calls.findIndex((call) => call.url.endsWith('/lines/l1/duplicate')))
    const menu = document.querySelector<HTMLElement>('.menu.row-context')!
    const show = vi.spyOn(menu, 'showPopover')
    fireEvent.contextMenu(l2, { clientX: 50, clientY: 50 })
    expect(show).toHaveBeenCalledOnce()
    fireEvent.click(within(menu).getByText('すぐ下に複製する'))
    await waitFor(() => expect(sent('POST', '/lines/l2/duplicate')).toHaveLength(1))
    fireEvent.keyDown(l1, { key: 'd', ctrlKey: true })
    await waitFor(() => expect(sent('POST', '/lines/l1/duplicate')).toHaveLength(2))
    fireEvent.click(within(l1).getByRole('checkbox'))
    fireEvent.click(within(l2).getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'チェックしたセリフを複製' }))
    await waitFor(() => expect(sent('POST', '/projects/p1/lines/duplicate')).toHaveLength(1))
    fireEvent.keyDown(within(l2).getByRole('checkbox'), { key: 'd', ctrlKey: true })
    await waitFor(() => expect(sent('POST', '/projects/p1/lines/duplicate')).toHaveLength(2))
    expect(sent('POST', '/projects/p1/lines/duplicate').map(({ body }) => body)).toEqual([
      { line_ids: ['l1', 'l2'] }, { line_ids: ['l1', 'l2'] },
    ])
  })

  it('rates, rejects and adopts takes with the keyboard (decision 8-3)', async () => {
    await open()
    const list = await screen.findByRole('list', { name: 'テイク' })
    await within(list).findAllByRole('listitem')
    fireEvent.change(screen.getByLabelText('テイクの並び順'), { target: { value: 'number' } })
    fireEvent.keyDown(list, { key: 'ArrowDown' })
    fireEvent.keyDown(list, { key: '4' })
    await waitFor(() => expect(sent('PATCH', '/takes/t2')).toHaveLength(1))
    expect(sent('PATCH', '/takes/t2')[0].body).toEqual({ rating: 4 })
    fireEvent.keyDown(list, { key: 'ArrowUp' })
    fireEvent.keyDown(list, { key: 'x' })
    await waitFor(() => expect(sent('PATCH', '/takes/t1')).toHaveLength(1))
    expect(sent('PATCH', '/takes/t1')[0].body).toEqual({ rejected: true })
    fireEvent.keyDown(list, { key: 'ArrowDown' })
    fireEvent.keyDown(list, { key: 'Enter' })
    await waitFor(() => expect(sent('POST', '/lines/l1/adopt')).toHaveLength(1))
    expect(sent('POST', '/lines/l1/adopt')[0].body).toEqual({ take_id: 't2' })
  })

  it('toggles adoption with Enter and removes it with the button (T-1)', async () => {
    await open()
    const list = await screen.findByRole('list', { name: 'テイク' })
    fireEvent.change(screen.getByLabelText('テイクの並び順'), { target: { value: 'number' } })
    const [first, second] = await within(list).findAllByRole('listitem')
    fireEvent.keyDown(list, { key: 'ArrowDown' })
    fireEvent.keyDown(list, { key: 'Enter' })
    await within(second).findByRole('button', { name: '採用を外す' })
    fireEvent.keyDown(list, { key: 'Enter' })
    await within(second).findByRole('button', { name: '採用する' })
    expect(sent('POST', '/lines/l1/adopt').map(({ body }) => body)).toEqual([{ take_id: 't2' }, { take_id: null }])

    fireEvent.keyDown(list, { key: 'ArrowUp' })
    fireEvent.keyDown(list, { key: 'Enter' })
    fireEvent.click(await within(first).findByRole('button', { name: '採用を外す' }))
    await within(first).findByRole('button', { name: '採用する' })
    expect(sent('POST', '/lines/l1/adopt').map(({ body }) => body).slice(2)).toEqual([{ take_id: 't1' }, { take_id: null }])
  })

  it('toggles a star rating and rejection independently (T-2)', async () => {
    await open()
    const group = await screen.findByRole('group', { name: 't001 評価' })
    const row = group.closest('li')!
    expect(within(group).getAllByRole('button', { pressed: false })).toHaveLength(5)
    const star = () => within(group).getByRole('button', { name: '星 4 つ' })
    fireEvent.click(star())
    await waitFor(() => expect(star().getAttribute('aria-pressed')).toBe('true'))
    expect(group.querySelectorAll('.filled')).toHaveLength(4)
    fireEvent.click(star())
    await waitFor(() => expect(star().getAttribute('aria-pressed')).toBe('false'))
    expect(group.querySelectorAll('.filled')).toHaveLength(0)

    const reject = within(row).getByRole('button', { name: 'ボツ' })
    fireEvent.click(reject)
    await waitFor(() => expect(row.classList.contains('rejected')).toBe(true))
    expect(reject.getAttribute('aria-pressed')).toBe('true')
    fireEvent.click(reject)
    await waitFor(() => expect(row.classList.contains('rejected')).toBe(false))
    expect(reject.getAttribute('aria-pressed')).toBe('false')
    expect(sent('PATCH', '/takes/t1').map(({ body }) => body)).toEqual([
      { rating: 4 }, { rating: null }, { rejected: true }, { rejected: false },
    ])
  })

  it('previews mouse hover over the current rating without changing it and confirms it on click (T-10, Q-10c)', async () => {
    takes[0].rating = 4
    await open()
    const group = await screen.findByRole('group', { name: 't002 評価' })
    const stars = within(group).getAllByRole('button')
    const [first, second, third, fourth] = stars
    const hover = (star: HTMLElement, pointerType: string) =>
      fireEvent(star, Object.assign(createEvent.pointerOver(star), { pointerType }))
    const preview = () => stars.filter((star) => star.classList.contains('preview'))
    const filled = () => stars.filter((star) => star.classList.contains('filled'))

    hover(third, 'touch')
    expect(preview()).toEqual([])
    expect(filled()).toEqual([first, second, third, fourth])
    const removing = () => stars.filter((star) => star.classList.contains('removing'))
    hover(third, 'mouse')
    // Q-10c: lowering 4 → 3 keeps 1–3 solid and shows the 4th as hollow (to be dropped).
    expect(filled()).toEqual([first, second, third])
    expect(removing()).toEqual([fourth])
    expect(fourth.textContent).toBe('☆')
    expect(within(group).getByRole('button', { pressed: true })).toBe(fourth)
    hover(stars[4], 'mouse')
    // Raising 4 → 5 keeps 1–4 solid and shows the 5th pale (to be added).
    expect(filled()).toEqual([first, second, third, fourth])
    expect(preview()).toEqual([stars[4]])
    hover(fourth, 'mouse')
    // Hovering the current rating previews clearing it.
    expect(removing()).toEqual([first, second, third, fourth])
    expect(filled()).toEqual([])
    expect(sent('PATCH', '/takes/t2')).toHaveLength(0)
    fireEvent(third, Object.assign(createEvent.pointerOut(third), { pointerType: 'mouse' }))
    expect(preview()).toEqual([])
    expect(removing()).toEqual([])
    expect(filled()).toEqual([first, second, third, fourth])

    hover(third, 'mouse')
    fireEvent.click(third)
    await waitFor(() => expect(within(group).getByRole('button', { pressed: true })).toBe(third))
    expect(preview()).toEqual([])
    expect(filled()).toEqual([first, second, third])
    expect(sent('PATCH', '/takes/t2')[0].body).toEqual({ rating: 3 })
  })

  it('shows a clicked rating at once and keeps it while saving, without blinking back (Q-10e)', async () => {
    takes[0].rating = null
    await open()
    const group = await screen.findByRole('group', { name: 't002 評価' })
    const stars = within(group).getAllByRole('button')
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const realFetch = globalThis.fetch
    vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
      if (String(url).includes('/takes/t2') && init?.method === 'PATCH') await gate
      return realFetch(url, init)
    })
    fireEvent.click(stars[4])
    // The request is still pending: all five stars are already filled with the new rating.
    expect(stars.map((star) => star.textContent)).toEqual(['★', '★', '★', '★', '★'])
    expect(stars.filter((star) => star.classList.contains('filled'))).toHaveLength(5)
    release()
    await waitFor(() => expect(within(group).getByRole('button', { pressed: true })).toBe(stars[4]))
    expect(stars.map((star) => star.textContent)).toEqual(['★', '★', '★', '★', '★'])
    vi.stubGlobal('fetch', realFetch)
  })

  it('defaults to newest despite the old preference and sorts by timestamp before number (T-11)', async () => {
    localStorage.setItem('work.take-sort', 'number')
    takes.push(
      take({ id: 't3', take_no: 3, created_at: '2026-12-08T12:00:00.000+00:00' }),
      take({ id: 't4', take_no: 4, created_at: '2026-12-10T12:00:00.000+00:00' }),
    )
    await open()
    const sort = screen.getByRole<HTMLSelectElement>('combobox', { name: 'テイクの並び順' })
    expect(sort.selectedOptions[0].textContent).toBe('新しい順')
    expect(Array.from(sort.options, (option) => option.textContent)).toEqual(['新しい順', '古い順', '評価の高い順'])
    const list = screen.getByRole('list', { name: 'テイク' })
    const rows = await within(list).findAllByRole('listitem')
    expect(rows.map((row) => row.querySelector('.tn')?.textContent)).toEqual(['t004', 't002', 't001', 't003'])
  })

  it('sorts by rating with number as the tiebreaker and remembers the choice (T-4)', async () => {
    takes.push(
      take({ id: 't3', take_no: 3, rating: 5, rejected: true }),
      take({ id: 't4', take_no: 4, rating: 3 }),
      take({ id: 't5', take_no: 5, rating: 5 }),
    )
    const ui = <I18nProvider locale="ja"><WorkScreen /></I18nProvider>
    const first = render(ui)
    const order = () => within(screen.getByRole('list', { name: 'テイク' })).getAllByRole('listitem')
      .map((row) => row.querySelector('.tn')?.textContent)
    await screen.findByText('t005')
    fireEvent.change(screen.getByLabelText('テイクの並び順'), { target: { value: 'number' } })
    expect(order()).toEqual(['t001', 't002', 't003', 't004', 't005'])
    fireEvent.change(screen.getByLabelText('テイクの並び順'), { target: { value: 'rating' } })
    expect(order()).toEqual(['t005', 't002', 't004', 't001', 't003'])
    first.unmount()
    render(ui)
    await screen.findByText('t005')
    expect(order()).toEqual(['t005', 't002', 't004', 't001', 't003'])
  })

  it('opens the shortcut help and explains each area separately (T-5)', async () => {
    await open()
    await screen.findByRole('group', { name: 't001 評価' })
    const button = screen.getByRole('button', { name: 'キーボードショートカット' })
    fireEvent.click(button)
    const dialog = screen.getByRole('dialog', { name: 'キーボードショートカット' })
    const help = within(dialog)
    expect(help.getByRole('heading', { name: 'テイクの欄' })).toBeTruthy()
    expect(help.getByRole('heading', { name: 'セリフの一覧' }).nextElementSibling?.textContent)
      .toContain('Alt + ↑ ↓セリフの並べ替え（台本順の時だけ）')
    fireEvent.click(help.getByRole('button', { name: '閉じる' }))
    fireEvent.keyDown(screen.getByRole('list', { name: 'テイク' }), { key: '?' })
    expect(screen.getByRole('dialog', { name: 'キーボードショートカット' })).toBeTruthy()
  })

  it('shares the count with the line list and generates only the displayed line (T-7)', async () => {
    await open()
    await screen.findByRole('group', { name: 't001 評価' })
    const count = screen.getByRole('spinbutton', { name: 'このセリフにさらに生成' }) as HTMLInputElement
    const lineCount = screen.getByRole<HTMLInputElement>('combobox', { name: '1セリフあたり' })
    const submit = within(count.form!).getByRole('button', { name: '生成' })
    expect(count.value).toBe(lineCount.value)
    fireEvent.change(count, { target: { value: '201' } })
    expect(count.validity.rangeOverflow).toBe(true)
    fireEvent.click(submit)
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    fireEvent.change(count, { target: { value: '0' } })
    expect(count.validity.rangeUnderflow).toBe(true)
    fireEvent.change(count, { target: { value: '3' } })
    expect(lineCount.value).toBe('3')
    fireEvent.click(submit)
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')[0].body).toMatchObject({ project_id: 'p1', line_ids: ['l1'], count: 3 })
  })

  it('asks for confirmation before requesting more than 50 takes (T-7)', async () => {
    await open()
    await screen.findByRole('group', { name: 't001 評価' })
    const count = screen.getByRole('spinbutton', { name: 'このセリフにさらに生成' }) as HTMLInputElement
    fireEvent.change(count, { target: { value: '200' } })
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    waitForLineSave = async () => { await gate; return undefined }
    fireEvent.change(await screen.findByLabelText('セリフ', { selector: 'textarea' }), { target: { value: '追加生成前に保存' } })
    fireEvent.click(within(count.form!).getByRole('button', { name: '生成' }))
    const dialog = screen.getByRole('dialog', { name: '生成数の確認' })
    expect(within(dialog).getByText('このセリフに 200 テイクを生成しますか？')).toBeTruthy()
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    fireEvent.click(within(dialog).getByRole('button', { name: '生成' }))
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    await act(async () => release())
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')[0].body).toMatchObject({ count: 200, confirm_over_limit: true })
  })

  it('saves an edit automatically after a pause, once', async () => {
    await open()
    const field = await screen.findByLabelText('セリフ', { selector: 'textarea' })
    fireEvent.change(field, { target: { value: 'おはよう！！' } })
    fireEvent.change(field, { target: { value: 'おはよう！！！' } })
    expect(sent('PATCH', '/lines/l1')).toHaveLength(0)
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1), { timeout: 3000 })
    expect(sent('PATCH', '/lines/l1')[0].body).toEqual({ text: 'おはよう！！！' })
    expect(await screen.findByText('✓ 自動保存しました')).toBeTruthy()
    expect(historyButton('undo').title).toBe('元に戻す：ID 1 の詳細を編集する')

    const shortcut = { key: 'z', ctrlKey: true }
    expect(fireEvent.keyDown(field, shortcut)).toBe(true)
    const popup = document.createElement('dialog')
    document.body.append(popup)
    popup.showModal()
    expect(fireEvent.keyDown(window, shortcut)).toBe(false)
    popup.remove()
    const menu = document.getElementById('proj-switch-menu-btn')!
    menu.setAttribute('aria-expanded', 'true')
    expect(fireEvent.keyDown(window, shortcut)).toBe(false)
    menu.setAttribute('aria-expanded', 'false')
    expect(historyRequests()).toEqual([])

    fireEvent.keyDown(window, shortcut)
    await screen.findByText('元に戻しました：ID 1 の詳細を編集する')
    expect((screen.getByLabelText('セリフ', { selector: 'textarea' }) as HTMLTextAreaElement).value).toBe('おはよう')
    expect(historyButton('undo').title).toBe('元に戻せる操作がありません')
    fireEvent.keyDown(window, { ctrlKey: true, shiftKey: true, key: 'Z' })
    await screen.findByText('やり直しました：ID 1 の詳細を編集する')
    expect((screen.getByLabelText('セリフ', { selector: 'textarea' }) as HTMLTextAreaElement).value).toBe('おはよう！！！')
  })

  it('moves a line with Alt+arrow keys in script order and not in another order (decision 25-10)', async () => {
    await open()
    const rows = await screen.findAllByRole('row')
    const second = rows.find((r) => r.getAttribute('data-line-id') === 'l2')!
    fireEvent.keyDown(second, { key: 'ArrowUp', altKey: true })
    await waitFor(() => expect(sent('POST', '/lines/reorder')).toHaveLength(1))
    expect(sent('POST', '/lines/reorder')[0].body).toEqual({ line_id: 'l2', after_id: null })
    await historyClick('undo')
    expect(lines.find((line) => line.id === 'l2')?.order).toBe(20)
    await historyClick('redo')
    expect(lines.find((line) => line.id === 'l2')?.order).toBe(0)
    fireEvent.change(screen.getByLabelText('並べ替え'), { target: { value: 'speaker' } })
    const grips = (await screen.findAllByRole('button', { name: /並べ替える/ })) as HTMLButtonElement[]
    expect(grips.every((g) => g.disabled)).toBe(true)
  })

  it('shows a dash in the header checkbox while some lines are chosen, and clears them with one click (Q-13)', async () => {
    await open()
    const header = document.querySelector<HTMLInputElement>('.lhead input[type="checkbox"]')!
    fireEvent.click(within(document.querySelector('[data-line-id="l1"]')!).getByRole('checkbox'))
    await waitFor(() => expect(header.indeterminate).toBe(true))
    expect(header.checked).toBe(false)
    fireEvent.click(header)
    await waitFor(() => expect(document.querySelectorAll('[data-line-id] input[type="checkbox"]:checked')).toHaveLength(0))
    expect(header.indeterminate).toBe(false)
    fireEvent.click(header)
    await waitFor(() => expect(header.checked).toBe(true))
    expect(header.indeterminate).toBe(false)
    fireEvent.click(header)
    await waitFor(() => expect(header.checked).toBe(false))
  })

  it('adopts checked previews and clears adoptions as undoable groups, excluding rejected and empty previews', async () => {
    lines.push(line({ id: 'l4', source_id: '4', order: 40, playback: { id: 'd1', take_no: 1, kind: 'best', rejected: false } }),
      line({ id: 'l5', source_id: '5', order: 50, playback: { id: 'e1', take_no: 1, kind: 'latest', rejected: true } }))
    await open()
    fireEvent.click(screen.getByRole('checkbox', { name: '選択' }))
    const ids = () => lines.map((l) => l.adopted_take_id)
    fireEvent.click(screen.getByRole('menuitem', { name: /未採用の 2 件を採用する/ }))
    await screen.findByText('2 件のテイクを採用しました')
    expect(ids()).toEqual(['t1', 't2', null, 'd1', null])
    expect(historyRequests()[0].map((c) => c.id)).toEqual(['l2', 'l4'])
    await historyClick('undo')
    expect(ids()).toEqual(['t1', null, null, null, null])
    await historyClick('redo')
    fireEvent.click(screen.getByRole('checkbox', { name: '選択 1' }))
    fireEvent.click(screen.getByRole('menuitem', { name: '2 件の採用を外す' }))
    await screen.findByText('2 件の採用を外しました')
    expect(ids()).toEqual(['t1', null, null, null, null])
    await historyClick('undo')
    expect(ids()).toEqual(['t1', 't2', null, 'd1', null])
  })

  it('keeps a concurrent adoption and refreshes without recording an undo on conflict', async () => {
    await open()
    fireEvent.click(screen.getByRole('checkbox', { name: '選択 2' }))
    lines = lines.map((l) => l.id === 'l2' ? { ...l, adopted_take_id: 'other' } : l)
    fireEvent.click(screen.getByRole('menuitem', { name: /未採用の 1 件を採用する/ }))
    await screen.findByText(/採用状態が変わった/)
    expect(lines[1].adopted_take_id).toBe('other')
    expect(historyButton('undo').disabled).toBe(true)
    expect(screen.getByRole('menuitem', { name: '1 件の採用を外す' })).toBeTruthy()
  })

  it('stores multi-line edits and both generation flags as single entries', async () => {
    await open()
    const pick = (id: string) => fireEvent.click(within(document.querySelector(`[data-line-id="${id}"]`)!).getByRole('checkbox'))
    pick('l1')
    pick('l2')
    fireEvent.click(screen.getByRole('button', { name: 'まとめて編集…' }))
    const editor = await screen.findByRole('dialog', { name: 'まとめて編集…' })
    // Q-13b: the fields work before their checkbox is ticked, and typing or choosing ticks it.
    const refBox = within(editor).getByRole('checkbox', { name: '参照音声グループ' }) as HTMLInputElement
    expect(refBox.checked).toBe(false)
    fireEvent.change(within(editor).getByRole('combobox', { name: '参照音声グループ' }), { target: { value: '通常' } })
    expect(refBox.checked).toBe(true)
    fireEvent.click(refBox)
    expect(refBox.checked).toBe(false)
    fireEvent.change(within(editor).getByRole('combobox', { name: '話者' }), { target: { value: '別の話者' } })
    fireEvent.click(within(editor).getByRole('button', { name: '設定する' }))
    await waitFor(() => expect(historyButton('undo').title).toBe('元に戻す：2 件のセリフをまとめて編集'))
    await historyClick('undo')
    expect(lines.map((line) => line.speaker)).toEqual(['あかり', 'うき', 'SE'])
    await historyClick('redo')
    expect(lines.map((line) => line.speaker)).toEqual(['別の話者', '別の話者', 'SE'])

    for (const [name, generate] of [['生成しないにする', false], ['生成するに戻す', true]] as const) {
      fireEvent.click(screen.getByRole('menuitem', { name: new RegExp(name) }))
      await waitFor(() => expect(lines.slice(0, 2).every((line) => line.generate === generate)).toBe(true))
      await historyClick('undo')
      expect(lines.slice(0, 2).every((line) => line.generate !== generate)).toBe(true)
      await historyClick('redo')
      expect(lines.slice(0, 2).every((line) => line.generate === generate)).toBe(true)
    }
  })

  it('round trips a rating, rejection of an adopted take, adoption and clearing adoption', async () => {
    await open()
    const groups = await Promise.all(['t001', 't002'].map((label) => screen.findByRole('group', { name: `${label} 評価` })))
    const [first, second] = groups.map((group) => within(group.closest('li')!))
    fireEvent.click(first.getByRole('button', { name: '星 4 つ' }))
    await historyClick('undo')
    expect(takes.find((take) => take.id === 't1')?.rating).toBeNull()
    await historyClick('redo')
    expect(takes.find((take) => take.id === 't1')?.rating).toBe(4)

    fireEvent.click(await first.findByRole('button', { name: 'ボツ' }))
    await historyClick('undo')
    expect(takes.find((take) => take.id === 't1')).toMatchObject({ rejected: false, adopted: true })
    await historyClick('redo')
    expect(takes.find((take) => take.id === 't1')).toMatchObject({ rejected: true, adopted: false })

    fireEvent.click(await second.findByRole('button', { name: '採用する' }))
    await historyClick('undo')
    expect(lines[0].adopted_take_id).toBeNull()
    await historyClick('redo')
    expect(lines[0].adopted_take_id).toBe('t2')
    fireEvent.click(await second.findByRole('button', { name: '採用を外す' }))
    await historyClick('undo')
    expect(lines[0].adopted_take_id).toBe('t2')
    await historyClick('redo')
    expect(lines[0].adopted_take_id).toBeNull()
  })

  it('drops only the conflicting entry, refreshes the data, and ignores overlapping shortcuts', async () => {
    await open()
    const removeSecond = () => fireEvent.click(within(document.querySelector('[data-line-id="l2"]')!).getByRole('button', { name: '一覧から外す' }))
    removeSecond()
    await waitFor(() => expect(historyButton('undo').disabled).toBe(false))

    const field = await screen.findByLabelText('セリフ', { selector: 'textarea' })
    fireEvent.change(field, { target: { value: 'こちらの保存' } })
    await screen.findByText('✓ 自動保存しました', {}, { timeout: 3000 })
    lines = lines.map((line) => line.id === 'l1' ? { ...line, text: '別のタブの保存' } : line)
    let release!: () => void
    holdHistory = () => new Promise<void>((resolve) => { release = resolve })
    fireEvent.keyDown(window, { key: 'z', ctrlKey: true })
    await waitFor(() => expect(historyRequests()).toHaveLength(1))
    fireEvent.keyDown(window, { key: 'z', ctrlKey: true })
    await act(async () => { release() })
    expect(historyRequests()).toHaveLength(1)
    holdHistory = undefined
    expect(await screen.findByText('ほかで変わったので元に戻せません')).toBeTruthy()
    expect((screen.getByLabelText('セリフ', { selector: 'textarea' }) as HTMLTextAreaElement).value).toBe('別のタブの保存')
    expect(historyButton('undo').title).toBe('元に戻す：ID 2 を一覧から外す')
    await historyClick('undo')
    expect(lines.some((line) => line.id === 'l2')).toBe(true)
  })

  it('keeps the history of each project when the selection changes', async () => {
    projectList.push({ ...projectList[0], id: 'p2', name: '別のプロジェクト' })
    await open()
    expect(historyButton('redo').title).toBe('やり直せる操作がありません')
    fireEvent.click(within(document.querySelector('[data-line-id="l2"]')!).getByRole('button', { name: '一覧から外す' }))
    await waitFor(() => expect(historyButton('undo').disabled).toBe(false))
    fireEvent.click(screen.getByRole('menuitemradio', { name: '別のプロジェクト' }))
    await waitFor(() => expect(historyButton('undo').title).toBe('元に戻せる操作がありません'))
    fireEvent.click(screen.getByRole('menuitemradio', { name: '朝の公園' }))
    await waitFor(() => expect(historyButton('undo').title).toBe('元に戻す：ID 2 を一覧から外す'))
    await historyClick('undo')
    fireEvent.keyDown(window, { key: 'y', ctrlKey: true })
    await screen.findByText('やり直しました：ID 2 を一覧から外す')
  })

  it('shows the adopted variant separately from subsequent script changes', async () => {
    lines[0] = { ...lines[0], adopted_variant: { id: 'B', speed: 1.15, style_caption: '弾む声で', model_kind: 'pdd4' }, stale: ['original'] }
    await open()
    expect(await screen.findByText(/別案を採用中\s+B（PDD・話速1\.15倍）/)).toBeTruthy()
    expect(screen.getByText('弾む声で')).toBeTruthy()
    expect(screen.getByText(/原文が変わった/)).toBeTruthy()
    expect(sent('POST', '/lines/bulk')).toHaveLength(0)
  })

  it('acknowledges a needs-regeneration mark without regenerating', async () => {
    await open()
    const l2 = (await screen.findAllByRole('row')).find((r) => r.getAttribute('data-line-id') === 'l2')!
    fireEvent.click(within(l2).getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: '作り直さずに印を消す' }))
    await waitFor(() => expect(sent('POST', '/lines/bulk')).toHaveLength(1))
    expect(sent('POST', '/lines/bulk')[0].body).toMatchObject({ action: 'ack_stale', line_ids: ['l2'] })
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
  })

  it('validates empty project name and keeps no empty project when cancelling source import (P-1, P-2)', async () => {
    await open()
    fireEvent.click(screen.getAllByText('＋ 新しいプロジェクト…')[0])
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    expect(dialog).toBeTruthy()
    expect(within(dialog).getByRole('button', { name: '次へ（内容を確かめる）' })).toBeTruthy()

    // P-2 & P-9: empty project wording updated; empty project name stays clickable, shows inline alert, and focuses the input.
    fireEvent.click(within(dialog).getByLabelText('空のプロジェクト（このアプリ内で台本をつくる）'))
    const createBtn = within(dialog).getByRole('button', { name: '作る' }) as HTMLButtonElement
    expect(createBtn.disabled).toBe(false)
    fireEvent.click(createBtn)
    expect(within(dialog).getByRole('alert').textContent).toBe('プロジェクト名を入れてください')
    const nameInput = within(dialog).getByLabelText('プロジェクト名') as HTMLInputElement
    expect(nameInput.getAttribute('aria-invalid')).toBe('true')
    expect(document.activeElement).toBe(nameInput)
    expect(sent('POST', '/projects')).toHaveLength(0)

    // P-1: choosing a CSV and clicking "Next" previews without creating a project; cancel leaves no project.
    fireEvent.click(within(dialog).getByLabelText('元の台本から作る'))
    fireEvent.change(nameInput, { target: { value: '第2話' } })
    fireEvent.click(within(dialog).getByLabelText('ファイル（Excel・Calc・CSV）'))
    fireEvent.change(within(dialog).getByLabelText('ファイルの場所（フルパス）'), { target: { value: 'C:\\tmp\\台本.csv' } })
    const nextBtn = within(dialog).getByRole('button', { name: '次へ（内容を確かめる）' }) as HTMLButtonElement
    await waitFor(() => expect(nextBtn.disabled).toBe(false))
    fireEvent.click(nextBtn)

    await waitFor(() => expect(sent('POST', '/sources/import/preview')).toHaveLength(1))
    expect(sent('POST', '/projects')).toHaveLength(0)
    const importDialog = document.querySelector('dialog[open]') as HTMLElement
    expect(await within(importDialog).findByText('元の台本から取り込み：変更点の確認')).toBeTruthy()
    expect(await within(importDialog).findByText('台本.csv')).toBeTruthy()
    fireEvent.click(within(importDialog).getByRole('button', { name: 'やめる' }))
    await waitFor(() => expect(document.querySelector('dialog[open]')).toBeNull())
    expect(sent('POST', '/projects')).toHaveLength(0)
    expect(sent('POST', '/projects/from-source')).toHaveLength(0)
  })

  it('shows OAuth client JSON guide and external links when clicking help (P-5)', async () => {
    await open()
    fireEvent.click(screen.getAllByText('＋ 新しいプロジェクト…')[0])
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    const howto = await within(dialog).findByRole('button', { name: '？ 作り方' })
    fireEvent.click(howto)
    expect(within(dialog).getByText(/Google Sheets API と Google Drive API/)).toBeTruthy()
    const official = within(dialog).getByRole('link', { name: 'Google の公式の説明ページを開く' }) as HTMLAnchorElement
    const readme = within(dialog).getByRole('link', { name: '説明書「Google スプレッドシートの準備」を開く' }) as HTMLAnchorElement
    expect(official.href).toContain('developers.google.com/workspace/guides/create-credentials')
    expect(official.target).toBe('_blank')
    expect(readme.href).toContain('docs/ja/GOOGLE_SHEETS_SETUP.md')
    expect(readme.target).toBe('_blank')
  })

  it('shows warning box, renumber checkbox and count button in PasteDialog (P-3, P-8)', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: '台本を貼り付け' }))
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    const area = within(dialog).getByLabelText('台本を貼り付け')
    expect((within(dialog).getByRole('button', { name: 'セリフを追加' }) as HTMLButtonElement).disabled).toBe(true)

    fireEvent.change(area, { target: { value: 'ID,話者,セリフ\n1,あかり,おはよう' } })
    await waitFor(() => expect(within(dialog).getByText('追加 1 件・飛ばす 2 件（同じ ID のセリフがすでにあるため飛ばします）')).toBeTruthy())
    expect(dialog.querySelector('.paste-warn.note svg')).toBeTruthy()
    expect((within(dialog).getByRole('button', { name: '1 セリフを追加' }) as HTMLButtonElement).disabled).toBe(false)

    fireEvent.change(area, { target: { value: 'DUPLICATE_ALL' } })
    await waitFor(() => expect(within(dialog).getByText('貼った 2 セリフは、どれも同じ ID のセリフがすでにあるため、追加できません')).toBeTruthy())
    expect((within(dialog).getByRole('button', { name: 'セリフを追加' }) as HTMLButtonElement).disabled).toBe(true)

    const renumberCheck = within(dialog).getByLabelText('同じ ID のセリフも、新しい ID を付けて追加する') as HTMLInputElement
    fireEvent.click(renumberCheck)
    await waitFor(() => expect(within(dialog).getByText('追加 2 件（うち 2 件は新しい ID）')).toBeTruthy())
    const addBtn = within(dialog).getByRole('button', { name: '2 セリフを追加' }) as HTMLButtonElement
    expect(addBtn.disabled).toBe(false)
    fireEvent.click(addBtn)
    await waitFor(() => expect(sent('POST', '/projects/p1/lines/paste').filter((c) => !c.url.endsWith('/preview'))).toHaveLength(1))
    expect(sent('POST', '/projects/p1/lines/paste').find((c) => !c.url.endsWith('/preview'))?.body).toMatchObject({ renumber_duplicates: true })
  })

  it('shows menu description, removes a project, and restores it via undo toast (P-7, P-13)', async () => {
    await open()
    await screen.findByRole('list', { name: 'テイク' })
    const removeMenuItem = screen.getByText('プロジェクトの一覧から外す…').closest('button')!
    expect(removeMenuItem.textContent).toContain('音声ファイルとフォルダは、パソコンに残ります')
    fireEvent.click(removeMenuItem)
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    expect(within(dialog).getByText('プロジェクトを一覧から外す')).toBeTruthy()
    expect(within(dialog).getByText(/音声ファイルとフォルダは、パソコンに残ります/)).toBeTruthy()
    expect(within(dialog).getByText('X:\\user-data-itts-v5\\projects\\朝の公園')).toBeTruthy()

    fireEvent.click(within(dialog).getByRole('button', { name: '一覧から外す' }))
    await waitFor(() => expect(sent('DELETE', '/projects/p1')).toHaveLength(1))
    const undo = await screen.findByRole('button', { name: '元に戻す' })
    fireEvent.click(undo)
    await waitFor(() => expect(sent('POST', '/projects/p1/restore')).toHaveLength(1))
    await waitFor(() => expect(document.querySelector('.switcher .name')?.textContent).toBe('朝の公園'))
  })

  it('opens source location and project folder from menu and source dialog, and reports missing folder (P-10)', async () => {
    projectSource = { kind: 'csv', locator: 'C:\\tmp\\台本.csv', tab_name: '', display_name: '台本.csv', id_prefix: '', last_imported_at: null, last_written_at: null, can_write: true, write_blocker: null }
    projectList[0] = { ...projectList[0], source_kind: 'csv', source_name: '台本.csv' }
    await open()
    await screen.findByText(/台本\.csv/)
    fireEvent.click(screen.getByRole('menuitem', { name: '元の台本の場所を開く' }))
    await waitFor(() => expect(sent('POST', '/projects/p1/source/reveal')).toHaveLength(1))

    folderMissing = true
    fireEvent.click(screen.getByRole('menuitem', { name: 'プロジェクトのフォルダを開く' }))
    await waitFor(() => expect(sent('POST', '/projects/p1/open-folder')).toHaveLength(1))
    expect(await screen.findByText('プロジェクトのフォルダがまだ作られていないか、見つかりません')).toBeTruthy()

    // Also accessible inside SourceDialog ("元の台本をつなぐ・切り替える…").
    fireEvent.click(screen.getByRole('menuitem', { name: '元の台本をつなぐ・切り替える…' }))
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    fireEvent.click(within(dialog).getByRole('button', { name: '元の台本の場所を開く' }))
    await waitFor(() => expect(sent('POST', '/projects/p1/source/reveal')).toHaveLength(2))
    fireEvent.click(within(dialog).getByRole('button', { name: 'プロジェクトのフォルダを開く' }))
    await waitFor(() => expect(within(dialog).getByRole('alert').textContent).toBe('プロジェクトのフォルダがまだ作られていないか、見つかりません'))
  })

  it('offers audio export and preserves script connection, overwrite and locked-file handling (E-1, E-3, E-4, E-5)', async () => {
    await open()
    const exportBtn = screen.getByRole('button', { name: '書き出し' }) as HTMLButtonElement
    expect(exportBtn.disabled).toBe(false)
    fireEvent.click(exportBtn)
    const dialog = await waitFor(() => { const d = document.querySelector('dialog[open]'); if (!d) throw new Error('dialog not open yet'); return d as HTMLElement }) // loaded on first use
    expect(within(dialog).getByText('台本の CSV')).toBeTruthy()
    const audioRadio = within(dialog).getByLabelText(/採用した音声/) as HTMLInputElement
    expect(audioRadio.disabled).toBe(false)

    // E-4: no source connected -> checkbox is checked by default.
    const connectBox = within(dialog).getByLabelText('保存した台本を、このプロジェクトの元の台本としてつなぐ') as HTMLInputElement
    expect(connectBox.checked).toBe(true)

    // E-5: overwrite confirmation flow when 409 file_exists is returned.
    exportFailCode = 'file_exists'
    fireEvent.change(within(dialog).getByLabelText('保存先のファイル（フルパス）'), { target: { value: 'C:\\tmp\\朝の公園.csv' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '保存する' }))
    const confirmDlg = await screen.findByRole('dialog', { name: '上書きの確認' })
    expect(within(confirmDlg).getByText('C:\\tmp\\朝の公園.csv')).toBeTruthy()
    fireEvent.click(within(confirmDlg).getByRole('button', { name: '上書きする' }))
    await waitFor(() => expect(sent('POST', '/script/export')).toHaveLength(2))
    expect(sent('POST', '/script/export')[0].body).toMatchObject({ format: 'csv', path: 'C:\\tmp\\朝の公園.csv', connect_as_source: true, overwrite: false })
    expect(sent('POST', '/script/export')[1].body).toMatchObject({ format: 'csv', path: 'C:\\tmp\\朝の公園.csv', connect_as_source: true, overwrite: true })
    expect(await screen.findByText('台本を保存し、元の台本としてつなぎました')).toBeTruthy()

    // E-4: now that a source is connected, reopening defaults checkbox to unchecked and warns when checked.
    await screen.findByText(/朝の公園\.csv/)
    exportFailCode = 'file_locked'
    fireEvent.click(screen.getByRole('button', { name: '書き出し' }))
    const dialog2 = await waitFor(() => { const d = document.querySelector('dialog[open]'); if (!d) throw new Error('dialog not open yet'); return d as HTMLElement })
    const connectBox2 = within(dialog2).getByLabelText('保存した台本を、このプロジェクトの元の台本としてつなぐ') as HTMLInputElement
    expect(connectBox2.checked).toBe(false)
    fireEvent.click(connectBox2)
    expect(within(dialog2).getByText('今の元の台本とのつながりを置き換えます')).toBeTruthy()

    // E-5 / P-4: locked file displays error message inline.
    fireEvent.change(within(dialog2).getByLabelText('保存先のファイル（フルパス）'), { target: { value: 'C:\\tmp\\locked.csv' } })
    fireEvent.click(within(dialog2).getByRole('button', { name: '保存する' }))
    expect(await within(dialog2).findByRole('alert')).toBeTruthy()
    expect(within(dialog2).getByRole('alert').textContent).toContain('ほかのアプリで開かれている')

    // E-3: Google Sheets option uses project name as default title.
    exportFailCode = null
    googleAccount = { has_client_secret: true, signed_in: true, can_write: true, sign_in: 'completed', error: null, writeback_enabled: true }
    fireEvent.click(within(dialog2).getByLabelText('Google スプレッドシート'))
    const titleInput = within(dialog2).getByLabelText('スプレッドシートの名前') as HTMLInputElement
    expect(titleInput.value).toBe('朝の公園')
    await waitFor(() => expect((within(dialog2).getByRole('button', { name: '保存する' }) as HTMLButtonElement).disabled).toBe(false))
    fireEvent.click(within(dialog2).getByRole('button', { name: '保存する' }))
    await waitFor(() => expect(sent('POST', '/script/export').at(-1)?.body).toMatchObject({ format: 'google', title: '朝の公園', connect_as_source: true }))
  })

  it('edits reading only and starts generation from RereadDialog (Y-1)', async () => {
    await open()
    await screen.findByRole('list', { name: 'テイク' })
    const rereadItems = screen.getAllByRole('menuitem', { name: '読みを直して作り直す…' })
    fireEvent.click(rereadItems[0])
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    expect(within(dialog).getByText('読みを直して作り直す')).toBeTruthy()
    const readingField = within(dialog).getByLabelText('読み上げ') as HTMLTextAreaElement
    // Empty reading starts from the line text.
    expect(readingField.value).toBe('おはよう')
    const dictBtn = within(dialog).getByRole('button', { name: '選んだ語を辞書に登録' }) as HTMLButtonElement
    expect(dictBtn.disabled).toBe(true)

    fireEvent.change(readingField, { target: { value: '[cheerful]おはよう！' } })
    fireEvent.change(within(dialog).getByLabelText('作る本数'), { target: { value: '3' } })
    fireEvent.click(within(dialog).getByRole('button', { name: '直して作り直す' }))

    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('PATCH', '/lines/l1')[0].body).toEqual({ reading: '[cheerful]おはよう！' })
    expect(sent('POST', '/generation/jobs')[0].body).toMatchObject({ project_id: 'p1', line_ids: ['l1'], count: 3 })
    // LineDetail immediately displays the updated reading while keeping text unchanged.
    await waitFor(() => expect((document.getElementById('f-reading') as HTMLTextAreaElement).value).toBe('[cheerful]おはよう！'))
    expect((document.getElementById('f-text') as HTMLTextAreaElement).value).toBe('おはよう')
  })

  it('keeps the reread dialog open and saves the detail before applying the new reading', async () => {
    await open()
    await screen.findByRole('list', { name: 'テイク' })
    const detail = await screen.findByLabelText('セリフ', { selector: 'textarea' })
    let rejectSave!: (response: Response) => void
    const gate = new Promise<Response>((resolve) => { rejectSave = resolve })
    waitForLineSave = () => gate
    fireEvent.change(detail, { target: { value: '編集中のセリフ' } })
    fireEvent.click(screen.getAllByRole('menuitem', { name: '読みを直して作り直す…' })[0])
    const dialog = within(document.querySelector('dialog[open]') as HTMLElement)
    const reading = dialog.getByLabelText<HTMLTextAreaElement>('読み上げ')
    fireEvent.change(reading, { target: { value: '直した読み上げ' } })
    fireEvent.click(dialog.getByRole('button', { name: '直して作り直す' }))
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    await act(async () => rejectSave(Response.json({}, { status: 500 })))
    expect(sent('PATCH', '/lines/l1')).toHaveLength(1)
    expect(sent('POST', '/generation/jobs')).toHaveLength(0)
    expect(reading.value).toBe('直した読み上げ')
    waitForLineSave = undefined
    fireEvent.click(dialog.getByRole('button', { name: '直して作り直す' }))
    await waitFor(() => expect(sent('POST', '/generation/jobs')).toHaveLength(1))
    expect(sent('PATCH', '/lines/l1').map(({ body }) => body)).toEqual([
      { text: '編集中のセリフ' }, { text: '編集中のセリフ' }, { reading: '直した読み上げ' },
    ])
  })

  it('overwrites Line details from a take with line_detail and reverts via Undo (Y-2, Y-3)', async () => {
    lines[0] = line({
      ...lines[0], reading: '今の読み', style_caption: '今の演技', ref_set_name: '明るい演技用',
      voice_caption: '今の声質', speed: 1.2, seed: 99, cfg_override: { text: 4 },
    })
    takes = [
      take({
        id: 't2', take_no: 2, seed: 555,
        conditions: {
          model: 'normal', text: '辞書適用後の文', style_caption: '古い演技', voice_caption: '古い声質',
          voice: { mode: 'reference', ref_set: 'ふだん用' }, speed: 0.9, warnings: [], irodori_commit: 'abc1234', messages: [],
          cfg: { cfg_scale_text: 3, cfg_scale_speaker: 5, cfg_scale_voice: 3, cfg_scale_style: 6.5, cfg_scale_tag: 5 },
          line_detail: null,
        },
      }),
      take({
        id: 't1', take_no: 1, adopted: true, seed: 123,
        conditions: {
          model: 'normal', text: '辞書後のt1', style_caption: 't1演技', voice_caption: 't1声質',
          voice: { mode: 'reference', ref_set: 'ふだん用' }, speed: 0.95, warnings: [], irodori_commit: 'abc1234', messages: [],
          cfg: {},
          line_detail: {
            reading: 't1の元の読み', style_caption: 't1演技', ref_set_name: 'ふだん用',
            voice_caption: 't1声質', speed: 0.95, seed: 42, cfg_override: { style: 7 },
          },
        },
      }),
    ]
    await open()
    await screen.findByRole('list', { name: 'テイク' })

    // 1. New take t001 (with line_detail): overwrites all 7 detail fields (not speaker/text) and undoes cleanly.
    const menuItems = screen.getAllByRole('menuitem', { name: 'このテイクの生成条件で、「セリフの詳細」を上書きする' })
    // Default sort is newest (t2 first, t1 second).
    fireEvent.click(menuItems[1])
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(1))
    expect(sent('PATCH', '/lines/l1')[0].body).toEqual({
      reading: 't1の元の読み', style_caption: 't1演技', ref_set_name: 'ふだん用',
      voice_caption: 't1声質', speed: 0.95, seed: 42, cfg_override_json: { style: 7 },
    })
    expect('speaker' in (sent('PATCH', '/lines/l1')[0].body as object)).toBe(false)
    expect('text' in (sent('PATCH', '/lines/l1')[0].body as object)).toBe(false)
    await waitFor(() => expect((document.getElementById('f-reading') as HTMLTextAreaElement).value).toBe('t1の元の読み'))
    expect((document.getElementById('f-style') as HTMLTextAreaElement).value).toBe('t1演技')

    const undoBtn = await screen.findByRole('button', { name: '元に戻す' })
    expect(undoBtn.closest('.toast.undo-warning')).toBeTruthy()
    fireEvent.click(undoBtn)
    await waitFor(() => expect(historyRequests()).toHaveLength(1))
    expect(historyRequests()[0][0].set).toEqual({
      reading: '今の読み', style_caption: '今の演技', ref_set_name: '明るい演技用',
      voice_caption: '今の声質', speed: 1.2, seed: 99, cfg_override_json: { text: 4 },
    })
    await waitFor(() => expect((document.getElementById('f-reading') as HTMLTextAreaElement).value).toBe('今の読み'))
    await historyClick('redo')
    await waitFor(() => expect((document.getElementById('f-reading') as HTMLTextAreaElement).value).toBe('t1の元の読み'))
    await historyClick('undo')

    // 2. Old take t002 (without line_detail): skips reading, warns user, overwrites other fields, and undoes cleanly.
    fireEvent.click(screen.getAllByRole('menuitem', { name: 'このテイクの生成条件で、「セリフの詳細」を上書きする' })[0])
    await waitFor(() => expect(sent('PATCH', '/lines/l1')).toHaveLength(2))
    expect(sent('PATCH', '/lines/l1')[1].body).toEqual({
      style_caption: '古い演技', ref_set_name: 'ふだん用', voice_caption: '古い声質',
      speed: 0.9, seed: 555, cfg_override_json: { style: 6.5 },
    })
    expect('reading' in (sent('PATCH', '/lines/l1')[1].body as object)).toBe(false)
    expect(await screen.findByText('このテイクには読み上げの元の文の記録がないため、読み上げは戻せません。ほかの項目を上書きしました')).toBeTruthy()
    expect((document.getElementById('f-reading') as HTMLTextAreaElement).value).toBe('今の読み')
    expect((document.getElementById('f-style') as HTMLTextAreaElement).value).toBe('古い演技')

    fireEvent.click(screen.getByRole('button', { name: '元に戻す' }))
    await waitFor(() => expect(historyRequests()).toHaveLength(4))
    await waitFor(() => expect((document.getElementById('f-style') as HTMLTextAreaElement).value).toBe('今の演技'))
  })

  it('inserts tags from LineDetail and RereadDialog TagPickers while keeping Ruby intact (H-4, Q-17)', async () => {
    lines[0] = line({ ...lines[0], reading: 'おはよう世界' })
    await open()
    await screen.findByRole('list', { name: 'テイク' })

    // Q-17: short acting-instruction note appears under the delivery field
    expect(screen.getByText('演技指示だけでは効きにくいことがあります。読み上げの先頭にタグ（例：[cheerful]）を入れると効きやすくなります')).toBeTruthy()

    // H-4 in LineDetail: TagPicker menu inserts at selection and opens TagSheet
    const reading = document.getElementById('f-reading') as HTMLTextAreaElement
    reading.focus()
    reading.setSelectionRange(4, 6)
    const tagBtn = screen.getByRole('button', { name: 'タグ' })
    expect(tagBtn.textContent).toContain('タグ')
    fireEvent.click(screen.getByRole('menuitem', { name: /<whisper>…<\/whisper>/ }))
    await waitFor(() => expect(reading.value).toBe('おはよう<whisper>世界</whisper>'))

    // Open TagSheet from LineDetail's TagPicker and insert a free-form tag at the start
    fireEvent.click(screen.getByRole('menuitem', { name: 'タグの早見表を開く…' }))
    const sheet = document.querySelector('dialog.tag-sheet') as HTMLDialogElement
    expect(sheet).toBeTruthy()
    reading.focus()
    reading.setSelectionRange(0, 0)
    fireEvent.change(within(sheet).getByRole('searchbox'), { target: { value: 'cheerful' } })
    fireEvent.click(within(sheet).getAllByRole('button', { name: '差し込む' })[0])
    await waitFor(() => expect(reading.value).toBe('[cheerful]おはよう<whisper>世界</whisper>'))
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(document.querySelector('dialog.tag-sheet')).toBeNull()

    // Ruby button still works
    reading.setSelectionRange(reading.value.length, reading.value.length)
    fireEvent.click(screen.getByRole('button', { name: 'ルビ' }))
    expect(reading.value).toContain('｜《よみ》')

    // H-4 in RereadDialog: TagPicker inserts tag and Esc closes TagSheet without closing RereadDialog
    const rereadItems = screen.getAllByRole('menuitem', { name: '読みを直して作り直す…' })
    fireEvent.click(rereadItems[0])
    const dialog = document.querySelector('dialog[open]') as HTMLElement
    const rereadArea = within(dialog).getByLabelText('読み上げ') as HTMLTextAreaElement
    rereadArea.focus()
    rereadArea.setSelectionRange(0, 0)
    fireEvent.click(within(dialog).getByRole('menuitem', { name: /\[pause\]/ }))
    await waitFor(() => expect(rereadArea.value.startsWith('[pause]')).toBe(true))

    fireEvent.click(within(dialog).getByRole('menuitem', { name: 'タグの早見表を開く…' }))
    expect(dialog.querySelector('dialog.tag-sheet')).toBeTruthy()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(dialog.querySelector('dialog.tag-sheet')).toBeNull()
    expect(document.querySelector('dialog[open]')).toBe(dialog)
  })

  it('keeps speaker avatar, name input, and dropdown toggle in one horizontal row with or without an image (Q-4)', async () => {
    lines[0] = line({
      ...lines[0],
      speaker: 'あかり',
      character: { slug: 'akari', image: true, image_url: '/api/v1/characters/akari/image', voice_mode: 'reference' },
    })
    lines[1] = line({ ...lines[1], speaker: 'うき', character: null })
    await open()

    // Registered speaker with image (the avatar can come in after the first draw, so wait for it)
    const speakerBox1 = await waitFor(() => {
      const box = document.querySelector('.combo-box.speaker-field.line-speaker-field') as HTMLElement
      expect(Array.from(box.children).some((el) => el.classList.contains('speaker-avatar') && el.querySelector('img'))).toBe(true)
      return box
    })
    const directChildren1 = Array.from(speakerBox1.children)
    expect(directChildren1.some((el) => el.id === 'f-speaker' && el.tagName === 'INPUT')).toBe(true)
    expect(directChildren1.some((el) => el.classList.contains('combo-toggle') && el.tagName === 'BUTTON')).toBe(true)

    // Unregistered speaker without image keeps the same horizontal structure + register button alongside
    const row2 = screen.getAllByRole('row').find((r) => r.getAttribute('data-line-id') === 'l2')!
    fireEvent.click(row2)
    await waitFor(() => expect((document.getElementById('f-speaker') as HTMLInputElement).value).toBe('うき'))
    const speakerBox2 = document.querySelector('.combo-box.speaker-field.line-speaker-field') as HTMLElement
    expect(speakerBox2).toBeTruthy()
    const directChildren2 = Array.from(speakerBox2.children)
    expect(directChildren2.some((el) => el.classList.contains('speaker-avatar') && !el.querySelector('img'))).toBe(true)
    expect(directChildren2.some((el) => el.id === 'f-speaker' && el.tagName === 'INPUT')).toBe(true)
    expect(directChildren2.some((el) => el.classList.contains('combo-toggle') && el.tagName === 'BUTTON')).toBe(true)
    expect(speakerBox2.parentElement?.classList.contains('speaker-registration-field')).toBe(true)
  })
})
