import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import type { ViewerActions, ViewState } from '@/contracts/nodeEditor'
import PreviewToolbar from './PreviewToolbar.vue'

const actions = (): ViewerActions => ({
  expand: vi.fn(), inspect: vi.fn(), select: vi.fn(), compare: vi.fn(), frame: vi.fn(),
  display: vi.fn(), refresh: vi.fn(), reset: vi.fn(), write: vi.fn(),
})

function setup(overrides: Partial<ViewState> = {}) {
  const calls = actions()
  const state: ViewState = {
    expanded: true, inspector: false,
    sources: [
      { direction: 'input', port: 'image', slot: 0, sequence: false, label: '输入图像' },
      { direction: 'output', port: 'result', slot: 0, sequence: false, label: '处理结果' },
    ],
    selected: 1, comparison: 0, frame: 0, count: 1, mode: 'normal', linked: true,
    busy: false, status: '', stale: false, ...overrides,
  }
  const wrapper = mount(PreviewToolbar, {
    attachTo: document.body,
    props: { zh: true, state, actions: calls },
  })
  return { wrapper, calls, state }
}

describe('PreviewToolbar', () => {
  it('switches comparison curves independently of channel linking', async () => {
    const { wrapper, calls } = setup({ inspector: true, linked: false })
    await wrapper.setProps({ inspector: true })
    await wrapper.get('button[aria-label="显示设置"]').trigger('click')
    await nextTick()
    const group = document.body.querySelector<HTMLElement>('.scope-toggle')!
    group.querySelectorAll('button')[1].click()
    expect(calls.display).toHaveBeenCalledWith('normal', false, true)
    wrapper.unmount()
  })

  it('keeps primary preview actions in the compact row', async () => {
    const { wrapper, calls } = setup()
    await wrapper.get('button[aria-label="刷新预览"]').trigger('click')
    await wrapper.get('button[aria-label="打开检查器"]').trigger('click')
    const source = wrapper.findAll('button').find(button => button.text().trim() === '输入图像')!
    await source.trigger('click')
    expect(calls.refresh).toHaveBeenCalledOnce()
    expect(calls.inspect).toHaveBeenCalledWith(true)
    expect(calls.select).toHaveBeenCalledWith(0)
  })

  it('moves display stretch and channel linking into the display popover', async () => {
    const { wrapper, calls } = setup()
    expect(wrapper.text()).not.toContain('显示拉伸')
    await wrapper.get('button[aria-label="显示设置"]').trigger('click')
    await nextTick()
    const content = document.body.querySelector<HTMLElement>('.astrophoto-node-display-popover')!
    expect(content.textContent).toContain('显示拉伸')
    const strong = Array.from(content.querySelectorAll('button')).find(button => button.textContent?.trim() === '暴力拉伸')!
    strong.click()
    await nextTick()
    expect(calls.display).toHaveBeenCalledWith('strong', true)
    content.querySelector<HTMLElement>('[role="switch"]')!.click()
    await nextTick()
    expect(calls.display).toHaveBeenCalledWith('normal', false)
  })

  it('shows sequence controls only when the selected source has multiple frames', async () => {
    const { wrapper, calls } = setup({
      sources: [{ direction: 'output', port: 'frames', slot: 0, sequence: true, label: '序列' }],
      selected: 0, frame: 1, count: 3,
    })
    expect(wrapper.get('[aria-label="序列帧"]')).toBeTruthy()
    await wrapper.get('button[aria-label="下一帧"]').trigger('click')
    expect(calls.frame).toHaveBeenCalledWith(2)
  })
})
