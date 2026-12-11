import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { showAnchoredPopover } from './popover'

type Option = {
  value: string
  label?: ReactNode
  /**
   * Heading of the part of the list the option belongs to (docs/STAGE_S.md S-3e). With sections, the list opens grouped
   * under its headings until the person types; typing filters as before.
   */
  section?: string
}
type ComboBoxProps = {
  id: string
  label: string
  value: string
  onChange: (value: string) => void
  options: Option[]
  toggleLabel: string
  emptyLabel?: string
  className?: string
  leading?: ReactNode
  actions?: ReactNode
  placeholder?: string
  describedBy?: string
  invalid?: boolean
  numeric?: boolean
  disabled?: boolean
}

/** An editable field whose suggestions keep DOM focus on the input during keyboard navigation. */
export function ComboBox({
  id, label, value, onChange, options, toggleLabel, emptyLabel, className,
  leading, actions, placeholder, describedBy, invalid, numeric = false, disabled = false,
}: ComboBoxProps) {
  const listId = useId()
  const root = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const popup = useRef<HTMLDivElement>(null)
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const [typed, setTyped] = useState(false)
  const grouped = !typed && options.some((option) => option.section !== undefined)
  const query = numeric || grouped ? '' : value.trim().toLocaleLowerCase()
  const prefix: Option[] = []
  const contains: Option[] = []
  const other: Option[] = []
  for (const option of options) {
    const name = option.value.toLocaleLowerCase()
    if (name.startsWith(query)) prefix.push(option)
    else if (name.includes(query)) contains.push(option)
    else other.push(option)
  }
  const sorted = [...prefix, ...contains, ...other]
  const separator = prefix.length + contains.length
  const optionId = (index: number) => `${listId}-${index}`
  const close = () => { setOpen(false); setActive(-1); setTyped(false) }
  const choose = (option: Option) => {
    onChange(option.value)
    close()
    input.current?.focus()
  }

  useEffect(() => {
    const element = popup.current
    if (!element || !open) return
    showAnchoredPopover(element, root.current)
    const dismiss = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) close()
    }
    document.addEventListener('pointerdown', dismiss)
    return () => {
      element.hidePopover?.()
      document.removeEventListener('pointerdown', dismiss)
    }
  }, [open])

  useEffect(() => {
    if (open && active >= 0) document.getElementById(`${listId}-${active}`)?.scrollIntoView?.({ block: 'nearest' })
  }, [open, active, listId])

  const keyboard = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.nativeEvent.isComposing || event.keyCode === 229 || event.ctrlKey || event.metaKey || event.shiftKey) return
    if (event.key === 'Escape' && open) {
      event.preventDefault()
      close()
    } else if (event.key === 'Enter' && open && sorted[active]) {
      event.preventDefault()
      choose(sorted[active])
    } else if ((!numeric || open) && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
      event.preventDefault()
      setOpen(true)
      setActive((index) => event.key === 'ArrowDown'
        ? Math.min(index + 1, sorted.length - 1)
        : index === -1 ? sorted.length - 1 : Math.max(0, index - 1))
    }
  }

  return <div className={`combo-box ${className ?? ''}`} ref={root}
    onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) close() }}
    onKeyDown={(event) => {
      if (event.key === 'Escape' && !event.defaultPrevented && open && event.target !== input.current) close()
    }}>
    {leading}
    <input ref={input} id={id} className="grow" type="text" inputMode={numeric ? 'numeric' : undefined}
      role="combobox" aria-label={label} aria-autocomplete={numeric ? 'none' : 'list'} aria-expanded={open} aria-controls={listId}
      aria-activedescendant={open && sorted[active] ? optionId(active) : undefined}
      autoComplete="off" aria-describedby={describedBy} aria-invalid={invalid || undefined}
      value={value} placeholder={placeholder} disabled={disabled} onClick={() => { if (!numeric) setOpen(true) }} onKeyDown={keyboard}
      onChange={(event) => { onChange(event.target.value); setActive(-1); setTyped(true); if (!numeric) setOpen(true) }} />
    {actions}
    <button className="btn small combo-toggle" type="button" tabIndex={numeric ? 0 : -1}
      aria-label={toggleLabel} aria-expanded={open} aria-controls={listId} aria-haspopup="listbox" disabled={disabled}
      onClick={() => { if (open) close(); else { input.current?.focus(); setOpen(true) } }}>▾</button>
    <div ref={popup} id={listId} role="listbox" aria-label={label} hidden={!open}
      className="combo-options" popover="manual" onMouseDown={(event) => event.preventDefault()}>
      {sorted.length === 0 && <div role="option" aria-disabled="true">{emptyLabel}</div>}
      {grouped
        ? sectionsOf(sorted).map(({ section, items }) => <div key={section} role="group" aria-label={section}>
          <div className="combo-section" aria-hidden="true">{section}</div>
          {items.map(({ option, index }) => <div key={`${index}-${option.value}`} id={optionId(index)} role="option"
            aria-selected={active === index} onClick={() => choose(option)}>{option.label ?? option.value}</div>)}
        </div>)
        : sorted.map((option, index) => <div key={`${index}-${option.value}`} id={optionId(index)} role="option"
          aria-selected={active === index}
          className={separator > 0 && index === separator ? 'combo-other' : undefined}
          onClick={() => choose(option)}>{option.label ?? option.value}</div>)}
    </div>
  </div>
}

/** Consecutive options under the same heading, keeping each option's place in the whole list for keyboard moves. */
function sectionsOf(options: Option[]) {
  const sections: { section: string; items: { option: Option; index: number }[] }[] = []
  options.forEach((option, index) => {
    const section = option.section ?? ''
    const last = sections.at(-1)
    if (last && last.section === section) last.items.push({ option, index })
    else sections.push({ section, items: [{ option, index }] })
  })
  return sections
}
