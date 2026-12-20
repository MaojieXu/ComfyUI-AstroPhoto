import { expect, it, vi } from 'vitest'
import { observeTitleCommits } from './canvasCache'

it('observes title submissions on Enter and blur without observing parameter edits', () => {
  const root = document.implementation.createHTMLDocument()
  const input = root.body.appendChild(document.createElement('input'))
  const schedule = vi.fn()
  observeTitleCommits(root, schedule)
  input.dispatchEvent(new FocusEvent('blur'))
  input.className = 'editable-text'
  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'a' }))
  expect(schedule).not.toHaveBeenCalled()
  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }))
  input.dispatchEvent(new FocusEvent('blur'))
  expect(schedule).toHaveBeenCalledTimes(2)
})
