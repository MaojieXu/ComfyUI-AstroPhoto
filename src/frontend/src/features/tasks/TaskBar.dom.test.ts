import { computed, shallowRef } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { ApiError } from '@/api/errors'
import type { TaskBarProps } from './model/task'
import { mediaService } from '@/api/media/mediaService'
import TaskBar from './TaskBar.vue'

type Owner = TaskBarProps['owner']
type Sync = TaskBarProps['sync']

vi.mock('@/api/media/mediaService', () => ({ mediaService: vi.fn() }))

const target = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
const operation = {
  operation_id: 7, kind: 'import' as const, status: 'queued' as const, phase: 'preparing', processed: 0, total: 1,
  cancel_requested: false, cancellable: true, can_verify_export: false, cleanup_pending: false,
  created_at_utc: '2026-12-18T10:00:00.000000Z', updated_at_utc: '2026-12-18T10:00:00.000000Z', error: null,
}

it('reads accepted media tasks, displays detail and requests cancellation', async () => {
  const operations = vi.fn(async () => ({ items: [operation], total: 1, active_count: 1, next_cursor: null }))
  const cancelImport = vi.fn(async () => ({ operation_id: 7, status: 'cancelled', cancel_requested: true }))
  const operationDetail = vi.fn()
  const importReceipt = vi.fn(async () => ({
    ...operation, status: 'cancelled', phase: 'finished', planned_asset_count: 1, created_count: 1,
    failed_count: 0, remaining_count: 0, created: [{ unit_index: 0, asset_id: 9 }], failed: [], remaining: [],
    next_cursor: null, total: 1, retryable_units: [],
  }))
  vi.mocked(mediaService).mockReturnValue({ operations, cancelImport, operation: operationDetail, importReceipt } as never)
  const owner = {
    availableStorageTarget: () => target,
    state: computed(() => ({ phase: 'ready', snapshot: { runtime_id: 'runtime', storage: { instance_id: 'store' } } })),
    offline: computed(() => false),
    client: {},
  } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const wrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await wrapper.get('button.toggle').trigger('click')
    await flushPromises()
    expect(operations).toHaveBeenCalled()
    expect(wrapper.text()).toContain('Import')
    expect(wrapper.text()).toContain('Queued')
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(operationDetail).not.toHaveBeenCalled()
    expect(importReceipt).toHaveBeenCalledExactlyOnceWith(7)
    expect(wrapper.get('dialog').element.open).toBe(true)
    expect(wrapper.get('.task-detail').text()).toContain('1 created, 0 failed, 0 remaining.')
    expect(wrapper.get('details').element.open).toBe(false)
    expect(wrapper.get('details').text()).toContain('planned_asset_count')
    await wrapper.get('dialog button[aria-label="Close"]').trigger('click')
    expect(wrapper.get('dialog').element.open).toBe(false)
    await wrapper.get('.task-item button:last-child').trigger('click')
    await flushPromises()
    expect(cancelImport).toHaveBeenCalledWith(7)
    expect(wrapper.text()).toContain('Cancelled')
  } finally {
    wrapper.unmount()
  }
})

it('looks up an uncertain import retry with the original key before allowing another retry', async () => {
  const original = { ...operation, retryable_units: [2], result: null }
  const retried = { ...operation, operation_id: 7, retryable_units: [], result: null }
  const operations = vi.fn(async () => ({ items: [operation], total: 1, active_count: 1, next_cursor: null }))
  const importReceipt = vi.fn().mockResolvedValueOnce(original).mockResolvedValue(retried)
  const retryImport = vi.fn().mockRejectedValue(new Error('response lost'))
  const lookup = vi.fn().mockRejectedValueOnce(new Error('not found')).mockResolvedValue(retried)
  vi.mocked(mediaService).mockReturnValue({ operations, importReceipt, retryImport, lookup } as never)
  const owner = {
    availableStorageTarget: () => target,
    state: computed(() => ({ phase: 'ready', snapshot: { runtime_id: 'runtime', storage: { instance_id: 'store' } } })),
    offline: computed(() => false),
    client: {},
  } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const wrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  const button = (label: string) => {
    const found = wrapper.findAll('button').find(item => item.text().includes(label))
    if (!found) throw new Error(`Button not found: ${label}`)
    return found
  }

  try {
    await wrapper.get('button.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    await button('Retry 1 failed item(s)').trigger('click')
    await flushPromises()
    const originalKey = retryImport.mock.calls[0][2]
    expect(lookup).toHaveBeenCalledWith('import', originalKey, 7)
    expect(button('Retry 1 failed item(s)').attributes('disabled')).toBeDefined()
    await wrapper.get('dialog button[aria-label="Close"]').trigger('click')
    expect(wrapper.find('.task-detail').exists()).toBe(false)
    await button('Check operation status').trigger('click')
    await flushPromises()
    expect(lookup).toHaveBeenLastCalledWith('import', originalKey, 7)
    expect(retryImport).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})

it('keeps the retry status accessible when a running lookup returns while collapsed', async () => {
  const original = { ...operation, status: 'partial', retryable_units: [2] }
  const completed = { ...operation, status: 'completed', retryable_units: [] }
  const operations = vi.fn().mockResolvedValue({ items: [original], total: 1, active_count: 0, next_cursor: null })
  const operationDetail = vi.fn().mockResolvedValue(completed)
  const importReceipt = vi.fn().mockResolvedValueOnce(original).mockResolvedValue(completed)
  const retryImport = vi.fn().mockRejectedValue(new Error('response lost'))
  let finishLookup!: () => void
  const lookup = vi.fn().mockRejectedValueOnce(new Error('offline')).mockImplementationOnce(() => new Promise(resolve => {
    finishLookup = () => resolve({ ...operation, status: 'running' })
  }))
  vi.mocked(mediaService).mockReturnValue({
    operations, operation: operationDetail, importReceipt, retryImport, lookup,
  } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    const retry = wrapper.findAll('.task-detail button').find(button => button.text().includes('Retry 1 failed'))
    if (!retry) throw new Error('Missing retry action')
    await retry.trigger('click')
    await flushPromises()
    await wrapper.get('dialog button[aria-label="Close"]').trigger('click')
    await wrapper.get('.retry-pending button').trigger('click')
    await wrapper.get('.toggle').trigger('click')
    finishLookup()
    await flushPromises()
    expect(operationDetail).not.toHaveBeenCalled()
    expect(importReceipt).toHaveBeenCalledTimes(1)
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    expect(wrapper.get('dialog').element.open).toBe(false)
    expect(wrapper.find('.task-detail').exists()).toBe(false)
    expect(wrapper.get('.retry-pending').text()).toContain('Running')
    await wrapper.get('.retry-pending button').trigger('click')
    await flushPromises()
    expect(operationDetail).toHaveBeenLastCalledWith(7)
    expect(wrapper.find('.retry-pending').exists()).toBe(false)
    expect(lookup).toHaveBeenCalledTimes(2)
    expect(retryImport).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})

it('does not claim zero tasks on a failed initial read and retains the last reliable page on refresh failure', async () => {
  const operations = vi.fn().mockRejectedValueOnce(new Error('unavailable'))
    .mockResolvedValueOnce({ items: [operation], total: 1, active_count: 1, next_cursor: null })
    .mockRejectedValueOnce(new Error('offline'))
  vi.mocked(mediaService).mockReturnValue({ operations } as never)
  const owner = { availableStorageTarget: () => target, client: {} } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const wrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await flushPromises()
    expect(wrapper.get('.toggle').text()).toContain('Could not read media tasks.')
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    expect(wrapper.get('.task-open').text()).toContain('Import #7')
    await wrapper.get('button[aria-label="Refresh"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[role="alert"]').text()).toContain('Refresh failed')
    expect(wrapper.get('.task-open').text()).toContain('Import #7')
  } finally {
    wrapper.unmount()
  }
})

it('removes the old retry action when the same operation ID is accepted but its detail cannot be read', async () => {
  const operations = vi.fn(async () => ({ items: [operation], total: 1, active_count: 1, next_cursor: null }))
  const importReceipt = vi.fn().mockResolvedValueOnce({ ...operation, retryable_units: [2] })
    .mockRejectedValueOnce(new Error('receipt unavailable'))
    .mockResolvedValue({ ...operation, retryable_units: [] })
  const retryImport = vi.fn().mockResolvedValue({ operation_id: 7, kind: 'import', status: 'queued' })
  vi.mocked(mediaService).mockReturnValue({ operations, importReceipt, retryImport } as never)
  const owner = { availableStorageTarget: () => target, client: {} } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const wrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await wrapper.get('button.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    const retry = wrapper.findAll('button').find(button => button.text().includes('Retry 1 failed item(s)'))
    if (!retry) throw new Error('Expected a retry action')
    await retry.trigger('click')
    await flushPromises()
    expect(importReceipt).toHaveBeenLastCalledWith(7)
    expect(wrapper.find('.task-detail').exists()).toBe(false)
    expect(wrapper.get('[role="alert"]').text()).toContain('Could not read media tasks.')
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(importReceipt).toHaveBeenCalledTimes(3)
    expect(wrapper.get('.task-detail').text()).toContain('Import #7')
    expect(wrapper.text()).not.toContain('Retry 1 failed item(s)')
    expect(retryImport).toHaveBeenCalledTimes(1)
  } finally {
    wrapper.unmount()
  }
})

it('verifies an unconfirmed export using a newly selected destination without exporting again', async () => {
  const unconfirmed = { ...operation, operation_id: 15, kind: 'export' as const, status: 'unconfirmed' as const, cancellable: false, can_verify_export: true }
  const completed = { ...unconfirmed, status: 'completed' as const, phase: 'finished', can_verify_export: false }
  const operations = vi.fn(async () => ({ items: [unconfirmed], total: 1, active_count: 0, next_cursor: null }))
  const operationDetail = vi.fn()
  const exportDestination = vi.fn(async () => ({ destination: 'fresh-token', display_name: 'Export folder', expires_at_utc: '2026-12-18T10:05:00Z' }))
  const verifyExport = vi.fn(async () => ({ operation_id: 15, kind: 'export', status: 'queued' }))
  const files = { asset_id: 9, file_count: 2, copied_count: 2, verified_bytes: 2048, output_name: 'M42' }
  const exportOperation = vi.fn().mockResolvedValueOnce({ ...unconfirmed, ...files }).mockResolvedValue({ ...completed, ...files })
  const exportAsset = vi.fn()
  vi.mocked(mediaService).mockReturnValue({ operations, operation: operationDetail, exportDestination, verifyExport, exportOperation, exportAsset } as never)
  const owner = {
    availableStorageTarget: () => target,
    state: computed(() => ({ phase: 'ready', snapshot: { runtime_id: 'runtime', storage: { instance_id: 'store' } } })),
    offline: computed(() => false),
    client: {},
  } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const wrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  const button = (label: string) => {
    const found = wrapper.findAll('button').find(item => item.text().includes(label))
    if (!found) throw new Error(`Button not found: ${label}`)
    return found
  }

  try {
    await wrapper.get('button.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(exportOperation).toHaveBeenCalledExactlyOnceWith(15)
    expect(operationDetail).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('Needs verification')
    expect(wrapper.text()).toContain('does not compare contents')
    await wrapper.get('input').setValue('D:/Export')
    await button('Verify existing export').trigger('click')
    await flushPromises()
    expect(exportDestination).toHaveBeenCalledWith('D:/Export')
    expect(verifyExport).toHaveBeenCalledWith(15, 'fresh-token')
    expect(exportOperation).toHaveBeenCalledTimes(2)
    expect(exportAsset).not.toHaveBeenCalled()
    const detailText = wrapper.get('.task-detail').text()
    expect(detailText).toContain('Completed')
    expect(detailText).not.toContain('Queued ·')
  } finally {
    wrapper.unmount()
  }
})

function mountTasks(owner: Owner) {
  const sync = { checkIdentity: vi.fn(), invalidateScope: vi.fn() } as unknown as Sync
  return mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
}

it('shows a foreign export receipt without cancellation or verification controls', async () => {
  const foreign = { ...operation, kind: 'export', status: 'unconfirmed', cancellable: false, retryable_units: [] }
  const operations = vi.fn(async () => ({ items: [foreign], total: 1, active_count: 0, next_cursor: null }))
  const exportOperation = vi.fn().mockResolvedValue({ ...foreign, file_count: 2, copied_count: 1, verified_bytes: 10 })
  vi.mocked(mediaService).mockReturnValue({ operations, operation: vi.fn().mockResolvedValue(foreign), exportOperation } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.task-item button')).toHaveLength(1)
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(exportOperation).toHaveBeenCalledWith(7)
    expect(wrapper.get('.task-detail').text()).toContain('Needs verification')
    expect(wrapper.find('.export-verification').exists()).toBe(false)
  } finally {
    wrapper.unmount()
  }
})

it('isolates lost retries by instance and recovers the original key after reconnect and remount', async () => {
  const current = shallowRef(target)
  const owner = { availableStorageTarget: () => current.value, client: {} } as unknown as Owner
  const original = { ...operation, status: 'partial', cancellable: false, retryable_units: [3] }
  const operations = vi.fn().mockResolvedValue({ items: [original], total: 1, active_count: 0, next_cursor: null })
  let loseResponse!: () => void
  const retryImport = vi.fn().mockImplementationOnce(() => new Promise((_resolve, reject) => {
    loseResponse = () => reject(new Error('lost'))
  })).mockRejectedValue(new Error('also lost'))
  const lookup = vi.fn().mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce({ ...original, operation_id: 99 })
    .mockResolvedValueOnce(original)
  const importReceipt = vi.fn().mockResolvedValue(original)
  vi.mocked(mediaService).mockReturnValue({
    operations, importReceipt, retryImport, lookup,
  } as never)
  let wrapper = mountTasks(owner)
  const retry = async () => {
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    const button = wrapper.findAll('.task-detail button').find(item => item.text().includes('Retry 1 failed'))
    if (!button) throw new Error('Missing retry')
    await button.trigger('click')
    await flushPromises()
  }
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await retry()
    const key = retryImport.mock.calls[0][2]
    current.value = { ...target, instanceId: 'other' }
    await flushPromises()
    loseResponse()
    await flushPromises()
    expect(wrapper.find('.task-detail').exists()).toBe(false)
    expect(wrapper.find('.retry-pending').exists()).toBe(false)
    expect(lookup).not.toHaveBeenCalled()
    await retry()
    const otherKey = retryImport.mock.calls[1][2]
    expect(lookup).toHaveBeenCalledWith('import', otherKey, 7)
    expect(otherKey).not.toBe(key)
    wrapper.unmount()
    current.value = { ...target, runtimeId: 'reopened' }
    wrapper = mountTasks(owner)
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.retry-pending button').trigger('click')
    await flushPromises()
    expect(lookup).toHaveBeenLastCalledWith('import', key, 7)
    expect(importReceipt).not.toHaveBeenCalledWith(99)
    await wrapper.get('.retry-pending button').trigger('click')
    await flushPromises()
    expect(wrapper.find('.retry-pending').exists()).toBe(false)
    expect(vi.mocked(mediaService).mock.calls.at(-1)?.[1]).toBe(current.value)
    expect(retryImport).toHaveBeenCalledTimes(2)
  } finally {
    wrapper.unmount()
  }
})

it('previews replacement files for one original unit and retries only with the latest checked plan', async () => {
  const original = { ...operation, status: 'blocked', cancellable: false, retryable_units: [2, 5] }
  const operations = vi.fn().mockResolvedValue({ items: [original], total: 1, active_count: 0, next_cursor: null })
  const importReceipt = vi.fn().mockResolvedValueOnce(original).mockResolvedValue({ ...operation, retryable_units: [] })
  const retryImport = vi.fn().mockRejectedValueOnce(new ApiError({
    kind: 'http', code: 'INVALID_REQUEST', status: 422, details: { reason: 'retry_source_reselection_required' },
  })).mockResolvedValue({ operation_id: 7, kind: 'import', status: 'queued' })
  const plan = { preview_id: 'replacement', state: 'ready', media_type: 'image', allowed: true, input_file_count: 1,
    planned_asset_count: 1, ignored_count: 0, blockers: [], warnings: [], items: [] }
  const preview = vi.fn().mockResolvedValueOnce({ ...plan, preview_id: 'old', state: 'blocked', allowed: false, blockers: ['unreadable'] })
    .mockResolvedValue({ ...plan, state: 'checking', allowed: false })
  const readPlan = vi.fn().mockResolvedValue(plan)
  const cancelPreview = vi.fn().mockResolvedValue(null)
  const commit = vi.fn()
  vi.mocked(mediaService).mockReturnValue({
    operations, importReceipt,
    retryImport, preview, readPlan, cancelPreview, commit,
  } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  const click = async (label: string) => {
    const button = wrapper.findAll('.task-detail button').find(item => item.text().includes(label))
    if (!button) throw new Error('Missing button ' + label)
    await button.trigger('click')
    await flushPromises()
  }
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    await click('Retry 2 failed')
    await wrapper.get('.retry-source textarea').setValue('D:/bad.fit')
    await click('Start check')
    expect(wrapper.get('.retry-source').text()).toContain('File cannot be read')
    expect(wrapper.get('.retry-source').text()).not.toContain('unreadable')
    expect(wrapper.text()).not.toContain('Retry 1 failed')
    await wrapper.get('.retry-source textarea').setValue('D:/good.fit')
    expect(cancelPreview).toHaveBeenCalledWith('old')
    await click('Start check')
    expect(preview.mock.calls[1][0]).toEqual({ media_type: 'image', source: { kind: 'host_paths', paths: ['D:/good.fit'] },
      order: 'explicit', retry_for: { operation_id: 7, unit_index: 2 } })
    await click('Refresh check status')
    expect(readPlan.mock.calls[0][0]).toBe('replacement')
    expect(retryImport).toHaveBeenCalledTimes(1)
    expect(wrapper.get('.retry-source').text()).toContain('Use D:/good.fit in place of item #2 in import #7?')
    await click('Confirm replacement and retry')
    expect(retryImport).toHaveBeenLastCalledWith(7, [2], expect.any(String), 'replacement')
    expect(retryImport.mock.calls[1][2]).not.toBe(retryImport.mock.calls[0][2])
    expect(cancelPreview).toHaveBeenCalledTimes(1)
    expect(commit).not.toHaveBeenCalled()
    expect(importReceipt).toHaveBeenLastCalledWith(7)
  } finally {
    wrapper.unmount()
  }
})

it('pauses polling while hidden and resumes at the current panel rate until unmount', async () => {
  const operations = vi.fn().mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  vi.mocked(mediaService).mockReturnValue({ operations } as never)
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await flushPromises()
    await vi.advanceTimersByTimeAsync(10000)
    expect(operations).toHaveBeenCalledTimes(2)
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    expect(operations).toHaveBeenCalledTimes(3)
    visibility.mockReturnValue('hidden')
    document.dispatchEvent(new Event('visibilitychange'))
    await vi.advanceTimersByTimeAsync(60000)
    expect(operations).toHaveBeenCalledTimes(3)
    visibility.mockReturnValue('visible')
    document.dispatchEvent(new Event('visibilitychange'))
    await flushPromises()
    expect(operations).toHaveBeenCalledTimes(4)
    await vi.advanceTimersByTimeAsync(2500)
    expect(operations).toHaveBeenCalledTimes(5)
  } finally {
    wrapper.unmount()
    visibility.mockRestore()
    vi.useRealTimers()
  }
  document.dispatchEvent(new Event('visibilitychange'))
  expect(operations).toHaveBeenCalledTimes(5)
})

it.each([{ operation_id: 8 }, { kind: 'export' }])('rejects a mismatched import receipt %j', async mismatch => {
  const operations = vi.fn().mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  const importReceipt = vi.fn().mockResolvedValue({ ...operation, ...mismatch, retryable_units: [0] })
  vi.mocked(mediaService).mockReturnValue({ operations, importReceipt } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(importReceipt).toHaveBeenCalledExactlyOnceWith(7)
    expect(wrapper.find('.task-detail').exists()).toBe(false)
    expect(wrapper.get('[role="alert"]').text()).toContain('Could not read media tasks.')
  } finally {
    wrapper.unmount()
  }
})

it('merges import diagnostics and takes retry permission from the latest receipt page', async () => {
  const row = { ...operation, status: 'partial', cancellable: false, processed: 2, total: 2 }
  const operations = vi.fn().mockResolvedValue({ items: [row], total: 1, active_count: 0, next_cursor: null })
  const summary = { ...row, planned_asset_count: 2, created_count: 1, failed_count: 1, remaining_count: 0, remaining: [] }
  const importReceipt = vi.fn()
    .mockResolvedValueOnce({ ...summary, created: [{ unit_index: 0, asset_id: 42 }], failed: [], retryable_units: [1], next_cursor: 'next' })
    .mockResolvedValueOnce({ ...summary, created: [], failed: [{ unit_index: 1, code: 'FAILED' }], retryable_units: [], next_cursor: null })
  vi.mocked(mediaService).mockReturnValue({ operations, importReceipt } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Retry 1 failed')
    await wrapper.findAll('.task-detail button').find(button => button.text() === 'Load more')!.trigger('click')
    await flushPromises()
    expect(importReceipt.mock.calls).toEqual([[7], [7, 'next']])
    expect(wrapper.text()).not.toContain('Retry 1 failed')
    expect(wrapper.get('details').text()).toContain('42')
    expect(wrapper.get('details').text()).toContain('FAILED')
  } finally {
    wrapper.unmount()
  }
})

it('ignores a late import receipt after switching to a library with the same operation ID', async () => {
  const current = shallowRef(target)
  const operations = vi.fn().mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  const detail = { ...operation, retryable_units: [] }
  let finish!: () => void
  const importReceipt = vi.fn().mockImplementationOnce(() => new Promise(resolve => {
    finish = () => resolve({ ...detail, source: 'previous-library' })
  })).mockResolvedValue({ ...detail, source: 'current-library' })
  vi.mocked(mediaService).mockReturnValue({
    operations, operation: vi.fn().mockResolvedValue(detail), importReceipt,
  } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => current.value, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    current.value = { ...target, instanceId: 'other' }
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    finish()
    await flushPromises()
    expect(wrapper.get('details').text()).toContain('current-library')
    expect(wrapper.text()).not.toContain('previous-library')
  } finally {
    wrapper.unmount()
  }
})

it('reaches an older operation using the server cursor and preserves loaded history on refresh', async () => {
  const items = Array.from({ length: 50 }, (_, i) => ({ ...operation, operation_id: 51 - i }))
  const operations = vi.fn(async ({ after }: { after?: string }) => ({
    items: after ? [{ ...operation, kind: 'repair', operation_id: 1 }] : items,
    total: 51, active_count: 1, next_cursor: after ? null : 'older',
  }))
  const detail = vi.fn().mockResolvedValue({ ...operation, kind: 'repair', operation_id: 1, retryable_units: [], result: { file_id: 8 } })
  vi.mocked(mediaService).mockReturnValue({ operations, operation: detail, importReceipt: vi.fn() } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-list li:last-child button').trigger('click')
    await flushPromises()
    expect(operations.mock.calls.at(-1)?.[0].after).toBe('older')
    await wrapper.get('.task-panel-heading button').trigger('click')
    await flushPromises()
    expect(wrapper.findAll('.task-open')).toHaveLength(51)
    await wrapper.findAll('.task-open')[50]!.trigger('click')
    await flushPromises()
    expect(detail).toHaveBeenCalledExactlyOnceWith(1)
    expect(wrapper.get('details').text()).toContain('file_id')
  } finally {
    wrapper.unmount()
  }
})

it('locks reselected append files to the original sequence and version', async () => {
  const row = { ...operation, status: 'blocked', cancellable: false, retryable_units: [0] }
  const append = { asset_id: 11, expected_version: 4 }
  const preview = vi.fn().mockResolvedValue({
    preview_id: 'new', state: 'ready', media_type: 'sequence', allowed: true,
    append_to: append, items: [], input_file_count: 1, planned_asset_count: 0, ignored_count: 0, blockers: [], warnings: [],
  })
  const retryImport = vi.fn().mockResolvedValue({ operation_id: 7, kind: 'import', status: 'queued' })
  vi.mocked(mediaService).mockReturnValue({
    operations: vi.fn().mockResolvedValue({ items: [row], total: 1, active_count: 0, next_cursor: null }),
    importReceipt: vi.fn().mockResolvedValue({ ...row, ...append, added_count: null, file_count: null, row_version: null }),
    preview, retryImport, cancelPreview: vi.fn().mockResolvedValue(null),
  } as never)
  const wrapper = mountTasks({ availableStorageTarget: () => target, client: {} } as unknown as Owner)
  try {
    await wrapper.get('.toggle').trigger('click')
    await flushPromises()
    await wrapper.get('.task-open').trigger('click')
    await flushPromises()
    await wrapper.findAll('.task-detail button').find(button => button.text().includes('Enter file paths'))!.trigger('click')
    await wrapper.get('.retry-source textarea').setValue('D:/frame.fit')
    await wrapper.findAll('.retry-source button').find(button => button.text().includes('Start check'))!.trigger('click')
    await flushPromises()
    expect(preview.mock.calls[0][0]).toMatchObject({ media_type: 'sequence', append_to: append, retry_for: { operation_id: 7, unit_index: 0 } })
    await wrapper.findAll('.retry-source button').at(-1)!.trigger('click')
    await flushPromises()
    expect(retryImport).toHaveBeenCalledWith(7, [0], expect.any(String), 'new')
  } finally {
    wrapper.unmount()
  }
})
