import type { Line } from '../api/work'

export type StatusFilter = 'all' | 'stale' | 'no_good' | 'not_adopted' | 'unsynced' | 'hide_skip'
export type SortKey = 'script' | 'id' | 'speaker' | 'status' | 'duration'
export type Filters = {
  speakers: string[]
  status: StatusFilter
  column: { name: string; value: string } | null
  sort: SortKey
}
export const DEFAULT_FILTERS: Filters = { speakers: [], status: 'all', column: null, sort: 'script' }

/** Decision 7-3: a line with no take rated 3 or more and no adopted take has no good take yet. */
export const hasNoGoodTake = (line: Line) => !line.adopted_take_id && (line.best_rating ?? 0) < 3

export function statusRank(line: Line): number {
  if (line.generating) return 0
  if (!line.generate) return 5
  if (line.stale.length) return 1
  if (line.takes === 0) return 2
  if (!line.adopted_take_id) return 3
  return 4
}

export function matchesStatus(line: Line, status: StatusFilter): boolean {
  switch (status) {
    case 'stale': return line.stale.length > 0
    case 'no_good': return line.generate && hasNoGoodTake(line)
    case 'not_adopted': return line.generate && !line.adopted_take_id
    case 'unsynced': return line.unsynced.length > 0
    case 'hide_skip': return line.generate
    default: return true
  }
}

const idNumber = (id: string) => (/^\d+$/.test(id) ? Number(id) : Number.POSITIVE_INFINITY)

export function visibleLines(lines: Line[], f: Filters): Line[] {
  let out = lines.filter((l) => matchesStatus(l, f.status))
  if (f.speakers.length) out = out.filter((l) => f.speakers.includes(l.speaker))
  if (f.column && f.column.value.trim()) {
    const wanted = f.column.value.trim().toLowerCase()
    out = out.filter((l) => l.passthrough.some(([name, value]) => name === f.column!.name && value.toLowerCase().includes(wanted)))
  }
  if (f.sort === 'script') return out
  const sorted = [...out]
  const by: Record<Exclude<SortKey, 'script'>, (a: Line, b: Line) => number> = {
    id: (a, b) => idNumber(a.source_id) - idNumber(b.source_id) || a.source_id.localeCompare(b.source_id),
    speaker: (a, b) => a.speaker.localeCompare(b.speaker, 'ja'),
    status: (a, b) => statusRank(a) - statusRank(b),
    duration: (a, b) => (b.duration ?? -1) - (a.duration ?? -1),
  }
  return sorted.sort(by[f.sort])
}

export const passthroughColumns = (lines: Line[]): string[] => [...new Set(lines.flatMap((l) => l.passthrough.map(([name]) => name)))]
export const speakersOf = (lines: Line[]): string[] => [...new Set(lines.map((l) => l.speaker))].sort((a, b) => a.localeCompare(b, 'ja'))
