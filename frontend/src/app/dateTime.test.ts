import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { formatLocalDateTime } from './dateTime'

describe('formatLocalDateTime', () => {
  beforeEach(() => vi.stubEnv('TZ', 'Asia/Tokyo'))
  afterEach(() => vi.unstubAllEnvs())

  it.each(['2026-12-11T22:33:00Z', '2026-12-11T22:33:00.123+00:00'])('converts %s to local time across midnight', (iso) => {
    expect(formatLocalDateTime(iso)).toBe('2026-12-12 07:33')
  })

  it('respects the input offset and formats local midnight as 00:04', () => {
    expect(formatLocalDateTime('2026-01-01T10:04:59-05:00')).toBe('2026-01-02 00:04')
  })

  it.each(['not a timestamp', '2026-13-11T22:33:00Z', '2026-12-11T22:33:00'])('preserves %s unchanged', (value) => {
    expect(formatLocalDateTime(value)).toBe(value)
  })
})
