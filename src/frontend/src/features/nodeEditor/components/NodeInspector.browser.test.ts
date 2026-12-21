import { createApp, h, reactive } from 'vue'
import { expect, it, onTestFinished, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import type { ViewProps } from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import '@/styles/index.css'
import NodeInspector from './NodeInspector.vue'

it.each([480, 960, 1440])('fits parameter rows and keeps the view when comparing at %i px', async width => {
  const { innerWidth, innerHeight } = window
  await page.viewport(width, 820)
  const root = document.body.appendChild(document.createElement('div'))
  const image = { url: document.createElement('canvas').toDataURL(), width: 300, height: 150,
    original: [300, 150] as [number, number], generation: 1, formal: false, independent: false }
  const write = vi.fn()
  const beginSlider = vi.fn()
  const endSlider = vi.fn()
  const view = reactive<ViewProps>({
    title: 'Test', zh: false, viewerId: '0', disabled: false, subgraph: false,
    fields: [{ kind: 'slider', id: 'black', label: 'Black point', min: 0, max: 1, step: .0001,
      value: .0137, default: 0, disabled: false }],
    actions: { expand() {}, inspect() {}, select() {}, compare() {}, frame() {}, display() {}, native() {},
      refresh() {}, reset() {}, write, beginSlider, endSlider },
    state: { inspector: true, expanded: true, sources: [], selected: 0, comparison: -1,
      frame: 0, count: 1, mode: 'none', linked: true, busy: false, stale: false, status: '',
      image, before: { ...image } },
  })
  const app = createApp(() => h(NodeInspector, { view, canReset: true, resetLabel: 'Reset', status: '' }))
  app.use(createFrontendI18n('en')).mount(root)
  onTestFinished(async () => { app.unmount(); root.remove(); await page.viewport(innerWidth, innerHeight) })
  const dialog = document.querySelector<HTMLDialogElement>('dialog.image-inspector')!
  const params = dialog.querySelector<HTMLElement>('.parameters')!
  await expect.poll(() => params.clientWidth).toBeGreaterThan(160)
  expect(params.scrollWidth).toBeLessThanOrEqual(params.clientWidth + 1)
  const input = params.querySelector<HTMLInputElement>('input:not([type=hidden])')!
  expect(input.value).toBe('0.0137')
  const track = params.querySelector<HTMLElement>('[data-slot="slider-track"]')!
  await userEvent.click(track)
  expect(beginSlider).toHaveBeenCalledOnce()
  expect(endSlider).toHaveBeenCalledOnce()
  expect(write).toHaveBeenCalled()
  await userEvent.dblClick(params.querySelector('label')!)
  expect(write).toHaveBeenLastCalledWith('black', 0)
  const stage = dialog.querySelector<HTMLElement>('.stage')!
  stage.dispatchEvent(new WheelEvent('wheel', { deltaY: -1, bubbles: true }))
  await page.getByRole('button', { name: 'Wipe' }).click()
  const handle = dialog.querySelector<HTMLElement>('.wipe-handle')!
  handle.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
  await expect.poll(() => handle.getAttribute('aria-valuenow')).not.toBe('50')
  await userEvent.dblClick(handle)
  expect(handle.getAttribute('aria-valuenow')).toBe('50')
  await page.getByRole('button', { name: 'Single', exact: true }).click()
  expect(dialog.querySelectorAll('.pane')).toHaveLength(1)
  expect(dialog.textContent).toContain('112%')
  await page.getByRole('button', { name: 'Side by side' }).click()
  expect(dialog.querySelectorAll('.pane')).toHaveLength(2)
  view.state.before = { ...image, independent: true }
  await expect.element(page.getByRole('button', { name: 'Wipe' })).toBeDisabled()
})
