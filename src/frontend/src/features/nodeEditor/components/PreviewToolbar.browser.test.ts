import { createApp, h, nextTick, reactive } from 'vue'
import { expect, it, onTestFinished, vi } from 'vitest'
import type { Field, ViewerActions, ViewState } from '@/contracts/nodeEditor'
import '@/styles/index.css'
import NodeView from '../NodeView.vue'
import PreviewToolbar from './PreviewToolbar.vue'

function actions(): ViewerActions {
  return {
    expand() {}, inspect() {}, select() {}, compare() {}, frame: vi.fn(),
    display() {}, refresh() {}, reset() {}, write() {},
  }
}

function render(width: number, fields?: Field[], edit?: ViewerActions, imageSize: [number, number] = [100, 50]) {
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = `width:${width}px;padding:4px;box-sizing:border-box`
  document.body.append(root)
  const state = reactive<ViewState>({
    expanded: !fields || !!edit, inspector: false,
    sources: [
      { direction: 'input', port: 'image', slot: 0, sequence: false, label: '输入图像' },
      { direction: 'output', port: 'result', slot: 0, sequence: false, label: '处理结果' },
    ],
    selected: edit ? 0 : 1, comparison: -1, frame: 0, count: 1, mode: 'normal', linked: true,
    image: edit ? { channels: 1, pixelBytes: new Uint8Array(imageSize[0] * imageSize[1]),
      width: imageSize[0], height: imageSize[1], original: [imageSize[0] * 10, imageSize[1] * 10],
      formal: false, generation: 1, independent: false } : undefined,
    busy: false, status: '', stale: false,
  })
  if (edit) edit.inspect = open => { state.inspector = open }
  const app = createApp(() => fields
    ? h(NodeView, { zh: true, state, actions: edit ?? actions(), fields, title: 'Test', viewerId: '0', disabled: false, subgraph: false })
    : h(PreviewToolbar, { zh: true, state, actions: actions() }))
  app.mount(root)
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })
  return root
}

it('shares a region selection between the input overlay and its parameter panel', async () => {
  const write = vi.fn()
  const value = [{ x: 50, y: 25, width: 120, height: 100 }]
  const root = render(320, [{ id: 'sample_regions', label: 'Windows', kind: 'regions', value,
    default: null, disabled: false, relativeTo: 'image', view: '0' }], { ...actions(), write })
  expect(root.querySelector('.regions-panel')).toBeNull()
  root.querySelector<HTMLButtonElement>('.region-summary button')!.click()
  await nextTick()
  const dialog = document.querySelector('dialog.image-inspector')!
  expect(dialog.querySelector('.split')).not.toBeNull()
  expect(dialog.querySelector('.parameters .regions-panel')).not.toBeNull()
  expect(dialog.querySelector('.toolbar .regions-panel')).toBeNull()
  const canvas = dialog.querySelector<SVGSVGElement>('.regions-canvas')!
  await vi.waitFor(() => expect(canvas.getBoundingClientRect().width).toBeGreaterThan(200))
  expect(dialog.querySelectorAll('.regions-panel')).toHaveLength(1)
  expect(dialog.querySelector('.region-row')).toBeNull()
  const box = canvas.querySelector('.region-box')!
  const { x, y } = box.getBoundingClientRect()
  for (const type of ['pointerdown', 'pointerup']) {
    box.dispatchEvent(new PointerEvent(type, { clientX: x + 2, clientY: y + 2, bubbles: true }))
  }
  await nextTick()
  expect(canvas.querySelectorAll('.region-handle')).toHaveLength(8)
  canvas.dispatchEvent(new KeyboardEvent('keydown', { key: 'Delete', bubbles: true }))
  expect(write).toHaveBeenCalledExactlyOnceWith('sample_regions', [])
})

it('redraws an existing frame after canvas failure and keeps narrow tall retry visible', async () => {
  const getContext = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  try {
    const viewerActions = { ...actions(), refresh: vi.fn() }
    const root = render(320, [], viewerActions, [10, 1000])
    await nextTick()
    const viewport = root.querySelector<HTMLElement>('.viewport')!
    const alert = viewport.querySelector<HTMLElement>('[role="alert"]')!
    const button = alert.querySelector<HTMLButtonElement>('button')!
    expect(alert.textContent).toContain('预览图像显示失败')
    expect(getComputedStyle(viewport).overflow).toBe('visible')
    const viewportRect = viewport.getBoundingClientRect()
    const buttonRect = button.getBoundingClientRect()
    expect(buttonRect.left).toBeGreaterThanOrEqual(viewportRect.left)
    expect(buttonRect.right).toBeLessThanOrEqual(viewportRect.right)

    getContext.mockRestore()
    button.click()
    await nextTick()
    await nextTick()
    expect(viewport.querySelector('[role="alert"]')).toBeNull()
    expect(viewport.querySelector('canvas')).toBeTruthy()
    expect(viewerActions.refresh).not.toHaveBeenCalled()
  } finally {
    getContext.mockRestore()
  }
})

it.each([
  { kind: 'rect' as const, value: [1, 2, 40, 30], expected: [125, 2, 40, 30] },
  { kind: 'points' as const, value: [[1, 2]], expected: [[125, 2]] },
])('edits $kind in original pixels through the preview slot', async ({ kind, value, expected }) => {
  const write = vi.fn()
  const root = render(320, [{ id: 'area', label: 'Area', kind, value, default: null, disabled: false,
    relativeTo: 'image', view: '0' }], { ...actions(), write })
  expect(root.querySelector('.geometry-layer svg')).toBeTruthy()
  const input = root.querySelector<HTMLInputElement>('.geometry-fields input')!
  input.value = '125'
  input.dispatchEvent(new Event('change'))
  await nextTick()
  expect(write).toHaveBeenCalledExactlyOnceWith('area', expected)
})

it.each([280, 480])('fits the node preview toolbar at %i px without horizontal overflow', width => {
  const root = render(width)
  const display = root.querySelector<HTMLElement>('[aria-label="显示设置"]')!
  expect(display.classList.contains('size-5')).toBe(true)
  expect(display.querySelector('i[aria-hidden="true"]')).toBeTruthy()
  expect(root.scrollWidth).toBeLessThanOrEqual(root.clientWidth)
})

it('keeps reset at the right edge when collapsed and hides it for resource-only nodes', async () => {
  const source: Field = { id: 'source', label: 'File', kind: 'file-source', value: 'a.fits', default: '', disabled: false }
  expect(render(280, [source]).querySelector('.reset-parameters')).toBeNull()
  const root = render(280, [source, { id: 'factor', label: 'Factor', kind: 'number', value: 3, default: 2, disabled: true }])
  const reset = root.querySelector<HTMLButtonElement>('.reset-parameters')!
  expect(reset.disabled).toBe(true)
  const bounds = reset.getBoundingClientRect()
  expect(bounds.width).toBe(28)
  expect(bounds.right).toBeCloseTo(root.querySelector('.node-actions')!.getBoundingClientRect().right)
  expect(root.scrollWidth).toBeLessThanOrEqual(root.clientWidth)
})
