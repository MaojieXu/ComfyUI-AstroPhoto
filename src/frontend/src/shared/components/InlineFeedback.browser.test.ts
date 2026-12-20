import { mount } from '@vue/test-utils'
import { page, userEvent } from 'vitest/browser'
import { expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createFrontendI18n } from '@/i18n'
import { Button } from '@/shared/ui'
import InlineFeedback from './InlineFeedback.vue'

it.each([
  ['重新查询', '刷新失败，当前显示上次读取的数据。'],
  ['Retry', 'Refresh failed. Showing the last available data.'],
])('keeps %s keyboard accessible in a narrow panel', async (label, message) => {
  const root = document.createElement('div')
  root.style.width = '180px'
  document.body.append(root)
  const retry = vi.fn()
  const id = 'b7332001-5991-43b5-8849-b74f5f172df3'
  const wrapper = mount(InlineFeedback, {
    attachTo: root, props: { message, severity: 'error', reference: id },
    global: { plugins: [createFrontendI18n(label === 'Retry' ? 'en' : 'zh')] },
    slots: { default: () => h(Button, { type: 'button', size: 'md', onClick: retry }, () => label) },
  })
  try {
    const button = page.getByRole('button', { name: label })
    await expect.element(button).toBeVisible()
    await wrapper.get('button[aria-expanded=false]').trigger('click')
    const reference = wrapper.get('small').element
    expect(getComputedStyle(reference).userSelect).toBe('text')
    expect(root.scrollWidth).toBeLessThanOrEqual(root.clientWidth)
    wrapper.get<HTMLButtonElement>('button[aria-expanded=true]').element.focus()
    await userEvent.keyboard('{Tab}')
    await expect.element(button).toHaveFocus()
    await userEvent.keyboard('{Enter}')
    expect(retry).toHaveBeenCalledOnce()
  } finally {
    wrapper.unmount()
    root.remove()
  }
})
