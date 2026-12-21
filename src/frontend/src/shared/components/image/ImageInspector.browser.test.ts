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
    expand() {}, inspect() {}, select() {}, compare() {}, frame() {},
    display() {}, native() {}, refresh() {}, reset() {}, write() {},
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

function previewImage(colors: [number, number, number][]) {
  const canvas = document.createElement('canvas')
  canvas.width = colors.length
  canvas.height = 1
  const context = canvas.getContext('2d')!
  const pixels = context.createImageData(colors.length, 1)
  colors.forEach(([red, green, blue], index) => {
    pixels.data.set([red, green, blue, 255], index * 4)
  })
  context.putImageData(pixels, 0, 0)
  return canvas.toDataURL('image/png')
}

function picture(url: string, width: number, height: number, original: [number, number] = [width, height]): Picture {
  return { url, width, height, original, generation: 1, formal: false, independent: false }
}

type EditorSlotProps = { zoom: number; focusRegion(box: Rect): void }

async function mountInputPreview(
  image: Picture,
  editor: (props: EditorSlotProps) => VNode,
  zh = false,
) {
  const state = reactive<ViewState>({
    expanded: false, inspector: true,
    sources: [{ direction: 'input', port: 'image', slot: 0, sequence: false, label: 'Input' }],
    selected: 0, comparison: -1, frame: 0, count: 1, mode: 'normal', linked: true,
    busy: false, status: '', stale: false, image,
  })
  const view: ViewProps = {
    title: 'Test', zh, disabled: false, subgraph: false, fields: [], viewerId: '0',
    state, actions: actions(),
  }
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  document.body.append(root)
  const app = createApp(() => h(ImageInspector, view, { editor }))
  app.use(createFrontendI18n(zh ? 'zh' : 'en')).mount(root)
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })
  await nextTick()
  const dialog = document.querySelector<HTMLDialogElement>('dialog.image-inspector')!
  await expect.poll(() => dialog.querySelector<HTMLElement>('.plane')?.getBoundingClientRect().width ?? 0)
    .toBeGreaterThan(0)
  return dialog
}

async function panFromEditor(box: HTMLElement, stage: HTMLElement, downKeys: string, upKeys: string) {
  const dialog = stage.closest('dialog')!
  const events: { down?: PointerEvent; move?: PointerEvent } = {}
  const recordDown = (event: Event) => {
    if (event instanceof PointerEvent && event.target instanceof Element && event.target.closest('.sample-box')) {
      events.down = event
    }
  }
  const recordMove = (event: Event) => {
    if (events.down && event instanceof PointerEvent && event.buttons) events.move = event
  }
  dialog.addEventListener('pointerdown', recordDown, true)
  stage.addEventListener('pointermove', recordMove, true)
  const plane = box.closest<HTMLElement>('.plane')!
  const before = plane.getBoundingClientRect()
  const stageRect = stage.getBoundingClientRect()
  try {
    await userEvent.pointer([
      { target: box, coords: { x: 20, y: 15 }, keys: downKeys },
      {
        coords: {
          x: stageRect.left + stageRect.width * 0.7,
          y: stageRect.top + stageRect.height * 0.7,
        },
        keys: upKeys,
      },
    ])
  } finally {
    dialog.removeEventListener('pointerdown', recordDown, true)
    stage.removeEventListener('pointermove', recordMove, true)
  }
  await nextTick()
  return { events, before, after: plane.getBoundingClientRect() }
}

it.each([false, true])('keeps zoom without sampling and pan text (zh=%s)', async zh => {
  const dialog = await mountInputPreview(
    picture(previewImage([[0, 0, 0]]), 1, 1),
    () => h('div', { class: 'sample-box', style: 'position:absolute;inset:0' }),
    zh,
  )
  expect(dialog.querySelector('.view-footer .zoom')).not.toBeNull()
  expect(dialog.querySelector('.view-footer')?.children).toHaveLength(1)
})

it('pans with Ctrl+left drag over the editor without invoking editor pointer actions', async () => {
  const pointerDown = vi.fn()
  const dialog = await mountInputPreview(
    picture(previewImage([[0, 0, 0]]), 100, 50),
    () => h('div', {
      class: 'sample-box',
      style: 'position:absolute;inset:0',
      onPointerdown: pointerDown,
    }),
  )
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
    picture(previewImage([[0, 0, 0]]), 100, 50),
    () => h('div', {
      class: 'sample-box',
      style: 'position:absolute;inset:0',
      onPointerdown: pointerDown,
    }),
  )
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
    picture(previewImage([[0, 0, 0]]), 100, 50),
    () => h('div', {
      class: 'sample-box',
      style: 'position:absolute;inset:0',
      tabindex: 0,
      onPointerdown: pointerDown,
    }),
  )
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
    picture(previewImage([[0, 0, 0]]), 100, 50, original),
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
  const scale = Math.min(stage.width * 0.9 / box[2], stage.height * 0.9 / box[3])
  expect(Math.abs(rect.width - box[2] * scale)).toBeLessThan(1)
  expect(Math.abs(rect.height - box[3] * scale)).toBeLessThan(1)
  expect(Math.abs((rect.left + rect.right) / 2 - (stage.left + stage.right) / 2)).toBeLessThan(1)
  expect(Math.abs((rect.top + rect.bottom) / 2 - (stage.top + stage.bottom) / 2)).toBeLessThan(1)
  expect(rect.left).toBeGreaterThanOrEqual(stage.left)
  expect(rect.right).toBeLessThanOrEqual(stage.right)
  expect(rect.top).toBeGreaterThanOrEqual(stage.top)
  expect(rect.bottom).toBeLessThanOrEqual(stage.bottom)
})
