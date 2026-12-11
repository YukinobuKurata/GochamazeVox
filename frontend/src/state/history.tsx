import { useEffect } from 'react'
import type { HistoryChange, HistoryValues, Line } from '../api/work'
import type { MessageKey } from '../i18n'

export type HistoryDirection = 'undo' | 'redo'
export type HistoryLabel = {
  key: Extract<MessageKey, `work.history.action.${string}`>
  params: Record<string, string | number>
}
export type HistoryEntry = {
  label: HistoryLabel
  redo: HistoryChange[]
  undo: HistoryChange[]
}
type Stacks = Record<HistoryDirection, HistoryEntry[]>
const EMPTY: Stacks = { undo: [], redo: [] }
const LIMIT = 50

/** Owned by the app instance so navigation can unmount the work screen without losing history. */
export function createHistoryStore() {
  let snapshot = { stacks: new Map<string, Stacks>(), applying: false }
  const listeners = new Set<() => void>()
  const get = (projectId: string) => snapshot.stacks.get(projectId) ?? EMPTY
  const update = (next: typeof snapshot) => {
    snapshot = next
    listeners.forEach((listener) => listener())
  }
  const publish = (projectId: string, stacks: Stacks) => update({ ...snapshot, stacks: new Map(snapshot.stacks).set(projectId, stacks) })
  return {
    get,
    getSnapshot: () => snapshot,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => { listeners.delete(listener) }
    },
    startApply() {
      if (snapshot.applying) return false
      update({ ...snapshot, applying: true })
      return true
    },
    finishApply() {
      update({ ...snapshot, applying: false })
    },
    record(projectId: string, label: HistoryLabel, changes: HistoryChange[]): HistoryEntry | undefined {
      if (!changes.length) return
      const entry = {
        label,
        redo: changes,
        undo: changes.map((change) => ({ ...change, expect: change.set, set: change.expect })),
      }
      publish(projectId, { undo: [...get(projectId).undo, entry].slice(-LIMIT), redo: [] })
      return entry
    },
    settle(projectId: string, direction: HistoryDirection, entry: HistoryEntry, applied: boolean) {
      const current = get(projectId)
      if (!current[direction].includes(entry)) return
      const opposite = direction === 'undo' ? 'redo' : 'undo'
      publish(projectId, {
        ...current,
        [direction]: current[direction].filter((item) => item !== entry),
        ...(applied ? { [opposite]: [...current[opposite], entry] } : {}),
      })
    },
  }
}

export type HistoryStore = ReturnType<typeof createHistoryStore>

function sameValue(before: unknown, after: unknown) {
  if (Object.is(before, after)) return true
  if (!before || !after || typeof before !== 'object' || typeof after !== 'object') return false
  const values = after as Record<string, unknown>
  const entries = Object.entries(before)
  return entries.length === Object.keys(values).length && entries.every(([key, value]) => Object.is(value, values[key]))
}

/** Produce a redo change from the before/after values of fields actually changed by the UI. */
export function historyChanges(target: HistoryChange['target'], id: string, before: HistoryValues, after: HistoryValues): HistoryChange[] {
  const fields = Object.keys(after).filter((key) => !sameValue(before[key], after[key]))
  if (!fields.length) return []
  const pick = (values: HistoryValues) => Object.fromEntries(fields.map((key) => [key, values[key]]))
  return [{ target, id, expect: pick(before), set: pick(after) }]
}

export function lineHistoryChanges(line: Line, changes: HistoryValues): HistoryChange[] {
  const current: HistoryValues = { ...line, cfg_override_json: line.cfg_override }
  return historyChanges('line', line.id, current, changes)
}

/** Match LineService._validate's newline handling and Python str.strip(). */
export function savedLineValues(changes: HistoryValues): HistoryValues {
  return Object.fromEntries(Object.entries(changes).map(([key, value]) => [
    key,
    typeof value === 'string' ? value.replaceAll('\r\n', '\n').replace(/^[\p{White_Space}\u001c-\u001f]+|[\p{White_Space}\u001c-\u001f]+$/gu, '') : value,
  ]))
}

export function useHistoryShortcuts(enabled: boolean, apply: (direction: HistoryDirection) => Promise<void>, dialogPending: boolean) {
  useEffect(() => {
    if (!enabled) return
    const keydown = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.isComposing || !event.ctrlKey || event.altKey || event.metaKey) return
      const key = event.key.toLowerCase()
      if (key !== 'z' && (key !== 'y' || event.shiftKey)) return
      const target = event.target instanceof Element ? event.target : null
      if (target?.closest('input, textarea, select, [contenteditable]')) return
      // Chromium can still undo text in the previously focused field after that field loses focus.
      event.preventDefault()
      if (dialogPending || target?.closest('[role="menu"], [role="dialog"]') ||
          document.querySelector('dialog[open], [aria-haspopup="menu"][aria-expanded="true"]') ||
          (globalThis.CSS?.supports?.('selector(:popover-open)') && document.querySelector('[popover]:popover-open'))) return
      if (!event.repeat) void apply(key === 'y' || event.shiftKey ? 'redo' : 'undo')
    }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [apply, dialogPending, enabled])
}
