import type { ColorMode } from '../api/settings'

/**
 * The override is the <meta name="color-scheme"> content; styles/app.css maps it back to the
 * color-scheme property, so light-dark() follows it. "system" removes the stored value.
 */
export function applyColorMode(mode: ColorMode): void {
  const meta = document.querySelector('meta[name="color-scheme"]')
  meta?.setAttribute('content', mode === 'system' ? 'light dark' : mode)
  try {
    if (mode === 'system') localStorage.removeItem('color-scheme')
    else localStorage.setItem('color-scheme', mode)
  } catch {
    /* the mode is still applied when storage is blocked */
  }
}
