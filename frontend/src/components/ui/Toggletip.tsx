import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

/** The small "?" next to a heading (decision 25-32): shows its text on hover, focus or press. */
export function Toggletip({ label, children }: { label: string; children: ReactNode }) {
  const id = useId()
  const pop = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const [pinned, setPinned] = useState(false)
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const element = pop.current
    if (!element) return
    const want = pinned || open
    let shown = false
    try { shown = element.matches(':popover-open') } catch { /* no popover support */ }
    // ``source`` makes the button the anchor even when the popover is opened from script.
    if (want && !shown) { try { (element as HTMLElement & { showPopover: (o?: object) => void }).showPopover({ source: button.current }) } catch { element.showPopover?.() } }
    if (!want && shown) element.hidePopover?.()
  }, [pinned, open])
  return (
    <>
      <button ref={button} type="button" className="qbtn" aria-label={label} aria-expanded={pinned || open} aria-controls={id} popoverTarget={id} popoverTargetAction="show"
        onMouseEnter={() => setOpen(true)} onMouseLeave={() => setOpen(false)} onFocus={() => setOpen(true)} onBlur={() => { setOpen(false); setPinned(false) }}
        onClick={(event) => { event.preventDefault(); setPinned((v) => !v) }} onKeyDown={(event) => { if (event.key === 'Escape') { setPinned(false); setOpen(false) } }}>?</button>
      <div ref={pop} id={id} className="hint-pop" popover="manual" role="tooltip">{children}</div>
    </>
  )
}
