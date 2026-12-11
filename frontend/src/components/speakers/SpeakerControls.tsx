import { useId, useRef, useState, type ReactNode } from 'react'
import { useI18n } from '../../i18n'

export function FileButton({ label, accept, disabled, multiple, directory, onFiles }: {
  label: string
  accept?: string
  disabled?: boolean
  multiple?: boolean
  directory?: boolean
  onFiles: (files: File[]) => void
}) {
  const ref = useRef<HTMLInputElement>(null)
  return <>
    <button className="btn" type="button" disabled={disabled} onClick={() => ref.current?.click()}>{label}</button>
    <input ref={ref} hidden type="file" aria-label={label} accept={accept} multiple={multiple}
      {...(directory ? { webkitdirectory: '' } : {})}
      onChange={(event) => {
        const files = Array.from(event.currentTarget.files ?? [])
        event.currentTarget.value = ''
        if (files.length) onFiles(files)
      }} />
  </>
}

export function AutoField({ label, value, onSave, type = 'text', multiline, min, max, step, pattern, required }: {
  label: string
  value: string
  onSave: (value: string) => void
  type?: 'text' | 'number'
  multiline?: boolean
  min?: number
  max?: number
  step?: number | 'any'
  pattern?: string
  required?: boolean
}) {
  const id = useId()
  const [draft, setDraft] = useState<string | null>(null)
  const save = (element: HTMLInputElement | HTMLTextAreaElement) => {
    if (draft === null || draft === value) return
    if (!element.reportValidity()) return
    onSave(draft)
  }
  return <label htmlFor={id} className="speaker-field">
    <span>{label}</span>
    {multiline
      ? <textarea id={id} autoComplete="off" rows={2} maxLength={10000} value={draft ?? value}
        onChange={(e) => setDraft(e.target.value)} onBlur={(e) => save(e.currentTarget)} />
      : <input id={id} autoComplete="off" type={type} value={draft ?? value} min={min} max={max} step={step} maxLength={200}
        pattern={pattern} required={required} onChange={(e) => setDraft(e.target.value)} onBlur={(e) => save(e.currentTarget)}
        onKeyDown={(e) => { if (e.key === 'Enter') e.currentTarget.blur() }} />}
  </label>
}

/** Where a dragged item lands next to the item under the pointer: above it when moving up, below it when moving down. */
export function dropSide(items: { id: string }[], dragged: string | null, index: number): 'before' | 'after' | undefined {
  const from = items.findIndex((item) => item.id === dragged)
  if (from < 0 || from === index) return undefined
  return from > index ? 'before' : 'after'
}

export function ReorderList<T extends { id: string }>({ items, label, onReorder, render }: {
  items: T[]
  label: string
  onReorder: (ids: string[]) => void
  render: (item: T) => ReactNode
}) {
  const { t } = useI18n()
  const dragging = useRef<string | null>(null)
  const [target, setTarget] = useState<string | null>(null)
  const move = (from: string, to: number) => {
    const ids = items.map((item) => item.id)
    const index = ids.indexOf(from)
    if (index < 0 || index === to || to < 0 || to >= ids.length) return
    ids.splice(index, 1)
    ids.splice(to, 0, from)
    onReorder(ids)
  }
  return <ul className="speaker-order" aria-label={label}>
    {items.map((item, index) => <li key={item.id} data-drop={target === item.id ? dropSide(items, dragging.current, index) : undefined}
      onDragOver={(event) => { if (dragging.current) { event.preventDefault(); event.dataTransfer.dropEffect = 'move'; setTarget(item.id) } }}
      onDrop={(event) => {
        if (!dragging.current) return
        event.preventDefault()
        move(dragging.current, index)
        dragging.current = null
        setTarget(null)
      }}>
      <button type="button" className="speaker-grip" draggable={items.length > 1} disabled={items.length < 2}
        aria-label={t('speaker.reorderItem', { label, n: index + 1 })} title={t('speaker.reorderHint')}
        onDragStart={(event) => {
          dragging.current = item.id
          event.dataTransfer.effectAllowed = 'move'
          event.dataTransfer.setData('text/plain', item.id)
        }}
        onDragEnd={() => { dragging.current = null; setTarget(null) }}
        onKeyDown={(event) => {
          if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
          event.preventDefault()
          move(item.id, index + (event.key === 'ArrowUp' ? -1 : 1))
        }}>⠿</button>
      {render(item)}
    </li>)}
  </ul>
}
