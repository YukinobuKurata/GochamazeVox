/** The browser supports an invoker source while our DOM types still declare no arguments. */
export function showAnchoredPopover(element: HTMLElement | null, source: HTMLElement | null) {
  const popover = element as (HTMLElement & { showPopover(options: { source: HTMLElement }): void }) | null
  if (source) popover?.showPopover?.({ source })
  else element?.showPopover?.()
}
