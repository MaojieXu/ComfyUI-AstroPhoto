import { mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { h, nextTick } from 'vue'
import { createFrontendI18n } from '@/i18n'
import RuntimeFeedback from '@/runtime/components/RuntimeFeedback.vue'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import { readyStatus, RuntimeEventApi } from '../support/runtimeFixtures'

it('recovers using the affected read only, then drops old data on disconnect and library change', async () => {
  const api = new RuntimeEventApi()
  const status = vi.fn(async () => Response.json(readyStatus()))
  const probe = vi.fn(async () => Response.json(['original']))
  const owner = useRuntimeStatus(async route => route.endsWith('/status') ? status() : probe(), ['GET /test/probe'])
  const sync = useRuntimeSync(api, owner)
  const list = sync.observe('equipment', (target, signal) => owner.client.json('/test/probe', { target, signal }))
  const wrapper = mount(() => h(RuntimeFeedback, {
    runtime: owner.state.value, offline: sync.offline.value, query: list.state.value,
    actions: { retry: list.refresh, checkStatus: sync.checkIdentity },
  }), { global: { plugins: [createFrontendI18n('en')] } })
  try {
    list.setVisible(true)
    expect(wrapper.text()).toContain('Connecting')
    await owner.refresh()
    await vi.waitFor(() => expect(list.state.value.phase).toBe('ready'))
    expect(wrapper.text()).toBe('')
    probe.mockRejectedValueOnce(new Error('secret'))
    api.change()
    await vi.waitFor(() => expect(wrapper.text()).toContain('Showing the last available data'))
    expect(wrapper.text()).not.toContain('secret')
    await wrapper.get('button').trigger('click')
    await vi.waitFor(() => expect(list.state.value.phase).toBe('ready'))
    expect(wrapper.text()).toBe('')
    expect(status).toHaveBeenCalledOnce()
    expect(probe).toHaveBeenCalledTimes(3)
    api.dispatchEvent(new Event('reconnecting'))
    await nextTick()
    expect(wrapper.text()).toContain('Disconnected')
    expect(wrapper.find('button').exists()).toBe(false)
    status.mockResolvedValueOnce(Response.json({
      ...readyStatus(), storage: { status: 'ready', instance_id: 'new-library' },
    }))
    probe.mockRejectedValueOnce(new Error('unavailable'))
    api.dispatchEvent(new Event('reconnected'))
    await vi.waitFor(() => expect(wrapper.text()).toContain('Could not reach the service'))
    expect(wrapper.text()).not.toContain('last available')
    expect(list.state.value).toMatchObject({ phase: 'failed', data: undefined })
  } finally {
    sync.dispose()
  }
})

it('offers only readback for an unknown receipt and respects a cancelled host confirmation', async () => {
  const owner = useRuntimeStatus(async () => Response.json(readyStatus()))
  await owner.refresh()
  const record = { target: owner.storageTarget(), id: 'probe', version: 1 }
  const guard = useDraftGuard<{ value: string }>(record, () => record)
  const send = vi.fn(async () => { throw new Error('private payload') })
  const verifySave = vi.fn()
  const confirm = vi.fn(async () => null)
  const draft = { value: 'keep' }
  const wrapper = mount(() => h(RuntimeFeedback, {
    runtime: owner.state.value, draft: { receipt: guard.receipt.value }, actions: { verifySave },
  }), { global: { plugins: [createFrontendI18n('en')] } })
  await guard.submit(draft, send)
  await nextTick()
  expect(wrapper.get('[role=alert]').text()).toContain('Save unconfirmed')
  await wrapper.get('button').trigger('click')
  expect(verifySave).toHaveBeenCalledOnce()
  expect(send).toHaveBeenCalledOnce()
  expect(await guard.canLeave(true, confirm)).toBe(false)
  expect(draft.value).toBe('keep')
  expect(wrapper.text()).not.toContain('private')
  owner.dispose()
})
