import { useEffect, useId, useRef, useState, type DragEvent, type HTMLAttributes, type ReactNode } from 'react'

/** Lower-cased for a forgiving "contains" match in the left-column search boxes (docs/STAGE_S.md S-2b, S-3c). */
export const normalizeQuery = (text: string) => text.trim().toLocaleLowerCase()
export const matchesQuery = (name: string, query: string) => !query || name.toLocaleLowerCase().includes(query)

function readOpen(key: string): Record<string, boolean> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key) ?? '{}')
    return value && typeof value === 'object' ? value as Record<string, boolean> : {}
  } catch {
    return {}
  }
}

/**
 * Open and closed sections of a left column, remembered in localStorage under `storageKey`.
 * While searching, every section starts open again and closing one lasts only for that search,
 * so the remembered state is the one the person chose without a search.
 */
export function useSections(storageKey: string, query: string) {
  const [stored, setStored] = useState(() => readOpen(storageKey))
  const [searching, setSearching] = useState<Record<string, boolean>>({})
  useEffect(() => { setSearching({}) }, [query])
  const isOpen = (id: string) => query ? searching[id] ?? true : stored[id] ?? true
  const setOpen = (id: string, open: boolean) => {
    if (query) {
      setSearching((value) => ({ ...value, [id]: open }))
      return
    }
    setStored((value) => {
      if ((value[id] ?? true) === open) return value
      const next = { ...value, [id]: open }
      try { localStorage.setItem(storageKey, JSON.stringify(next)) } catch { /* the choice is kept for this visit only */ }
      return next
    })
  }
  return { isOpen, setOpen }
}

/**
 * One collapsible section of a left column. The head row is a disclosure button (`aria-expanded`) with the title and
 * count, plus optional actions such as 「⋯」 next to it; a native `details` cannot hold buttons in its summary.
 * The head row stays at the top of the column while its section scrolls by.
 */
export function SideSection({ title, count, open, onToggle, actions, children, className, grip, headProps, onDragHold }: {
  title: ReactNode
  count: number
  open: boolean
  onToggle: (open: boolean) => void
  actions?: ReactNode
  children: ReactNode
  className?: string
  /** A drag handle before the title, when the sections themselves can be reordered. */
  grip?: ReactNode
  /** Drag and drop on the head row (dropping into the section, opening it while dragging). */
  headProps?: HTMLAttributes<HTMLDivElement> & { 'data-drop'?: string; 'data-entry-target'?: string }
  /** Called when something dragged stays over the head row for a moment (used to open a closed section). */
  onDragHold?: () => void
}) {
  const id = useId()
  // The browser reports leaving the head row also when the pointer only moves onto the button inside it, so count
  // enters and leaves and wait until the pointer has really left (Q-11d).
  const depth = useRef(0)
  const timer = useRef(0)
  const hold = useRef(onDragHold)
  hold.current = onDragHold
  const stop = () => { depth.current = 0; window.clearTimeout(timer.current) }
  useEffect(() => stop, [])
  const enter = (event: DragEvent<HTMLDivElement>) => {
    headProps?.onDragEnter?.(event)
    depth.current += 1
    if (depth.current === 1 && hold.current) {
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(() => hold.current?.(), 600)
    }
  }
  const leave = (event: DragEvent<HTMLDivElement>) => {
    headProps?.onDragLeave?.(event)
    depth.current = Math.max(0, depth.current - 1)
    if (!depth.current) window.clearTimeout(timer.current)
  }
  return <section className={`side-section${className ? ` ${className}` : ''}`} aria-labelledby={`${id}-title`}>
    <div className="side-section-head" {...headProps} onDragEnter={enter} onDragLeave={leave}
      onDrop={(event) => { stop(); headProps?.onDrop?.(event) }}>
      {grip}
      <button type="button" className="side-section-toggle" aria-expanded={open} aria-controls={`${id}-body`}
        onClick={() => onToggle(!open)}>
        <span id={`${id}-title`} className="side-section-title">{title}</span>
        {/* The count tells what a closed section holds; an open one shows it (decided 2026-12-11, plan A). */}
        {!open && <span className="side-count">（{count}）</span>}
      </button>
      {actions}
    </div>
    <div id={`${id}-body`} className="side-section-body" hidden={!open}>{children}</div>
  </section>
}

/** The search box at the top of a left column. */
export function SideSearch({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return <div className="side-search" role="search">
    <input type="search" autoComplete="off" aria-label={label} placeholder={label} value={value}
      onChange={(event) => onChange(event.target.value)} />
  </div>
}
