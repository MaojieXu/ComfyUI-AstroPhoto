import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import type { Transport } from '@/api/types'
import { createFrontendI18n } from '@/i18n'
import TaskBar from './TaskBar.vue'

function render(transport: Transport, enabled = true) {
  return mount(TaskBar, {
    props: { client: createApiClient(transport), enabled },
    global: { plugins: [createFrontendI18n('en')] },
  })
}

afterEach(() => {
  vi.useRealTimers()
  vi.restoreAllMocks()
})

it('does not poll when the host has no task capability', async () => {
  const transport = vi.fn<Transport>()
  const wrapper = render(transport, false)
  await flushPromises()
  expect(transport).not.toHaveBeenCalled()
  expect(wrapper.get('button').element.disabled).toBe(true)
  wrapper.unmount()
})

it('distinguishes failed reads from idle and refreshes paused and partial jobs on expansion', async () => {
  const transport = vi.fn<Transport>()
    .mockRejectedValueOnce(new Error('Offline'))
    .mockResolvedValueOnce(Response.json({ operations: [
      { operation_id: 'one', phase: 'paused', kind: 'import' },
      { operation_id: 'two', phase: 'completed', kind: 'import', receipt: { failed: 2 } },
    ] }))
  const wrapper = render(transport)
  await flushPromises()
  expect(wrapper.text()).toContain('Status unavailable')
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(wrapper.text()).toContain('2 need attention')
  expect(wrapper.text()).toContain('Paused')
  expect(wrapper.text()).toContain('Partially failed')
  expect(new Headers(transport.mock.calls[0][1].headers).get('X-AstroPhoto-Background')).toBe('tasks')
  wrapper.unmount()
})

it('stops active polling in the background and aborts outstanding reads on unmount', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ operations: [
      { operation_id: 'one', kind: 'import', phase: 'copying', receipt: { processed: 3, total: 10 } },
    ] }))
    .mockImplementation(() => new Promise(() => {}))
  const wrapper = render(transport)
  await flushPromises()
  expect(wrapper.text()).toContain('1 active')
  await vi.advanceTimersByTimeAsync(2000)
  expect(transport).toHaveBeenCalledTimes(2)
  hidden.mockReturnValue(true)
  document.dispatchEvent(new Event('visibilitychange'))
  expect(transport.mock.calls[1][1].signal?.aborted).toBe(true)
  await vi.advanceTimersByTimeAsync(35000)
  expect(transport).toHaveBeenCalledTimes(2)
  hidden.mockReturnValue(false)
  document.dispatchEvent(new Event('visibilitychange'))
  wrapper.unmount()
  expect(transport.mock.calls[2][1].signal?.aborted).toBe(true)
})

it('distinguishes a completed upload with failed bindings from an ordinary completion', async () => {
  const transport = vi.fn<Transport>(async () => Response.json({ operations: [
    { operation_id: 'one', kind: 'import', phase: 'completed', receipt: { direct_import: true, binding_error: { code: 'INVALID_CALIBRATION_MASTER' } } },
    { operation_id: 'two', kind: 'import', phase: 'completed', receipt: { direct_import: true } },
  ] }))
  const wrapper = render(transport)
  await flushPromises()
  await wrapper.get('button').trigger('click')
  await flushPromises()
  expect(wrapper.get('[role="status"]').text()).toBe('1 need attention')
  const jobs = wrapper.findAll('.job')
  expect(jobs[0].text()).toContain('Partially failed')
  expect(jobs[1].text()).toContain('Completed')
  wrapper.unmount()
})

it('does not poll a stopped checkpoint as active and resumes fast polling after recovery', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const job = { operation_id: 'one', phase: 'copying', kind: 'import' }
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(Response.json({ operations: [{ ...job, error: { code: 'WORKSPACE_OFFLINE' } }] }))
    .mockImplementation(async () => Response.json({ operations: [job] }))
  const wrapper = render(transport)
  await flushPromises()
  expect(wrapper.text()).toContain('1 need attention')
  await vi.advanceTimersByTimeAsync(29999)
  expect(transport).toHaveBeenCalledOnce()
  await vi.advanceTimersByTimeAsync(1)
  await flushPromises()
  expect(wrapper.text()).toContain('1 active')
  await vi.advanceTimersByTimeAsync(2000)
  expect(transport).toHaveBeenCalledTimes(3)
  wrapper.unmount()
})
