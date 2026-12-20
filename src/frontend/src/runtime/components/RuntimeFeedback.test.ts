import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { parseRuntimeStatus } from '../services/runtimeStatus'
import { readyStatus } from '../../../tests/support/runtimeFixtures'
import RuntimeFeedback from './RuntimeFeedback.vue'

const runtime = { phase: 'ready' as const, snapshot: parseRuntimeStatus(readyStatus()) }

it('renders no container for healthy content and never treats loading as an empty result', async () => {
  const clearFilters = vi.fn()
  const wrapper = mount(RuntimeFeedback, {
    props: { runtime, actions: { clearFilters } },
    global: { plugins: [createFrontendI18n('en')] },
  })
  expect(wrapper.find('*').exists()).toBe(false)
  await wrapper.setProps({ runtime: { phase: 'loading' }, query: { phase: 'ready', data: [] } })
  expect(wrapper.get('[role=status]').text()).toBe('Connecting to the service…')
  await wrapper.setProps({ runtime })
  expect(wrapper.text()).toBe('No records yet')
  expect(wrapper.find('button').exists()).toBe(false)
  await wrapper.setProps({ filtered: true })
  expect(wrapper.text()).toContain('No matches')
  await wrapper.get('button').trigger('click')
  expect(clearFilters).toHaveBeenCalledOnce()
})

it('keeps a single persistent conflict, disables busy actions and never retries another query', async () => {
  const reviewLatest = vi.fn()
  const retry = vi.fn()
  const wrapper = mount(RuntimeFeedback, {
    props: {
      runtime, actions: { reviewLatest, retry }, busy: true,
      query: { phase: 'failed', error: new Error('secret') },
      draft: { receipt: { kind: 'idle' }, issue: 'conflict' },
    },
    global: { plugins: [createFrontendI18n('zh')] },
  })
  expect(wrapper.findAll('[role=alert]')).toHaveLength(1)
  expect(wrapper.text()).toContain('记录已被修改')
  expect(wrapper.get('button').attributes('disabled')).toBeDefined()
  await wrapper.setProps({ busy: false })
  await wrapper.get('button').trigger('click')
  expect(reviewLatest).toHaveBeenCalledOnce()
  expect(retry).not.toHaveBeenCalled()
  expect(wrapper.find('[role=alert]').exists()).toBe(true)
  await wrapper.setProps({ draft: { receipt: { kind: 'idle' }, issue: 'differentLibrary' } })
  expect(wrapper.text()).toContain('原草稿已隔离')
  expect(wrapper.find('button').exists()).toBe(false)
})
