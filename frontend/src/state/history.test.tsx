import { describe, expect, it } from 'vitest'
import { createHistoryStore, historyChanges } from './history'

describe('project history', () => {
  it('keeps the last 50 entries and clears redo only for the project being edited', () => {
    const store = createHistoryStore()
    const add = (project: string, id: number) => store.record(
      project, { key: 'work.history.action.detail', params: { id } },
      historyChanges('line', String(id), { text: 'before' }, { text: 'after' }),
    )!
    const second = add('p2', 100)
    store.settle('p2', 'undo', second, true)
    for (let id = 1; id <= 51; id++) add('p1', id)
    expect(store.get('p1').undo).toHaveLength(50)
    expect(store.get('p1').undo[0].label.params.id).toBe(2)
    const last = store.get('p1').undo.at(-1)!
    store.settle('p1', 'undo', last, true)
    expect(store.get('p1').redo).toEqual([last])
    add('p1', 52)
    expect(store.get('p1').redo).toEqual([])
    expect(store.get('p2').redo).toEqual([second])
    expect(createHistoryStore().get('p1').undo).toEqual([])
  })

  it('omits unchanged fields, including JSON objects with a different key order', () => {
    expect(historyChanges('line', '1',
      { text: 'old', cfg_override_json: { style: 5, text: 3 }, seed: null },
      { text: 'new', cfg_override_json: { text: 3, style: 5 }, seed: null },
    )).toEqual([{ target: 'line', id: '1', expect: { text: 'old' }, set: { text: 'new' } }])
  })
})
