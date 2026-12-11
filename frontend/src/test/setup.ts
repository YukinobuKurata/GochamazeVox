import { afterEach } from 'vitest'
import { cleanup } from '@testing-library/react'

// index.html is not loaded in tests, so provide the <meta> that it carries.
const meta = document.createElement('meta')
meta.name = 'color-scheme'
meta.content = 'light dark'
document.head.append(meta)

// jsdom lacks these browser features; the work screen uses them.
class ResizeObserverStub { observe() {} unobserve() {} disconnect() {} }
;(globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = ResizeObserverStub
class EventSourceStub { addEventListener() {} removeEventListener() {} close() {} }
;(globalThis as unknown as { EventSource: unknown }).EventSource = EventSourceStub
HTMLMediaElement.prototype.play = function () { return Promise.resolve() }
HTMLMediaElement.prototype.pause = function () {}
HTMLMediaElement.prototype.load = function () {}
HTMLElement.prototype.showPopover = function () {
  if (this.tagName === 'DIALOG') this.style.display = 'flex'
}
HTMLElement.prototype.hidePopover = function () {
  if (this.tagName === 'DIALOG') this.style.display = ''
}
HTMLDialogElement.prototype.showModal = function () { this.setAttribute('open', '') }
HTMLDialogElement.prototype.close = function () { this.removeAttribute('open') }

afterEach(() => {
  cleanup()
  document.documentElement.lang = 'ja'
  document.querySelector('meta[name="color-scheme"]')?.setAttribute('content', 'light dark')
  try {
    localStorage.clear()
    sessionStorage.clear()
  } catch {
    /* ignore */
  }
})
