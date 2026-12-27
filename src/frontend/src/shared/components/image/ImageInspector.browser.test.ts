import { createApp, h, nextTick, reactive, ref, type VNode } from 'vue'
import { expect, it, onTestFinished, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import type { Picture, Rect, ViewerActions, ViewProps, ViewState } from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import '@/styles/index.css'
import InputSlider from '@/shared/components/InputSlider.vue'
import ImageInspector from './ImageInspector.vue'

function actions(): ViewerActions {
  return {
    expand() {}, inspect() {}, select() {}, compare() {}, frame: vi.fn(),
    display() {}, refresh() {}, reset() {}, write() {},
  }
}

it('stops a held number stepper after pointer release', async () => {
  const value = ref(1)
  const state = reactive<ViewState>({
    expanded: false, inspector: true, sources: [], selected: -1, comparison: -1,
    frame: 0, count: 0, mode: 'normal', linked: true, busy: false, status: '', stale: false,
  })
  const view: ViewProps = {
    title: 'Test', zh: false, disabled: false, subgraph: false, fields: [], viewerId: '0',
    state, actions: actions(),
  }
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  document.body.append(root)
  const app = createApp(() => h(ImageInspector, view, {
    parameters: () => h(InputSlider, {
      label: 'Gain', min: 0, max: 100, step: 1,
      modelValue: value.value,
      'onUpdate:modelValue': (next: number) => { value.value = next },
    }),
  }))
  app.use(createFrontendI18n('en')).mount(root)
  await nextTick()
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })

  const increase = document.querySelector<HTMLButtonElement>('dialog.image-inspector button[aria-label="Increase Gain"]')!
  const pointer = { bubbles: true, cancelable: true, pointerId: 1, pointerType: 'mouse', isPrimary: true }
  increase.dispatchEvent(new PointerEvent('pointerdown', { ...pointer, button: 0, buttons: 1 }))
  await new Promise(resolve => setTimeout(resolve, 500))
  expect(value.value).toBeGreaterThan(2)

  increase.dispatchEvent(new PointerEvent('pointerup', { ...pointer, button: 0, buttons: 0 }))
  await new Promise(resolve => setTimeout(resolve, 80))
  const released = value.value
  await new Promise(resolve => setTimeout(resolve, 180))
  expect(value.value).toBe(released)
})

function picture(
  colors: [number, number, number][],
  width = colors.length,
  height = 1,
  overrides: Partial<Picture> = {},
): Picture {
  const pixelBytes = new Uint8Array(width * height * 3)
  for (let index = 0; index < width * height; index++) {
    pixelBytes.set(colors[Math.min(index, colors.length - 1)]!, index * 3)
  }
  return {
    width, height, channels: 3, pixelBytes,
    original: [width, height], generation: 1, formal: false, independent: false,
    ...overrides,
  }
}

type EditorSlotProps = { zoom: number; focusRegion(box: Rect): void }

async function mountPreview({
  image, before, input = false, zh = false, editor, refresh, onState,
}: {
  image?: Picture
  before?: Picture
  input?: boolean
  zh?: boolean
  editor?: (props: EditorSlotProps) => VNode
  refresh?: () => void
  onState?: (state: ViewState) => void
}) {
  const state = reactive<ViewState>({
    expanded: false, inspector: true,
    sources: [{ direction: input ? 'input' : 'output', port: 'image', slot: 0, sequence: false, label: input ? 'Input' : 'Result' }],
    selected: 0, comparison: -1, frame: 0, count: 1, mode: 'normal', linked: true,
    busy: false, status: '', stale: false, image, before,
  })
  onState?.(state)
  const viewerActions = actions()
  if (refresh) viewerActions.refresh = refresh
  const view: ViewProps = {
    title: 'Test', zh, disabled: false, subgraph: false, fields: [], viewerId: '0',
    state, actions: viewerActions,
  }
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  document.body.append(root)
  const app = createApp(() => h(ImageInspector, view, editor ? { editor } : undefined))
  app.use(createFrontendI18n(zh ? 'zh' : 'en')).mount(root)
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })
  await nextTick()
  const dialog = document.querySelector<HTMLDialogElement>('dialog.image-inspector')!
  await expect.poll(() => {
    const width = dialog.querySelector<HTMLElement>('.plane')?.getBoundingClientRect().width ?? 0
    const ratio = dialog.querySelector<HTMLElement>('.view-footer .zoom button:nth-child(2)')?.textContent?.trim()
    return width > 0 && /^(?:\d+:1|1:\d+)$/.test(ratio ?? '')
  }).toBe(true)
  // The initial ResizeObserver callback updates the zoom button's accessible name.
  await new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  return dialog
}

function mountInputPreview(image: Picture, editor: (props: EditorSlotProps) => VNode, zh = false) {
  return mountPreview({ image, input: true, editor, zh })
}

function canvasPixel(canvas: HTMLCanvasElement, x = 0, y = 0) {
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Canvas context unavailable')
  return Array.from(context.getImageData(x, y, 1, 1).data)
}

async function expectPixel(canvas: HTMLCanvasElement, color: [number, number, number], x = 0, y = 0) {
  await expect.poll(() => canvasPixel(canvas, x, y)).toEqual([...color, 255])
}

function modeButton(dialog: HTMLElement, text: string) {
  return Array.from(dialog.querySelectorAll<HTMLButtonElement>('.toolbar button'))
    .find(button => button.textContent?.trim() === text)!
}

async function panFromEditor(box: HTMLElement, stage: HTMLElement, downKeys: string, upKeys: string) {
  const dialog = stage.closest('dialog')!
  const events: { down?: PointerEvent; move?: PointerEvent } = {}
  const onPointerDown = (event: Event) => {
    if (event instanceof PointerEvent && event.target instanceof Element && event.target.closest('.sample-box')) {
      events.down = event
    }
  }
  const onPointerMove = (event: Event) => {
    if (events.down && event instanceof PointerEvent && event.buttons) events.move = event
  }
  dialog.addEventListener('pointerdown', onPointerDown, true)
  stage.addEventListener('pointermove', onPointerMove, true)
  const plane = box.closest<HTMLElement>('.plane')!
  const before = plane.getBoundingClientRect()
  const stageRect = stage.getBoundingClientRect()
  try {
    await userEvent.pointer([
      { target: box, coords: { x: before.width / 2, y: before.height / 2 }, keys: downKeys },
      {
        coords: {
          x: stageRect.left + stageRect.width * 0.58,
          y: stageRect.top + stageRect.height * 0.58,
        },
        keys: upKeys,
      },
    ])
  } finally {
    dialog.removeEventListener('pointerdown', onPointerDown, true)
    stage.removeEventListener('pointermove', onPointerMove, true)
  }
  await nextTick()
  return { events, before, after: plane.getBoundingClientRect() }
}

async function zoomForPan(dialog: HTMLDialogElement) {
  const increase = dialog.querySelector<HTMLButtonElement>('.view-footer button[aria-label="Zoom in"]')!
  for (let count = 0; count < 32; count++) {
    const pane = dialog.querySelector<HTMLElement>('.pane')!.getBoundingClientRect()
    const plane = dialog.querySelector<HTMLElement>('.plane')!.getBoundingClientRect()
    if (plane.width > pane.width + 120 && plane.height > pane.height + 120) return
    await userEvent.click(increase)
    await nextTick()
  }
  throw new Error('Unable to overflow pane for panning')
}

it.each([false, true])('keeps zoom without sampling and pan text (zh=%s)', async zh => {
  const dialog = await mountInputPreview(
    picture([[0, 0, 0]], 1, 1),
    () => h('div', { class: 'sample-box', style: 'position:absolute;inset:0' }),
    zh,
  )
  const native = dialog.querySelector<HTMLButtonElement>('.view-footer .zoom [aria-pressed]')!
  await userEvent.click(native)
  expect(native.getAttribute('aria-pressed')).toBe('true')
  expect(dialog.querySelector('.view-footer')?.children).toHaveLength(1)
})

it('pans with Ctrl+left drag over the editor without invoking editor pointer actions', async () => {
  const pointerDown = vi.fn()
  const dialog = await mountInputPreview(
    picture([[0, 0, 0]], 100, 100),
    () => h('div', {
      class: 'sample-box',
      style: 'position:absolute;inset:0',
      onPointerdown: pointerDown,
    }),
  )
  await zoomForPan(dialog)
  const stage = dialog.querySelector<HTMLElement>('.stage')!
  const box = dialog.querySelector<HTMLElement>('.sample-box')!
  const { events, before, after } = await panFromEditor(
    box, stage, '{Control>}[MouseLeft>]', '[/MouseLeft]{/Control}',
  )
  expect(pointerDown).not.toHaveBeenCalled()
  expect(events.down?.ctrlKey).toBe(true)
  expect(events.move).toBeDefined()
  const dx = events.move!.clientX - events.down!.clientX
  const dy = events.move!.clientY - events.down!.clientY
  expect(Math.abs(after.left - before.left - dx)).toBeLessThan(1)
  expect(Math.abs(after.top - before.top - dy)).toBeLessThan(1)
  expect(Math.hypot(dx, dy)).toBeGreaterThan(10)
})

it('keeps middle-button panning over the editor', async () => {
  const pointerDown = vi.fn()
  const dialog = await mountInputPreview(
    picture([[0, 0, 0]], 100, 100),
    () => h('div', {
      class: 'sample-box',
      style: 'position:absolute;inset:0',
      onPointerdown: pointerDown,
    }),
  )
  await zoomForPan(dialog)
  const stage = dialog.querySelector<HTMLElement>('.stage')!
  const box = dialog.querySelector<HTMLElement>('.sample-box')!
  const { events, before, after } = await panFromEditor(box, stage, '[MouseMiddle>]', '[/MouseMiddle]')
  expect(pointerDown).not.toHaveBeenCalled()
  expect(events.down?.button).toBe(1)
  expect(events.move).toBeDefined()
  expect(Math.hypot(after.left - before.left, after.top - before.top)).toBeGreaterThan(10)
})

it('keeps Space-drag panning over the editor', async () => {
  const pointerDown = vi.fn()
  const dialog = await mountInputPreview(
    picture([[0, 0, 0]], 100, 100),
    () => h('div', {
      class: 'sample-box',
      style: 'position:absolute;inset:0',
      tabindex: 0,
      onPointerdown: pointerDown,
    }),
  )
  await zoomForPan(dialog)
  const stage = dialog.querySelector<HTMLElement>('.stage')!
  const box = dialog.querySelector<HTMLElement>('.sample-box')!
  box.focus()
  await userEvent.keyboard('{Space>}')
  let result: Awaited<ReturnType<typeof panFromEditor>>
  try {
    result = await panFromEditor(box, stage, '[MouseLeft>]', '[/MouseLeft]')
  } finally {
    await userEvent.keyboard('{/Space}')
  }
  expect(pointerDown).not.toHaveBeenCalled()
  expect(result.events.down?.button).toBe(0)
  expect(result.events.move).toBeDefined()
  expect(Math.hypot(result.after.left - result.before.left, result.after.top - result.before.top)).toBeGreaterThan(10)
})

it('focuses an editor region using original image coordinates', async () => {
  const original: [number, number] = [400, 200]
  const box: Rect = [100, 50, 100, 50]
  const focused: Rect[] = []
  const dialog = await mountInputPreview(
    picture([[0, 0, 0]], 100, 50, { original }),
    props => h('svg', {
      class: 'sample-editor',
      viewBox: `0 0 ${original[0]} ${original[1]}`,
      preserveAspectRatio: 'none',
      style: 'position:absolute;inset:0;width:100%;height:100%',
    }, [
      h('rect', {
        class: 'sample-region',
        x: box[0], y: box[1], width: box[2], height: box[3],
        fill: 'rgb(255 255 255 / 25%)',
        onDblclick: () => {
          focused.push(box)
          props.focusRegion(box)
        },
      }),
    ]),
  )
  const region = dialog.querySelector<SVGRectElement>('.sample-region')!
  await userEvent.dblClick(region)
  await nextTick()
  expect(focused).toEqual([box])
  const stage = dialog.querySelector<HTMLElement>('.stage')!.getBoundingClientRect()
  const rect = region.getBoundingClientRect()
  const ratio = dialog.querySelector<HTMLButtonElement>('.view-footer .zoom button:nth-child(2)')!
  expect(ratio.textContent?.trim()).toMatch(/^\d+:1$/)
  expect(rect.left).toBeGreaterThanOrEqual(stage.left - 1)
  expect(rect.right).toBeLessThanOrEqual(stage.right + 1)
  expect(rect.top).toBeGreaterThanOrEqual(stage.top - 1)
  expect(rect.bottom).toBeLessThanOrEqual(stage.bottom + 1)
  expect(rect.width).toBeLessThanOrEqual(stage.width * 0.9 + 1)
  expect(rect.height).toBeLessThanOrEqual(stage.height * 0.9 + 1)
  expect(Math.max(
    rect.width / (stage.width * 0.9),
    rect.height / (stage.height * 0.9),
  )).toBeGreaterThan(0.7)
  expect(Math.abs((rect.left + rect.right) / 2 - (stage.left + stage.right) / 2)).toBeLessThan(1)
  expect(Math.abs((rect.top + rect.bottom) / 2 - (stage.top + stage.bottom) / 2)).toBeLessThan(1)
})

it('shows absolute integer ratios, 1:1 pixels and pixelated magnification', async () => {
  const dialog = await mountPreview({ image: picture([[0, 0, 0]], 100, 100, { original: [100, 100] }) })
  const controls = dialog.querySelector<HTMLElement>('.view-footer .zoom')!
  const ratio = controls.querySelector<HTMLButtonElement>('button:nth-child(2)')!
  const zoomIn = controls.querySelector<HTMLButtonElement>('button[aria-label="Zoom in"]')!
  const zoomOut = controls.querySelector<HTMLButtonElement>('button[aria-label="Zoom out"]')!
  const fit = Array.from(controls.querySelectorAll<HTMLButtonElement>('button'))
    .find(button => button.textContent?.trim() === 'Fit')!
  expect(ratio.textContent?.trim()).toMatch(/^\d+:\d+$/)
  expect(ratio.textContent).not.toContain('%')
  expect(fit.getAttribute('aria-pressed')).toBe('true')

  await userEvent.click(ratio)
  expect(ratio.textContent?.trim()).toBe('1:1')
  expect(ratio.getAttribute('aria-pressed')).toBe('true')
  expect(fit.getAttribute('aria-pressed')).toBe('false')
  const plane = dialog.querySelector<HTMLElement>('.plane')!
  const canvas = plane.querySelector<HTMLCanvasElement>('canvas')!
  expect(plane.getBoundingClientRect().width).toBeCloseTo(100, 1)
  expect(canvas.width).toBe(100)
  expect(canvas.height).toBe(100)
  expect(plane.classList.contains('magnified')).toBe(false)

  await userEvent.click(zoomIn)
  expect(ratio.textContent?.trim()).toBe('2:1')
  expect(plane.getBoundingClientRect().width).toBeCloseTo(200, 1)
  expect(plane.classList.contains('magnified')).toBe(true)
  expect(getComputedStyle(canvas).imageRendering).toBe('pixelated')

  await userEvent.click(zoomOut)
  await userEvent.click(zoomOut)
  expect(ratio.textContent?.trim()).toBe('1:2')
  expect(plane.getBoundingClientRect().width).toBeCloseTo(50, 1)
  expect(plane.classList.contains('magnified')).toBe(false)

  await userEvent.click(fit)
  expect(fit.getAttribute('aria-pressed')).toBe('true')
  expect(ratio.textContent?.trim()).not.toBe('1:2')
})

it('keeps an absolute ratio across comparison modes and clamps panning', async () => {
  const dialog = await mountPreview({
    before: picture([[1, 2, 3]], 80, 80),
    image: picture([[4, 5, 6]], 80, 80),
  })
  const controls = dialog.querySelector<HTMLElement>('.view-footer .zoom')!
  const ratio = controls.querySelector<HTMLButtonElement>('button:nth-child(2)')!
  await userEvent.click(ratio)
  await zoomForPan(dialog)
  const fixedRatio = ratio.textContent!.trim()
  const pane = dialog.querySelector<HTMLElement>('.pane')!
  const plane = dialog.querySelector<HTMLElement>('.plane')!
  const paneRect = pane.getBoundingClientRect()
  await userEvent.pointer([
    { target: pane, coords: { x: paneRect.left + 20, y: paneRect.top + 20 }, keys: '[MouseLeft>]' },
    { coords: { x: paneRect.right + 1000, y: paneRect.bottom + 1000 }, keys: '[/MouseLeft]' },
  ])
  await nextTick()
  const clampedPane = pane.getBoundingClientRect()
  const clamped = plane.getBoundingClientRect()
  expect(clamped.left).toBeLessThanOrEqual(clampedPane.left + 1)
  expect(clamped.right).toBeGreaterThanOrEqual(clampedPane.right - 1)
  expect(clamped.top).toBeLessThanOrEqual(clampedPane.top + 1)
  expect(clamped.bottom).toBeGreaterThanOrEqual(clampedPane.bottom - 1)

  const fixedWidth = clamped.width
  await userEvent.click(Array.from(dialog.querySelectorAll<HTMLButtonElement>('.toolbar button'))
    .find(button => button.textContent?.trim() === 'Single')!)
  expect(ratio.textContent?.trim()).toBe(fixedRatio)
  expect(dialog.querySelector<HTMLElement>('.plane')!.getBoundingClientRect().width).toBeCloseTo(fixedWidth, 1)
  expect(dialog.querySelectorAll('.pane')).toHaveLength(1)
})

function offset(pane: HTMLElement) {
  const frame = pane.getBoundingClientRect()
  const image = pane.querySelector('.plane')!.getBoundingClientRect()
  return {
    x: image.left - frame.left + (image.width - frame.width) / 2,
    y: image.top - frame.top + (image.height - frame.height) / 2,
  }
}

function pointerDrag(pane: HTMLElement) {
  const stage = pane.closest<HTMLElement>('.stage')!
  // Synthetic pointers do not create a native capture session.
  vi.spyOn(stage, 'setPointerCapture').mockImplementation(() => {})
  const send = (type: string, x: number, y: number) => {
    pane.dispatchEvent(new PointerEvent(type, {
      bubbles: true, pointerId: 1, isPrimary: true, clientX: x, clientY: y,
    }))
  }
  send('pointerdown', 0, 0)
  return { move: (x: number, y: number) => send('pointermove', x, y), end: () => send('pointerup', 0, 0) }
}

it('reaches both edges of a larger comparison and recenters the smaller single image', async () => {
  const dialog = await mountPreview({
    before: picture([[1, 2, 3]], 4, 4), image: picture([[4, 5, 6]], 200, 200),
  })
  const [small, large] = Array.from(dialog.querySelectorAll<HTMLElement>('.pane'))
  const ratio = dialog.querySelector<HTMLButtonElement>('.zoom button:nth-child(2)')!
  await userEvent.click(ratio)
  for (let i = 1; i < 10; i++) dialog.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!.click()
  await nextTick()
  const drag = pointerDrag(large!)
  for (const direction of [1, -1]) {
    drag.move(direction * 3000, direction * 3000)
    await nextTick()
    const edge = direction > 0 ? 'left' : 'right'
    expect(Math.abs(large!.querySelector('.plane')!.getBoundingClientRect()[edge]
      - large!.getBoundingClientRect()[edge])).toBeLessThan(1)
    expect(Math.abs(offset(small!).x)).toBeLessThan(1)
  }
  drag.end()
  await userEvent.click(modeButton(dialog, 'Single'))
  await userEvent.click(modeButton(dialog, 'Before'))
  const getCurrentPane = () => dialog.querySelector<HTMLElement>('.pane')!
  expect(Math.abs(offset(getCurrentPane()).x)).toBeLessThan(1)
  expect(Math.abs(offset(getCurrentPane()).y)).toBeLessThan(1)
  expect(ratio.textContent?.trim()).toBe('10:1')
  await userEvent.click(modeButton(dialog, 'After'))
  expect(Math.abs(offset(getCurrentPane()).x)).toBeLessThan(1)
})

it.each([false, true])('preserves the result center across full-size frame changes at 22:1 (paired=%s)', async paired => {
  let state!: ViewState
  const image = picture([[9, 8, 7]], 200, 200)
  const before = paired ? picture([[2, 3, 4]], 120, 120) : undefined
  const dialog = await mountPreview({ image, before, onState: value => { state = value } })
  const ratio = dialog.querySelector<HTMLButtonElement>('.zoom button:nth-child(2)')!
  await userEvent.click(ratio)
  const plus = dialog.querySelector<HTMLButtonElement>('[aria-label="Zoom in"]')!
  for (let i = 1; i < 22; i++) plus.click()
  await nextTick()
  const pane = dialog.querySelector<HTMLElement>('[data-side="after"]')!
  const drag = pointerDrag(pane)
  drag.move(200, -100)
  drag.end()
  await nextTick()
  const initial = offset(pane)
  expect(initial.x).toBeGreaterThan(199)
  state.image = undefined
  state.before = undefined
  state.busy = true
  await nextTick()
  expect(ratio.disabled).toBe(true)
  pane.dispatchEvent(new WheelEvent('wheel', { bubbles: true, deltaY: -100 }))
  await nextTick()
  expect(ratio.textContent?.trim()).toBe('22:1')
  state.busy = false
  await nextTick()
  state.image = picture([[1, 2, 3]], 200, 200)
  state.before = before
  await nextTick()
  expect(ratio.textContent?.trim()).toBe('22:1')
  expect(Math.abs(offset(pane).x - initial.x)).toBeLessThan(1)
  expect(Math.abs(offset(pane).y - initial.y)).toBeLessThan(1)
  expect(pane.querySelector('.plane')!.getBoundingClientRect().width).toBe(4400)
  expect(getComputedStyle(pane.querySelector('canvas')!).imageRendering).toBe('pixelated')
})

it('keeps the wheel anchor during a drag and applies only the next pointer delta', async () => {
  const dialog = await mountPreview({ image: picture([[2, 3, 4]], 240, 240) })
  const pane = dialog.querySelector<HTMLElement>('.pane')!
  await zoomForPan(dialog)
  const drag = pointerDrag(pane)
  drag.move(25, 10)
  await nextTick()
  const rect = pane.getBoundingClientRect()
  const x = Math.round(rect.left + rect.width / 2 - 55)
  const plane = pane.querySelector('.plane')!
  const calculateAnchor = () => (x - plane.getBoundingClientRect().left) / plane.getBoundingClientRect().width
  const start = calculateAnchor()
  pane.dispatchEvent(new WheelEvent('wheel', { bubbles: true, clientX: x, clientY: rect.top + rect.height / 2, deltaY: -100 }))
  await nextTick()
  expect(Math.abs(calculateAnchor() - start) * plane.getBoundingClientRect().width).toBeLessThan(1.5)
  const zoomed = offset(pane)
  drag.move(26, 10)
  drag.end()
  await nextTick()
  expect(offset(pane).x - zoomed.x).toBe(1)
})

it('draws packed RGB frames and preserves side, wipe and single modes', async () => {
  const dialog = await mountPreview({
    before: picture([[9, 18, 27], [36, 45, 54], [63, 72, 81], [90, 99, 108]], 2, 2),
    image: picture([[11, 22, 33], [44, 55, 66], [77, 88, 99], [110, 121, 132]], 2, 2),
  })
  expect(dialog.querySelectorAll('img')).toHaveLength(0)
  const panes = dialog.querySelectorAll<HTMLElement>('.pane')
  expect(panes).toHaveLength(2)
  const beforeCanvas = panes[0]!.querySelector('canvas')!
  const afterCanvas = panes[1]!.querySelector('canvas')!
  expect(beforeCanvas.width).toBe(2)
  expect(beforeCanvas.height).toBe(2)
  expect(afterCanvas.getAttribute('aria-label')).toBe('Result')
  await expectPixel(beforeCanvas, [9, 18, 27])
  await expectPixel(beforeCanvas, [90, 99, 108], 1, 1)
  await expectPixel(afterCanvas, [11, 22, 33])
  await expectPixel(afterCanvas, [110, 121, 132], 1, 1)

  await userEvent.click(modeButton(dialog, 'Wipe'))
  expect(dialog.querySelectorAll('.pane')).toHaveLength(2)
  const wipe = dialog.querySelector<HTMLElement>('.pane.wipe-layer')!
  expect(wipe.style.clipPath).toContain('50%')
  await expectPixel(wipe.querySelector('canvas')!, [11, 22, 33])

  await userEvent.click(modeButton(dialog, 'Single'))
  expect(dialog.querySelectorAll('.pane')).toHaveLength(1)
  await expectPixel(dialog.querySelector('.pane canvas')!, [11, 22, 33])
  await userEvent.click(modeButton(dialog, 'Before'))
  await expectPixel(dialog.querySelector('.pane canvas')!, [9, 18, 27])
})

it('draws the before frame under a placed result and removes placement in single mode', async () => {
  const dialog = await mountPreview({
    before: picture([[20, 40, 60]], 8, 4, { original: [400, 200] }),
    image: picture([[200, 100, 50]], 4, 2, {
      original: [400, 200], placement: [100, 50, 100, 50],
    }),
  })
  const afterPane = dialog.querySelectorAll<HTMLElement>('.pane')[1]!
  const canvases = afterPane.querySelectorAll('canvas')
  expect(dialog.querySelectorAll('img')).toHaveLength(0)
  expect(canvases).toHaveLength(2)
  await expectPixel(canvases[0]!, [20, 40, 60])
  await expectPixel(canvases[1]!, [200, 100, 50])

  const plane = afterPane.querySelector<HTMLElement>('.plane')!
  await expect.poll(() => canvases[1]!.getBoundingClientRect().width).toBeGreaterThan(0)
  const planeBox = plane.getBoundingClientRect()
  const underBox = canvases[0]!.getBoundingClientRect()
  const placedBox = canvases[1]!.getBoundingClientRect()
  expect(Math.abs(underBox.width - planeBox.width)).toBeLessThan(1)
  expect(Math.abs(underBox.height - planeBox.height)).toBeLessThan(1)
  expect(Math.abs(placedBox.left - planeBox.left - planeBox.width * .25)).toBeLessThan(1)
  expect(Math.abs(placedBox.top - planeBox.top - planeBox.height * .25)).toBeLessThan(1)
  expect(Math.abs(placedBox.width - planeBox.width * .25)).toBeLessThan(1)
  expect(Math.abs(placedBox.height - planeBox.height * .25)).toBeLessThan(1)

  await userEvent.click(modeButton(dialog, 'Single'))
  expect(dialog.querySelectorAll('.pane canvas')).toHaveLength(1)
  await expectPixel(dialog.querySelector('.pane canvas')!, [200, 100, 50])
})

it('reports a canvas failure and redraws the existing frame without refreshing', async () => {
  const getContext = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
  const refresh = vi.fn()
  try {
    const dialog = await mountPreview({
      image: picture([[11, 22, 33]], 1, 1),
      refresh,
    })
    const alert = dialog.querySelector<HTMLElement>('.canvas-error[role="alert"]')!
    expect(alert.textContent).toContain('Preview image could not be displayed.')

    getContext.mockRestore()
    alert.querySelector<HTMLButtonElement>('button')!.click()
    await nextTick()
    await expect.poll(() => dialog.querySelector('[role="alert"]')).toBeNull()
    await expectPixel(dialog.querySelector('.pane canvas')!, [11, 22, 33])
    expect(refresh).not.toHaveBeenCalled()
  } finally {
    vi.restoreAllMocks()
  }
})
