import { createApp, h, reactive } from 'vue'
import { expect, it, onTestFinished } from 'vitest'
import type { ViewerActions, ViewState } from '@/contracts/nodeEditor'
import '@/styles/index.css'
import PreviewToolbar from './PreviewToolbar.vue'

function actions(): ViewerActions {
  return {
    expand() {}, inspect() {}, select() {}, compare() {}, frame() {},
    display() {}, native() {}, refresh() {}, reset() {}, write() {},
  }
}

function render(width: number) {
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  root.style.cssText = `width:${width}px;padding:4px;box-sizing:border-box`
  document.body.append(root)
  const state = reactive<ViewState>({
    expanded: true, inspector: false,
    sources: [
      { direction: 'input', port: 'image', slot: 0, sequence: false, label: '输入图像' },
      { direction: 'output', port: 'result', slot: 0, sequence: false, label: '处理结果' },
    ],
    selected: 1, comparison: -1, frame: 0, count: 1, mode: 'normal', linked: true,
    busy: false, status: '', stale: false,
  })
  const app = createApp(() => h(PreviewToolbar, { zh: true, state, actions: actions() }))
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
