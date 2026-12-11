import { useEffect, useRef, type ReactNode } from 'react'

type MenuProps = {
  id: string
  /** Label of the trigger for assistive technology; the visible content is ``trigger``. */
  label: string
  trigger: ReactNode
  triggerClassName?: string
  title?: string
  children: ReactNode
  disabled?: boolean
}

/** Popover menu: the button opens it declaratively (popovertarget), the browser handles light dismiss and Escape. */
export function Menu({ id, label, trigger, triggerClassName = 'btn', title, children, disabled }: MenuProps) {
  const button = useRef<HTMLButtonElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const element = menu.current
    if (!element) return
    const sync = (event: Event) => button.current?.setAttribute('aria-expanded', String((event as ToggleEvent).newState === 'open'))
    element.addEventListener('toggle', sync)
    return () => element.removeEventListener('toggle', sync)
  }, [])
  const closeAfterClick = (event: React.MouseEvent) => {
    const target = event.target as HTMLElement
    if (target.closest('button[role="menuitem"], button.item') && !target.closest('[data-keep-open]')) menu.current?.hidePopover?.()
  }
  return (
    <>
      <button ref={button} id={`${id}-btn`} type="button" className={triggerClassName} title={title} aria-label={label} aria-haspopup="menu"
        aria-expanded="false" popoverTarget={id} popoverTargetAction="toggle" disabled={disabled}>{trigger}</button>
      <div ref={menu} id={id} className="menu" popover="auto" onClick={closeAfterClick}>
        <div {...({ focusgroup: 'menu nomemory' } as object)} role="menu" aria-labelledby={`${id}-btn`}>{children}</div>
      </div>
    </>
  )
}

export const Item = ({ onClick, children, danger, hint, disabled, checked, kind = 'radio' }: {
  onClick?: () => void; children: ReactNode; danger?: boolean; hint?: string; disabled?: boolean; checked?: boolean; kind?: 'radio' | 'checkbox'
}) => (
  <button type="button" role={checked === undefined ? 'menuitem' : kind === 'checkbox' ? 'menuitemcheckbox' : 'menuitemradio'} aria-checked={checked} className={danger ? 'danger item' : 'item'} disabled={disabled} onClick={onClick}>
    {children}{hint && <span className="hint">{hint}</span>}
  </button>
)
export const Sep = () => <hr aria-hidden="true" />
