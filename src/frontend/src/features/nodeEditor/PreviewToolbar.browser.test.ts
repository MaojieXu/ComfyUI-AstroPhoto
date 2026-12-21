import { createApp, h, reactive } from 'vue'
import { expect, it, onTestFinished } from 'vitest'
import type { Field, ViewerActions, ViewState } from '@/contracts/nodeEditor'
import '@/styles/index.css'
import NodeView from './NodeView.vue'
import PreviewToolbar from './PreviewToolbar.vue'

function actions(): ViewerActions {
  return {
    expand() {}, inspect() {}, select() {}, compare() {}, frame() {},
    display() {}, native() {}, refresh() {}, reset() {}, write() {},
  }
}

function render(width: number, fields?: Field[]) {
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = `width:${width}px;padding:4px;box-sizing:border-box`
  document.body.append(root)
  const state = reactive<ViewState>({
    expanded: !fields, inspector: false,
    sources: [
      { direction: 'input', port: 'image', slot: 0, sequence: false, label: '输入图像' },
      { direction: 'output', port: 'result', slot: 0, sequence: false, label: '处理结果' },
    ],
    selected: 1, comparison: -1, frame: 0, count: 1, mode: 'normal', linked: true,
    busy: false, status: '', stale: false,
  })
  const app = createApp(() => fields
    ? h(NodeView, { zh: true, state, actions: actions(), fields, title: 'Test', viewerId: '0', disabled: false, subgraph: false })
    : h(PreviewToolbar, { zh: true, state, actions: actions() }))
  app.mount(root)
  onTestFinished(() => {
    app.unmount()
    root.remove()
  })
  return root
}

it('fits the compact node preview toolbar without horizontal overflow', async () => {
  const root = render(280)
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
