import { describe, expect, it } from 'vitest'
import { en } from './en'
import { ja } from './ja'
import { translate } from './index'

describe('translation files', () => {
  it('have the same keys', () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(ja).sort())
  })

  it('never use wording that docs/GLOSSARY.md says to avoid', () => {
    const avoid = ['シートに反映', 'シートから更新', 'ツールの値', '候補', 'キャプション', 'クイック生成']
    for (const text of Object.values(ja)) {
      for (const word of avoid) expect(text).not.toContain(word)
    }
  })

  it('fills in values', () => {
    expect(translate('ja', 'app.name')).toBe('GochamazeVox')
  })
})
