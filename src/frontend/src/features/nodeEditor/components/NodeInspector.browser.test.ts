import { createApp, h, nextTick, reactive } from 'vue'
import { expect, it, onTestFinished, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import type { ViewProps } from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import '@/styles/index.css'
import NodeInspector from './NodeInspector.vue'
import NodeView from '../NodeView.vue'

it('keeps parameter rows still while showing help and preview activity in the header', async () => {
  const root = document.body.appendChild(document.createElement('div'))
  const refreshPreview = vi.fn()
  const toggleInspector = vi.fn()
  const confirmPreviewPaint = vi.fn()
  const previewView = reactive<ViewProps>({
    title: 'Channel weights', zh: false, disabled: false, subgraph: false, viewerId: 'result',
    fields: [{
      kind: 'slider', id: 'weight', label: 'Weight', min: 0, max: 1, step: .01,
      value: .5, default: 1, disabled: false, help: {
        description: { en: 'Contribution of this channel.', zh: '通道权重。' },
        tips: [{ en: 'Compare with the previous image.', zh: '与上次图像比较。' }],
      },
    }],
    actions: { expand: vi.fn(), inspect: toggleInspector, select: vi.fn(), compare: vi.fn(), frame: vi.fn(),
      display: vi.fn(), refresh: refreshPreview, reset: vi.fn(), write: vi.fn(), confirmPreviewPaint },
    state: {
      expanded: true, inspector: true, selected: 0, comparison: -1, frame: 0, count: 1,
      sources: [{ direction: 'output', port: 'image', slot: 0, sequence: false, label: 'RGB' }],
      mode: 'none', linked: true, busy: false, stale: false, status: '',
      image: { channels: 1, pixelBytes: new Uint8Array(64), width: 8, height: 8,
        original: [8, 8], generation: 1, formal: false, independent: false },
    },
  })
  const app = createApp(() => h(NodeView, previewView))
  app.use(createFrontendI18n('en')).mount(root)
  onTestFinished(() => { app.unmount(); root.remove() })
  const inspectorDialog = document.querySelector<HTMLDialogElement>('dialog.image-inspector')!
  const track = inspectorDialog.querySelector<HTMLElement>('[data-slot="slider-track"]')!
  const inspectorHeader = inspectorDialog.querySelector<HTMLElement>('.inspector-header')!
  await expect.poll(() => track.clientWidth).toBeGreaterThan(0)
  const originalTop = track.getBoundingClientRect().top
  const helpButton = page.getByRole('button', { name: 'Help for Weight' })
  const readTooltip = () => document.querySelector<HTMLElement>('[data-testid="tooltip-text"]')
  await helpButton.hover()
  await vi.waitFor(() => expect(readTooltip()?.textContent).toBe('Contribution of this channel.\nCompare with the previous image.'))
  const tooltipLayer = readTooltip()!.closest<HTMLElement>('[data-reka-popper-content-wrapper]')!
  await expect.poll(() => Number(getComputedStyle(tooltipLayer).zIndex)).toBeGreaterThan(Number(getComputedStyle(inspectorDialog).zIndex))
  await userEvent.hover(inspectorHeader)
  await vi.waitFor(() => expect(readTooltip()).toBeNull())
  await helpButton.click()
  await vi.waitFor(() => expect(readTooltip()?.textContent).toContain('Contribution of this channel.'))
  await userEvent.keyboard('{Escape}')
  await vi.waitFor(() => expect(readTooltip()).toBeNull())
  expect(toggleInspector).not.toHaveBeenCalled()
  const startedAtMs = performance.now() - 2000
  previewView.state.busy = true
  previewView.state.stale = true
  previewView.state.previewActivity = { phase: 'computing', startedAtMs }
  await nextTick()
  expect(inspectorHeader.textContent).toContain('Computing preview')
  expect(inspectorHeader.textContent).toContain('Showing previous result')
  expect(root.textContent).toContain('Computing preview')
  expect(inspectorHeader.querySelector('.preview-progress')?.hasAttribute('aria-valuenow')).toBe(false)
  expect(track.getBoundingClientRect().top).toBe(originalTop)
  previewView.state.busy = false
  previewView.state.previewActivity = { phase: 'failed', startedAtMs }
  await page.getByRole('button', { name: 'Retry', exact: true }).click()
  expect(refreshPreview).toHaveBeenCalledOnce()
  confirmPreviewPaint.mockClear()
  previewView.state.previewActivity = { phase: 'painting', startedAtMs }
  previewView.state.image = { ...previewView.state.image!, generation: 2 }
  await nextTick()
  expect(confirmPreviewPaint).toHaveBeenCalledWith(previewView.state.image)
  previewView.state.previewActivity = { phase: 'updated', startedAtMs, elapsedMs: 2500 }
  await nextTick()
  expect(inspectorHeader.textContent).toContain('Took 2.5 s')
  expect(track.getBoundingClientRect().top).toBe(originalTop)
})

it.each(['points', 'regions'] as const)('writes original %s coordinates at 22:1 on a half-size preview', async kind => {
  const root = document.body.appendChild(document.createElement('div'))
  const write = vi.fn()
  const view: ViewProps = {
    title: 'Test', zh: false, disabled: false, subgraph: false, viewerId: '0',
    fields: [{
      id: 'sample', kind, view: '0', relativeTo: 'image', label: 'Sample', disabled: false, default: [], value: [],
      regions: kind === 'regions' ? { grid: null, defaultSize: [12, 8], overrides: {}, indicators: [] } : undefined,
    }],
    actions: { expand() {}, inspect() {}, select() {}, compare() {}, frame() {}, display() {},
      refresh() {}, reset() {}, write },
    state: {
      inspector: true, expanded: false, selected: 0, comparison: -1, frame: 0, count: 1,
      sources: [{ direction: 'input', port: 'image', slot: 0, sequence: false, label: 'Image' }],
      mode: 'none', linked: true, busy: false, stale: false, status: '',
      image: { channels: 1, pixelBytes: new Uint8Array(10000), width: 100, height: 100,
        original: [200, 200], generation: 1, formal: false, independent: false },
    },
  }
  const app = createApp(() => h(NodeView, view))
  app.use(createFrontendI18n('en')).mount(root)
  onTestFinished(() => { app.unmount(); root.remove() })
  await nextTick()
  const dialog = document.querySelector<HTMLDialogElement>('dialog.image-inspector')!
  dialog.querySelector<HTMLButtonElement>('.zoom button:nth-child(2)')!.click()
  const increase = dialog.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!
  for (let level = 1; level < 22; level++) increase.click()
  await nextTick()
  const pane = dialog.querySelector<HTMLElement>('.pane')!
  await expect.poll(() => {
    const center = pane.getBoundingClientRect()
    const offset = pane.querySelector<HTMLElement>('.plane')!.getBoundingClientRect()
    return Math.max(Math.abs(offset.left + 1100 - center.left - center.width / 2),
      Math.abs(offset.top + 1100 - center.top - center.height / 2))
  }).toBeLessThan(1)
  const overlay = dialog.querySelector<SVGSVGElement>('.editor svg')!.getBoundingClientRect()
  expect(overlay.width).toBe(2200)
  const coords = { x: overlay.left + 103 * 11 + 3, y: overlay.top + 97 * 11 + 3 }
  await userEvent.pointer([{ coords, keys: '[MouseLeft]' }])
  expect(write).toHaveBeenCalledExactlyOnceWith('sample', kind === 'points'
    ? [[103, 97]] : [{ x: 97, y: 93, width: 12, height: 8 }])
})

it.each([480, 960, 1440])('fits parameter rows and keeps the view when comparing at %i px', async width => {
  const { innerWidth, innerHeight } = window
  await page.viewport(width, 820)
  const root = document.body.appendChild(document.createElement('div'))
  const image = { channels: 1 as const, pixelBytes: new Uint8Array(300 * 150), width: 300, height: 150,
    original: [300, 150] as [number, number], generation: 1, formal: false, independent: false }
  const write = vi.fn()
  const beginSlider = vi.fn()
  const endSlider = vi.fn()
  const view = reactive<ViewProps>({
    title: 'Test', zh: false, viewerId: '0', disabled: false, subgraph: false,
    fields: [{ kind: 'slider', id: 'black', label: 'Black point', min: 0, max: 1, step: .0001,
      value: .0137, default: 0, disabled: false }],
    actions: { expand() {}, inspect() {}, select() {}, compare() {}, frame() {}, display() {},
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
  const ratio = dialog.querySelector<HTMLButtonElement>('.view-footer .zoom button:nth-child(2)')!
  const initialRatio = ratio.textContent?.trim()
  stage.dispatchEvent(new WheelEvent('wheel', { deltaY: -100, bubbles: true }))
  await nextTick()
  expect(ratio.textContent?.trim()).not.toBe(initialRatio)
  expect(ratio.textContent?.trim()).toMatch(/^\d+:\d+$/)
  await page.getByRole('button', { name: 'Wipe' }).click()
  const handle = dialog.querySelector<HTMLElement>('.wipe-handle')!
  handle.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight' }))
  await expect.poll(() => handle.getAttribute('aria-valuenow')).not.toBe('50')
  await userEvent.dblClick(handle)
  expect(handle.getAttribute('aria-valuenow')).toBe('50')
  await page.getByRole('button', { name: 'Single', exact: true }).click()
  expect(dialog.querySelectorAll('.pane')).toHaveLength(1)
  await page.getByRole('button', { name: 'Side by side' }).click()
  expect(dialog.querySelectorAll('.pane')).toHaveLength(2)
  view.state.before = { ...image, independent: true }
  await expect.element(page.getByRole('button', { name: 'Wipe' })).toBeDisabled()
})

it('keeps zoom and observation position across asynchronous same-size frame changes', async () => {
  const { innerWidth, innerHeight } = window
  await page.viewport(960, 820)
  const root = document.body.appendChild(document.createElement('div'))
  const createFrameImage = (generation: number) => ({
    channels: 1 as const,
    pixelBytes: new Uint8Array(128 * 128),
    width: 128,
    height: 128,
    original: [128, 128] as [number, number],
    generation,
    formal: false,
    independent: false,
  })
  const pendingFrames: Array<() => void> = []
  const frame = vi.fn<(index: number) => void>()
  const calls = {
    expand: vi.fn(),
    inspect: vi.fn(),
    select: vi.fn(),
    compare: vi.fn(),
    frame,
    display: vi.fn(),
    refresh: vi.fn(),
    detectRegions: vi.fn(),
    reset: vi.fn(),
    write: vi.fn(),
  }
  const view = reactive<ViewProps>({
    title: 'Test', zh: false, disabled: false, subgraph: false, fields: [], viewerId: '0',
    actions: calls,
    state: {
      inspector: true, expanded: true,
      sources: [{ direction: 'output', port: 'result', slot: 0, sequence: true, label: 'Result' }],
      selected: 0, comparison: -1,
      frame: 0, count: 11, mode: 'none', linked: true, busy: false, stale: false, status: '',
      image: createFrameImage(1), before: createFrameImage(1),
    },
  })
  frame.mockImplementation((index: number) => {
    view.state.frame = index
    view.state.image = undefined
    view.state.before = undefined
    view.state.busy = true
    let release!: () => void
    const loaded = new Promise<void>(resolve => { release = resolve })
    pendingFrames.push(release)
    void loaded.then(() => {
      view.state.image = createFrameImage(index + 1)
      view.state.before = createFrameImage(index + 1)
      view.state.busy = false
    })
  })
  const app = createApp(() => h(NodeInspector, { view, canReset: false, status: '' }))
  app.use(createFrontendI18n('en')).mount(root)
  onTestFinished(async () => {
    for (const release of pendingFrames.splice(0)) release()
    app.unmount()
    root.remove()
    await page.viewport(innerWidth, innerHeight)
  })

  const dialog = document.querySelector<HTMLDialogElement>('dialog.image-inspector')!
  const ratio = dialog.querySelector<HTMLButtonElement>('.view-footer .zoom button:nth-child(2)')!
  const zoomIn = dialog.querySelector<HTMLButtonElement>('.view-footer .zoom button:nth-child(3)')!
  const readViewportPosition = () => {
    const pane = dialog.querySelectorAll<HTMLElement>('.pane')[1]!
    const plane = pane.querySelector<HTMLElement>('.plane')!
    const paneBounds = pane.getBoundingClientRect()
    const planeBounds = plane.getBoundingClientRect()
    return { x: planeBounds.left - paneBounds.left, y: planeBounds.top - paneBounds.top }
  }
  await expect.poll(() => {
    const panes = dialog.querySelectorAll<HTMLElement>('.pane')
    return panes.length === 2 && !!panes[1]!.querySelector('.plane')
  }).toBe(true)
  expect(ratio.textContent?.trim()).toMatch(/^\d+:\d+$/)

  await userEvent.click(ratio)
  for (let level = 1; level < 22; level++) zoomIn.click()
  await nextTick()
  expect(ratio.textContent?.trim()).toBe('22:1')
  const pane = dialog.querySelectorAll<HTMLElement>('.pane')[1]!
  const paneBounds = pane.getBoundingClientRect()
  const zoomedBounds = pane.querySelector<HTMLElement>('.plane')!.getBoundingClientRect()
  expect(zoomedBounds.width).toBeGreaterThan(paneBounds.width + 120)
  expect(zoomedBounds.height).toBeGreaterThan(paneBounds.height + 120)

  const centered = readViewportPosition()
  const start = {
    x: paneBounds.left + paneBounds.width / 2,
    y: paneBounds.top + paneBounds.height / 2,
  }
  await userEvent.pointer([
    { coords: start, keys: '[MouseLeft>]' },
    { coords: { x: start.x + 42, y: start.y - 36 }, keys: '[/MouseLeft]' },
  ])
  await nextTick()
  const panned = readViewportPosition()
  expect(panned.x - centered.x).toBeGreaterThan(40)
  expect(centered.y - panned.y).toBeGreaterThan(34)
  const fixedRatio = ratio.textContent?.trim()
  for (const action of Object.values(calls)) expect(action).not.toHaveBeenCalled()

  for (let step = 1; step <= 11; step++) {
    const direction = step === 11 ? 'Previous' : 'Next'
    await userEvent.click(dialog.querySelector<HTMLButtonElement>(`button[aria-label="${direction} frame"]`)!)
    expect(frame).toHaveBeenNthCalledWith(step, step === 11 ? 9 : step)
    expect(dialog.querySelectorAll('.plane')).toHaveLength(0)
    expect(view.state.busy).toBe(true)
    pendingFrames.shift()!()
    await expect.poll(() => dialog.querySelectorAll('.plane').length).toBe(2)
    expect(ratio.textContent?.trim()).toBe(fixedRatio)
    const restored = readViewportPosition()
    expect(Math.abs(restored.x - panned.x)).toBeLessThan(1)
    expect(Math.abs(restored.y - panned.y)).toBeLessThan(1)
  }
  expect(frame).toHaveBeenCalledTimes(11)
  for (const [name, action] of Object.entries(calls)) {
    if (name !== 'frame') expect(action).not.toHaveBeenCalled()
  }
})
