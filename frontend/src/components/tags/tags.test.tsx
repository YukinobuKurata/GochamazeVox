import { useRef, useState } from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { I18nProvider } from '../../i18n'
import { insertTagText, isScopedTagSpec } from './insertTag'
import {
  DELIVERY_EXAMPLES,
  FREE_TAGS,
  SCOPED_TAGS,
  TAG_CSV_URL,
  TAG_EXAMPLES_URL,
  TAG_SOURCE_COMMIT,
} from './tagData'
import { TagPicker } from './TagPicker'
import { TagSheet } from './TagSheet'

function PickerHarness({
  initial = '',
  variant = 'button',
}: {
  initial?: string
  variant?: 'button' | 'chips'
}) {
  const [value, setValue] = useState(initial)
  const ref = useRef<HTMLTextAreaElement>(null)
  return (
    <I18nProvider locale="ja">
      <textarea ref={ref} aria-label="読み上げ" value={value} onChange={(e) => setValue(e.target.value)} />
      <TagPicker targetRef={ref} value={value} onChange={setValue} variant={variant} />
    </I18nProvider>
  )
}

function MultiPickerHarness() {
  const [first, setFirst] = useState('最初の文')
  const [second, setSecond] = useState('二番目の文')
  const firstRef = useRef<HTMLTextAreaElement>(null)
  const secondRef = useRef<HTMLTextAreaElement>(null)
  return (
    <I18nProvider locale="ja">
      <textarea ref={firstRef} aria-label="読み上げ1" value={first} onChange={(e) => setFirst(e.target.value)} />
      <TagPicker targetRef={firstRef} value={first} onChange={setFirst} variant="button" />
      <textarea ref={secondRef} aria-label="読み上げ2" value={second} onChange={(e) => setSecond(e.target.value)} />
      <TagPicker targetRef={secondRef} value={second} onChange={setSecond} variant="chips" />
    </I18nProvider>
  )
}

describe('tagData (H-1)', () => {
  it('defines all 7 v5 scoped tags and 20-30 curated free-form tags', () => {
    expect(SCOPED_TAGS.map((t) => t.open)).toEqual([
      '<whisper>',
      '<emphasis>',
      '<soft>',
      '<fast>',
      '<slow>',
      '<stress>',
      '<forceful>',
    ])
    expect(SCOPED_TAGS.every((t) => isScopedTagSpec(t))).toBe(true)
    expect(FREE_TAGS.length).toBeGreaterThanOrEqual(20)
    expect(FREE_TAGS.length).toBeLessThanOrEqual(30)
    expect(FREE_TAGS.every((t) => !isScopedTagSpec(t) && t.open.startsWith('[') && t.open.endsWith(']'))).toBe(true)
  })

  it('pins the source URLs to commit 8761685 and includes the 5 delivery examples', () => {
    expect(TAG_SOURCE_COMMIT.startsWith('8761685')).toBe(true)
    expect(TAG_CSV_URL).toBe(`https://github.com/Aratako/Irodori-TTS/blob/${TAG_SOURCE_COMMIT}/docs/tags.csv`)
    expect(TAG_EXAMPLES_URL).toBe(`https://github.com/Aratako/Irodori-TTS/blob/${TAG_SOURCE_COMMIT}/docs/tag_examples.md`)
    expect(DELIVERY_EXAMPLES).toHaveLength(5)
  })
})

describe('insertTagText (H-3)', () => {
  it('inserts a free-form tag at the cursor and places the cursor after the tag', () => {
    const res = insertTagText('こんにちは世界', { open: '[pause]' }, 5, 5)
    expect(res.value).toBe('こんにちは[pause]世界')
    expect(res.cursor).toBe(5 + '[pause]'.length)
  })

  it('wraps selected text with a scoped tag and places the cursor after the closing tag', () => {
    const res = insertTagText('こんにちは世界', { open: '<whisper>', close: '</whisper>' }, 5, 7)
    expect(res.value).toBe('こんにちは<whisper>世界</whisper>')
    expect(res.cursor).toBe(5 + '<whisper>'.length + 2 + '</whisper>'.length)
  })

  it('places the cursor inside an empty scoped tag when no text is selected', () => {
    const res = insertTagText('こんにちは', { open: '<soft>', close: '</soft>' }, 2, 2)
    expect(res.value).toBe('こん<soft></soft>にちは')
    expect(res.cursor).toBe(2 + '<soft>'.length)
  })
})

describe('TagSheet (H-2, Q-17)', () => {
  let writeText: ReturnType<typeof vi.fn>

  beforeEach(() => {
    writeText = vi.fn().mockResolvedValue(undefined)
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('filters tags by search query, inserts, copies with short feedback, and shows pinned sources & notes', async () => {
    const onInsert = vi.fn()
    const onClose = vi.fn()
    render(
      <I18nProvider locale="ja">
        <TagSheet open onClose={onClose} onInsert={onInsert} />
      </I18nProvider>,
    )

    const sheet = document.querySelector('dialog.tag-sheet') as HTMLDialogElement
    expect(sheet).toBeTruthy()
    expect(sheet.getAttribute('popover')).toBe('manual')

    // Search input must disable autofill
    const search = within(sheet).getByRole('searchbox', { name: 'タグや説明で探す' }) as HTMLInputElement
    expect(search.getAttribute('autocomplete')).toBe('off')

    // Sources pinned to commit 8761685 and required closing & caution notes (24-3, Q-17)
    const links = Array.from(sheet.querySelectorAll('a')) as HTMLAnchorElement[]
    expect(links.map((a) => a.href)).toEqual([TAG_CSV_URL, TAG_EXAMPLES_URL])
    expect(sheet.textContent).toContain('上記の説明と注意は、試行の結果より')
    expect(sheet.textContent).toContain('[hushed, breathy]')
    expect(sheet.textContent).toContain('演技指示とタグは組にすると効きやすい')
    expect(sheet.textContent).toContain('参照音声グループ')

    // Filter by Japanese description
    fireEvent.change(search, { target: { value: 'ささやく' } })
    expect(within(sheet).getByText('<whisper>…</whisper>')).toBeTruthy()
    expect(within(sheet).queryByText('[laughing]')).toBeNull()

    // Insert button works
    fireEvent.click(within(sheet).getByRole('button', { name: '差し込む' }))
    expect(onInsert).toHaveBeenCalledWith(expect.objectContaining({ open: '<whisper>', close: '</whisper>' }))

    // Copy button writes to clipboard and shows short feedback on that row
    const copyBtn = within(sheet).getAllByRole('button', { name: 'コピー' })[0]
    fireEvent.click(copyBtn)
    expect(writeText).toHaveBeenCalledWith('<whisper></whisper>')
    expect(within(sheet).getByText('コピーしました')).toBeTruthy()

    // Clear search and copy a delivery example (Q-17)
    fireEvent.change(search, { target: { value: '' } })
    const examplesSec = within(sheet).getByRole('region', { name: /演技指示の例/ })
    expect(within(examplesSec).queryByRole('button', { name: '差し込む' })).toBeNull()
    const exampleCopyButtons = within(examplesSec).getAllByRole('button', { name: 'コピー' })
    expect(exampleCopyButtons).toHaveLength(10) // 5 examples * (style + reading)
    fireEvent.click(exampleCopyButtons[0])
    expect(writeText).toHaveBeenLastCalledWith(DELIVERY_EXAMPLES[0].styleJa)

    // Closes on Escape and on ✕ button
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledTimes(1)
    fireEvent.click(within(sheet).getByRole('button', { name: 'タグの早見表を閉じる' }))
    expect(onClose).toHaveBeenCalledTimes(2)
  })

  it('shows copy buttons only (no insert button) when opened without onInsert (Help mode)', () => {
    render(
      <I18nProvider locale="ja">
        <TagSheet open onClose={() => undefined} />
      </I18nProvider>,
    )
    const sheet = document.querySelector('dialog.tag-sheet') as HTMLDialogElement
    expect(within(sheet).queryByRole('button', { name: '差し込む' })).toBeNull()
    expect(within(sheet).getAllByRole('button', { name: 'コピー' }).length).toBeGreaterThan(30)
  })
})

describe('TagPicker (H-3)', () => {
  it('wraps selected text with scoped tag, restores focus, and places cursor after closing tag (button variant)', async () => {
    render(<PickerHarness initial="おはよう世界" variant="button" />)
    const area = screen.getByLabelText('読み上げ') as HTMLTextAreaElement
    area.focus()
    area.setSelectionRange(4, 6)

    const whisperItem = screen.getByRole('menuitem', { name: /<whisper>…<\/whisper>/ })
    fireEvent.click(whisperItem)

    await waitFor(() => expect(area.value).toBe('おはよう<whisper>世界</whisper>'))
    expect(document.activeElement).toBe(area)
    expect(area.selectionStart).toBe('おはよう<whisper>世界</whisper>'.length)
    expect(area.selectionEnd).toBe('おはよう<whisper>世界</whisper>'.length)
  })

  it('inserts free-form tag at cursor and opens TagSheet in chips variant', async () => {
    render(<PickerHarness initial="おはよう" variant="chips" />)
    const area = screen.getByLabelText('読み上げ') as HTMLTextAreaElement
    area.focus()
    area.setSelectionRange(0, 0)

    fireEvent.click(screen.getByRole('button', { name: '[cheerful]' }))
    await waitFor(() => expect(area.value).toBe('[cheerful]おはよう'))
    expect(document.activeElement).toBe(area)
    expect(area.selectionStart).toBe('[cheerful]'.length)

    fireEvent.click(screen.getByRole('button', { name: '早見表…' }))
    const sheet = document.querySelector('dialog.tag-sheet') as HTMLDialogElement
    expect(sheet).toBeTruthy()
    fireEvent.change(within(sheet).getByRole('searchbox'), { target: { value: 'pause' } })
    fireEvent.click(within(sheet).getAllByRole('button', { name: '差し込む' })[0])
    await waitFor(() => expect(area.value).toBe('[cheerful][pause]おはよう'))
  })

  it('inserts from an open TagSheet into whichever TagPicker reading field was last focused', async () => {
    render(<MultiPickerHarness />)
    const area1 = screen.getByLabelText('読み上げ1') as HTMLTextAreaElement
    const area2 = screen.getByLabelText('読み上げ2') as HTMLTextAreaElement

    // Open sheet from the first picker
    fireEvent.click(screen.getByRole('menuitem', { name: 'タグの早見表を開く…' }))
    const sheet = document.querySelector('dialog.tag-sheet') as HTMLDialogElement
    expect(sheet).toBeTruthy()

    // Focus the second reading field while sheet stays open
    fireEvent.focus(area2)
    area2.setSelectionRange(0, 0)

    fireEvent.change(within(sheet).getByRole('searchbox'), { target: { value: 'surprised' } })
    fireEvent.click(within(sheet).getByRole('button', { name: '差し込む' }))
    await waitFor(() => expect(area2.value).toBe('[surprised]二番目の文'))
    expect(area1.value).toBe('最初の文')
  })
})
