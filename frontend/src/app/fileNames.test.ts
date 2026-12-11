import { describe, expect, it } from 'vitest'
import { timestampSuffix } from './fileNames'

describe('timestampSuffix', () => {
  it('writes a four-digit year, month, day, hour, minute and second in local time', () => {
    expect(timestampSuffix(new Date(2026, 11, 10, 17, 38, 25))).toBe('_20261210_173825')
    expect(timestampSuffix(new Date(2027, 0, 2, 3, 4, 5))).toBe('_20270102_030405')
  })
})
