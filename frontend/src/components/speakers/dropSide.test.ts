import { describe, expect, it } from 'vitest'
import { dropSide } from './SpeakerControls'

describe('dropSide (Q-11b: where the drop line is drawn)', () => {
  const items = [{ id: 'a' }, { id: 'b' }, { id: 'c' }]
  it('draws the line above the item when moving up and below it when moving down', () => {
    expect(dropSide(items, 'b', 0)).toBe('before')
    expect(dropSide(items, 'a', 2)).toBe('after')
    expect(dropSide(items, 'b', 1)).toBeUndefined()
    expect(dropSide(items, null, 1)).toBeUndefined()
  })
})
