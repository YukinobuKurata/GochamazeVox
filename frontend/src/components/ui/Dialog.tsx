import { useEffect, useRef, type ReactNode } from 'react'

type DialogProps = { open: boolean; onClose: () => void; title: string; subtitle?: ReactNode; children: ReactNode; footer?: ReactNode; wide?: boolean; label?: string }

/**
 * Modal dialog on the native <dialog> element: focus trap, Escape and the backdrop come from the browser.
 * A click outside does not close it (Q-11a): a stray click must not throw away what was typed. Escape still closes.
 */
export function Dialog({ open, onClose, title, subtitle, children, footer, wide, label }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])
  if (!open) return <dialog ref={ref} />
  return (
    <dialog ref={ref} className={wide ? 'wide' : undefined} aria-label={label ?? title} onClose={onClose}>
      <div className="dhead"><h2>{title}</h2>{subtitle && <div className="sub">{subtitle}</div>}</div>
      <div className="dbody">{children}</div>
      {footer && <div className="dfoot">{footer}</div>}
    </dialog>
  )
}
