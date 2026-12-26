import { computed, shallowRef } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import { ApiError } from '@/api/errors'
import type { TaskBarProps } from './model/task'
import { buildTaskVisibilityKey } from './model/taskBarVisibility'
import { createMediaService } from '@/api/media/mediaService'
import TaskBar from './TaskBar.vue'

type Owner = TaskBarProps['owner']
type Sync = TaskBarProps['sync']

vi.mock('@/api/media/mediaService', () => ({ createMediaService: vi.fn() }))

const storageTarget = { scope: 'storage' as const, runtimeId: 'runtime', instanceId: 'store' }
const operation = {
  operation_id: 7, kind: 'import' as const, status: 'queued' as const, phase: 'preparing', processed: 0, total: 1,
  cancel_requested: false, cancellable: true, cleanup_pending: false,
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
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations, cancelImport, getOperation: operationDetail, importReceipt } as never)
  const owner = {
    availableStorageTarget: () => storageTarget,
    state: computed(() => ({ phase: 'ready', snapshot: { runtime_id: 'runtime', storage: { instance_id: 'store' } } })),
    offline: computed(() => false),
    client: {},
  } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const taskBarWrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await taskBarWrapper.get('button.toggle').trigger('click')
    await flushPromises()
    expect(operations).toHaveBeenCalled()
    expect(taskBarWrapper.text()).toContain('Import')
    expect(taskBarWrapper.text()).toContain('Queued')
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(operationDetail).not.toHaveBeenCalled()
    expect(importReceipt).toHaveBeenCalledExactlyOnceWith(7)
    expect(taskBarWrapper.get('dialog').element.open).toBe(true)
    await taskBarWrapper.get('dialog').trigger('keydown', { key: 'Escape' })
    expect(taskBarWrapper.get('.toggle').attributes('aria-expanded')).toBe('true')
    expect(taskBarWrapper.get('.task-detail').text()).toContain('1 created, 0 failed, 0 remaining.')
    expect(taskBarWrapper.get('details').element.open).toBe(false)
    expect(taskBarWrapper.get('details').text()).toContain('planned_asset_count')
    await taskBarWrapper.get('dialog button[aria-label="Close"]').trigger('click')
    expect(taskBarWrapper.get('dialog').element.open).toBe(false)
    await taskBarWrapper.get('.task-item button:last-child').trigger('click')
    await flushPromises()
    expect(cancelImport).toHaveBeenCalledWith(7)
    expect(taskBarWrapper.text()).toContain('Cancelled')
  } finally {
    taskBarWrapper.unmount()
  }
})

it('looks up an uncertain import retry with the original key before allowing another retry', async () => {
  const original = { ...operation, retryable_units: [2], result: null }
  const retried = { ...operation, operation_id: 7, retryable_units: [], result: null }
  const operations = vi.fn(async () => ({ items: [operation], total: 1, active_count: 1, next_cursor: null }))
  const importReceipt = vi.fn().mockResolvedValueOnce(original).mockResolvedValue(retried)
  const retryImport = vi.fn().mockRejectedValue(new Error('response lost'))
  const lookup = vi.fn().mockRejectedValueOnce(new Error('not found')).mockResolvedValue(retried)
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations, importReceipt, retryImport, lookup } as never)
  const owner = {
    availableStorageTarget: () => storageTarget,
    state: computed(() => ({ phase: 'ready', snapshot: { runtime_id: 'runtime', storage: { instance_id: 'store' } } })),
    offline: computed(() => false),
    client: {},
  } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const taskBarWrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  const findButton = (label: string) => {
    const found = taskBarWrapper.findAll('button').find(candidate => candidate.text().includes(label))
    if (!found) throw new Error(`Button not found: ${label}`)
    return found
  }

  try {
    await taskBarWrapper.get('button.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    await findButton('Retry 1 failed item(s)').trigger('click')
    await flushPromises()
    const originalKey = retryImport.mock.calls[0][2]
    expect(lookup).toHaveBeenCalledWith('import', originalKey, 7)
    expect(findButton('Retry 1 failed item(s)').attributes('disabled')).toBeDefined()
    await taskBarWrapper.get('dialog button[aria-label="Close"]').trigger('click')
    expect(taskBarWrapper.find('.task-detail').exists()).toBe(false)
    await findButton('Check operation status').trigger('click')
    await flushPromises()
    expect(lookup).toHaveBeenLastCalledWith('import', originalKey, 7)
    expect(retryImport).toHaveBeenCalledTimes(1)
  } finally {
    taskBarWrapper.unmount()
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
  vi.mocked(createMediaService).mockReturnValue({
    listOperations: operations, getOperation: operationDetail, importReceipt, retryImport, lookup,
  } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    const retry = taskBarWrapper.findAll('.task-detail button').find(button => button.text().includes('Retry 1 failed'))
    if (!retry) throw new Error('Missing retry action')
    await retry.trigger('click')
    await flushPromises()
    await taskBarWrapper.get('dialog button[aria-label="Close"]').trigger('click')
    await taskBarWrapper.get('.retry-pending button').trigger('click')
    await taskBarWrapper.get('.toggle').trigger('click')
    finishLookup()
    await flushPromises()
    expect(operationDetail).not.toHaveBeenCalled()
    expect(importReceipt).toHaveBeenCalledTimes(1)
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    expect(taskBarWrapper.get('dialog').element.open).toBe(false)
    expect(taskBarWrapper.find('.task-detail').exists()).toBe(false)
    expect(taskBarWrapper.get('.retry-pending').text()).toContain('Running')
    await taskBarWrapper.get('.retry-pending button').trigger('click')
    await flushPromises()
    expect(operationDetail).toHaveBeenLastCalledWith(7)
    expect(taskBarWrapper.find('.retry-pending').exists()).toBe(false)
    expect(lookup).toHaveBeenCalledTimes(2)
    expect(retryImport).toHaveBeenCalledTimes(1)
  } finally {
    taskBarWrapper.unmount()
  }
})

it('does not claim zero tasks on a failed initial read and retains the last reliable page on refresh failure', async () => {
  const operations = vi.fn().mockRejectedValueOnce(new Error('unavailable'))
    .mockResolvedValueOnce({ items: [operation], total: 1, active_count: 1, next_cursor: null })
    .mockRejectedValueOnce(new Error('offline'))
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations } as never)
  const owner = { availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const taskBarWrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await flushPromises()
    expect(taskBarWrapper.get('.toggle').text()).toContain('Could not read media tasks.')
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    expect(taskBarWrapper.get('.task-open').text()).toContain('Import #7')
    await taskBarWrapper.get('button[aria-label="Refresh"]').trigger('click')
    await flushPromises()
    expect(taskBarWrapper.get('[role="alert"]').text()).toContain('Refresh failed')
    expect(taskBarWrapper.get('.task-open').text()).toContain('Import #7')
  } finally {
    taskBarWrapper.unmount()
  }
})

it('removes the old retry action when the same operation ID is accepted but its detail cannot be read', async () => {
  const operations = vi.fn(async () => ({ items: [operation], total: 1, active_count: 1, next_cursor: null }))
  const importReceipt = vi.fn().mockResolvedValueOnce({ ...operation, retryable_units: [2] })
    .mockRejectedValueOnce(new Error('receipt unavailable'))
    .mockResolvedValue({ ...operation, retryable_units: [] })
  const retryImport = vi.fn().mockResolvedValue({ operation_id: 7, kind: 'import', status: 'queued' })
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations, importReceipt, retryImport } as never)
  const owner = { availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} } as unknown as Sync
  const taskBarWrapper = mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
  try {
    await taskBarWrapper.get('button.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    const retry = taskBarWrapper.findAll('button').find(button => button.text().includes('Retry 1 failed item(s)'))
    if (!retry) throw new Error('Expected a retry action')
    await retry.trigger('click')
    await flushPromises()
    expect(importReceipt).toHaveBeenLastCalledWith(7)
    expect(taskBarWrapper.find('.task-detail').exists()).toBe(false)
    expect(taskBarWrapper.get('[role="alert"]').text()).toContain('Could not read media tasks.')
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(importReceipt).toHaveBeenCalledTimes(3)
    expect(taskBarWrapper.get('.task-detail').text()).toContain('Import #7')
    expect(taskBarWrapper.text()).not.toContain('Retry 1 failed item(s)')
    expect(retryImport).toHaveBeenCalledTimes(1)
  } finally {
    taskBarWrapper.unmount()
  }
})

function mountTasks(owner: Owner) {
  const sync = { checkIdentity: vi.fn(), invalidateScope: vi.fn() } as unknown as Sync
  return mount(TaskBar, { props: { owner, sync, refreshKey: 0 }, global: { plugins: [createFrontendI18n('en')] } })
}

it('clears finished tasks across pages atomically and preserves other libraries and new receipts', async () => {
  const originalLibrary = { ...storageTarget, instanceId: 'task-history' }
  const connectedLibrary = shallowRef(originalLibrary)
  const owner = { availableStorageTarget: () => connectedLibrary.value, client: {} } as unknown as Owner
  const failedImport = { ...operation, status: 'failed', phase: 'finished', cancellable: false }
  const olderTasks = ['completed', 'partial', 'cancelled', 'failed'].map((taskStatus, taskIndex) => ({
    ...failedImport, status: taskStatus, operation_id: taskIndex + 1,
  }))
  const recentTasks = [failedImport]
  let isHistoryUnavailable = true
  const listOperations = vi.fn(async ({ after }: { after?: string }) => {
    if (after && isHistoryUnavailable) throw new Error('History unavailable')
    return { items: after ? olderTasks : recentTasks, total: 5, active_count: 0, next_cursor: after ? null : 'older' }
  })
  vi.mocked(createMediaService).mockReturnValue({ listOperations } as never)
  let taskBar = mountTasks(owner)
  try {
    await taskBar.get('.toggle').trigger('click')
    await flushPromises()
    const clearFinishedButton = taskBar.get('button[aria-label="Clear finished tasks"]')
    await clearFinishedButton.trigger('click')
    await flushPromises()
    expect(taskBar.get('[role="alert"]').text()).toContain('Refresh failed')
    expect(taskBar.get('.toggle').text()).toContain('5 total')
    expect(localStorage.getItem(buildTaskVisibilityKey(originalLibrary.instanceId))).toBeNull()
    isHistoryUnavailable = false
    await clearFinishedButton.trigger('click')
    await flushPromises()
    expect(taskBar.get('.toggle').text()).toContain('0 active · 0 total')
    expect(taskBar.find('.task-list').exists()).toBe(false)
    taskBar.unmount()
    connectedLibrary.value = { ...originalLibrary, runtimeId: 'restarted' }
    taskBar = mountTasks(owner)
    await taskBar.get('.toggle').trigger('click')
    await flushPromises()
    expect(taskBar.get('.toggle').text()).toContain('0 total')
    expect(listOperations.mock.calls.at(-1)?.[0].after).toBeUndefined()
    connectedLibrary.value = { ...originalLibrary, instanceId: 'another-library' }
    await flushPromises()
    expect(taskBar.get('.toggle').text()).toContain('5 total')
    expect(taskBar.get('.task-open').text()).toContain('Failed')
    recentTasks[0] = { ...failedImport, updated_at_utc: '2026-12-19T10:00:00.000000Z', status: 'completed' }
    connectedLibrary.value = originalLibrary
    await flushPromises()
    expect(taskBar.get('.toggle').text()).toContain('1 total')
    expect(taskBar.get('.task-open').text()).toContain('Completed')
  } finally {
    taskBar.unmount()
    localStorage.removeItem(buildTaskVisibilityKey(originalLibrary.instanceId))
  }
})

it('keeps a failed task on storage failure and reveals older active work after a successful dismissal', async () => {
  const libraryTarget = { ...storageTarget, instanceId: 'task-visibility-quota' }
  const failedTask = { ...operation, status: 'failed', phase: 'finished', cancellable: false }
  const olderTask = { ...operation, operation_id: 6, status: 'running' }
  const listOperations = vi.fn(async ({ after }: { after?: string }) => ({
    items: after ? [olderTask] : [failedTask], total: 2, active_count: 1, next_cursor: after ? null : 'older',
  }))
  vi.mocked(createMediaService).mockReturnValue({ listOperations } as never)
  const taskBar = mountTasks({ availableStorageTarget: () => libraryTarget, client: {} } as unknown as Owner)
  try {
    await taskBar.get('.toggle').trigger('click')
    await flushPromises()
    const dismissButton = taskBar.get('button[aria-label^="Remove "]')
    vi.stubGlobal('localStorage', {
      setItem() { throw new DOMException('Storage full', 'QuotaExceededError') },
    })
    try {
      await dismissButton.trigger('click')
    } finally {
      vi.unstubAllGlobals()
    }
    expect(taskBar.get('[role="alert"]').text()).toContain('site storage')
    expect(taskBar.get('.task-open').text()).toContain('Failed')
    expect(taskBar.get('.toggle').text()).toContain('2 total')
    await dismissButton.trigger('click')
    await flushPromises()
    expect(taskBar.find('[role="alert"]').exists()).toBe(false)
    expect(taskBar.get('.toggle').text()).toContain('1 active · 1 total')
    expect(taskBar.get('.task-open').text()).toContain('#6')
    await taskBar.setProps({ refreshKey: 1 })
    await flushPromises()
    expect(taskBar.get('.task-open').text()).toContain('#6')
  } finally {
    taskBar.unmount()
    localStorage.removeItem(buildTaskVisibilityKey(libraryTarget.instanceId))
  }
})

it('keeps pending work and unverified receipts visible when clearing a mixed task list', async () => {
  const libraryTarget = { ...storageTarget, instanceId: 'protected-tasks' }
  const protectedTasks = ['queued', 'running', 'paused', 'unconfirmed', 'blocked', 'failed'].map((taskStatus, taskIndex) => ({
    ...operation, status: taskStatus, operation_id: taskIndex + 1, cleanup_pending: taskStatus === 'failed',
  }))
  const taskRows = [...protectedTasks, { ...operation, status: 'failed', phase: 'finished', cancellable: false }]
  const listOperations = vi.fn(async () => ({ items: taskRows, total: 7, active_count: 2, next_cursor: null }))
  vi.mocked(createMediaService).mockReturnValue({ listOperations } as never)
  const taskBar = mountTasks({ availableStorageTarget: () => libraryTarget, client: {} } as unknown as Owner)
  try {
    await taskBar.get('.toggle').trigger('click')
    await flushPromises()
    expect(taskBar.findAll('button[aria-label^="Remove "]')).toHaveLength(1)
    await taskBar.get('button[aria-label="Clear finished tasks"]').trigger('click')
    await flushPromises()
    expect(taskBar.get('.toggle').text()).toContain('2 active · 6 total')
    expect(taskBar.findAll('.task-open')).toHaveLength(6)
    expect(taskBar.findAll('button[aria-label^="Remove "]')).toHaveLength(0)
  } finally {
    taskBar.unmount()
    localStorage.removeItem(buildTaskVisibilityKey(libraryTarget.instanceId))
  }
})

it('isolates lost retries by instance and recovers the original key after reconnect and remount', async () => {
  const current = shallowRef(storageTarget)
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
  vi.mocked(createMediaService).mockReturnValue({
    listOperations: operations, importReceipt, retryImport, lookup,
  } as never)
  let taskBarWrapper = mountTasks(owner)
  const retry = async () => {
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    const button = taskBarWrapper.findAll('.task-detail button').find(candidate => candidate.text().includes('Retry 1 failed'))
    if (!button) throw new Error('Missing retry')
    await button.trigger('click')
    await flushPromises()
  }
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await retry()
    const key = retryImport.mock.calls[0][2]
    current.value = { ...storageTarget, instanceId: 'other' }
    await flushPromises()
    loseResponse()
    await flushPromises()
    expect(taskBarWrapper.find('.task-detail').exists()).toBe(false)
    expect(taskBarWrapper.find('.retry-pending').exists()).toBe(false)
    expect(lookup).not.toHaveBeenCalled()
    await retry()
    const otherKey = retryImport.mock.calls[1][2]
    expect(lookup).toHaveBeenCalledWith('import', otherKey, 7)
    expect(otherKey).not.toBe(key)
    taskBarWrapper.unmount()
    current.value = { ...storageTarget, runtimeId: 'reopened' }
    taskBarWrapper = mountTasks(owner)
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.retry-pending button').trigger('click')
    await flushPromises()
    expect(lookup).toHaveBeenLastCalledWith('import', key, 7)
    expect(importReceipt).not.toHaveBeenCalledWith(99)
    await taskBarWrapper.get('.retry-pending button').trigger('click')
    await flushPromises()
    expect(taskBarWrapper.find('.retry-pending').exists()).toBe(false)
    expect(vi.mocked(createMediaService).mock.calls.at(-1)?.[1]).toBe(current.value)
    expect(retryImport).toHaveBeenCalledTimes(2)
  } finally {
    taskBarWrapper.unmount()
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
  vi.mocked(createMediaService).mockReturnValue({
    listOperations: operations, importReceipt,
    retryImport, preview, readPlan, cancelPreview, commit,
  } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  const click = async (label: string) => {
    const button = taskBarWrapper.findAll('.task-detail button').find(candidate => candidate.text().includes(label))
    if (!button) throw new Error('Missing button ' + label)
    await button.trigger('click')
    await flushPromises()
  }
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    await click('Retry 2 failed')
    await taskBarWrapper.get('.retry-source textarea').setValue('D:/bad.fit')
    await click('Start check')
    expect(taskBarWrapper.get('.retry-source').text()).toContain('File cannot be read')
    expect(taskBarWrapper.get('.retry-source').text()).not.toContain('unreadable')
    expect(taskBarWrapper.text()).not.toContain('Retry 1 failed')
    await taskBarWrapper.get('.retry-source textarea').setValue('D:/good.fit')
    expect(cancelPreview).toHaveBeenCalledWith('old')
    await click('Start check')
    expect(preview.mock.calls[1][0]).toEqual({ media_type: 'image', source: { kind: 'host_paths', paths: ['D:/good.fit'] },
      order: 'explicit', retry_for: { operation_id: 7, unit_index: 2 } })
    await click('Refresh check status')
    expect(readPlan.mock.calls[0][0]).toBe('replacement')
    expect(retryImport).toHaveBeenCalledTimes(1)
    expect(taskBarWrapper.get('.retry-source').text()).toContain('Use D:/good.fit in place of item #2 in import #7?')
    await click('Confirm replacement and retry')
    expect(retryImport).toHaveBeenLastCalledWith(7, [2], expect.any(String), 'replacement')
    expect(retryImport.mock.calls[1][2]).not.toBe(retryImport.mock.calls[0][2])
    expect(cancelPreview).toHaveBeenCalledTimes(1)
    expect(commit).not.toHaveBeenCalled()
    expect(importReceipt).toHaveBeenLastCalledWith(7)
  } finally {
    taskBarWrapper.unmount()
  }
})

it('pauses polling while hidden and resumes at the current panel rate until unmount', async () => {
  const operations = vi.fn().mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations } as never)
  const visibility = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  try {
    await flushPromises()
    await vi.advanceTimersByTimeAsync(10000)
    expect(operations).toHaveBeenCalledTimes(2)
    await taskBarWrapper.get('.toggle').trigger('click')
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
    taskBarWrapper.unmount()
    visibility.mockRestore()
    vi.useRealTimers()
  }
  document.dispatchEvent(new Event('visibilitychange'))
  expect(operations).toHaveBeenCalledTimes(5)
})

it.each([{ operation_id: 8 }, { kind: 'export' }])('rejects a mismatched import receipt %j', async mismatch => {
  const operations = vi.fn().mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  const importReceipt = vi.fn().mockResolvedValue({ ...operation, ...mismatch, retryable_units: [0] })
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations, importReceipt } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(importReceipt).toHaveBeenCalledExactlyOnceWith(7)
    expect(taskBarWrapper.find('.task-detail').exists()).toBe(false)
    expect(taskBarWrapper.get('[role="alert"]').text()).toContain('Could not read media tasks.')
  } finally {
    taskBarWrapper.unmount()
  }
})

it('merges import diagnostics and takes retry permission from the latest receipt page', async () => {
  const row = { ...operation, status: 'partial', cancellable: false, processed: 2, total: 2 }
  const operations = vi.fn().mockResolvedValue({ items: [row], total: 1, active_count: 0, next_cursor: null })
  const summary = { ...row, planned_asset_count: 2, created_count: 1, failed_count: 1, remaining_count: 0, remaining: [] }
  const importReceipt = vi.fn()
    .mockResolvedValueOnce({ ...summary, created: [{ unit_index: 0, asset_id: 42 }], failed: [], retryable_units: [1], next_cursor: 'next' })
    .mockResolvedValueOnce({ ...summary, created: [], failed: [{ unit_index: 1, code: 'FAILED' }], retryable_units: [], next_cursor: null })
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations, importReceipt } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    expect(taskBarWrapper.text()).toContain('Retry 1 failed')
    await taskBarWrapper.findAll('.task-detail button').find(button => button.text() === 'Load more')!.trigger('click')
    await flushPromises()
    expect(importReceipt.mock.calls).toEqual([[7], [7, 'next']])
    expect(taskBarWrapper.text()).not.toContain('Retry 1 failed')
    expect(taskBarWrapper.get('details pre').text()).toContain('42')
    expect(taskBarWrapper.get('details pre').text()).toContain('FAILED')
  } finally {
    taskBarWrapper.unmount()
  }
})

it('ignores a late import receipt after switching to a library with the same operation ID', async () => {
  const current = shallowRef(storageTarget)
  const operations = vi.fn().mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  const detail = { ...operation, retryable_units: [] }
  let finish!: () => void
  const importReceipt = vi.fn().mockImplementationOnce(() => new Promise(resolve => {
    finish = () => resolve({ ...detail, source: 'previous-library' })
  })).mockResolvedValue({ ...detail, source: 'current-library' })
  vi.mocked(createMediaService).mockReturnValue({
    listOperations: operations, getOperation: vi.fn().mockResolvedValue(detail), importReceipt,
  } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => current.value, client: {} } as unknown as Owner)
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    current.value = { ...storageTarget, instanceId: 'other' }
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    finish()
    await flushPromises()
    expect(taskBarWrapper.get('details').text()).toContain('current-library')
    expect(taskBarWrapper.text()).not.toContain('previous-library')
  } finally {
    taskBarWrapper.unmount()
  }
})

it('reaches an older operation using the server cursor and preserves loaded history on refresh', async () => {
  const recentOperations = Array.from({ length: 50 }, (_, i) => ({ ...operation, operation_id: 51 - i }))
  const operations = vi.fn(async ({ after }: { after?: string }) => ({
    items: after ? [{ ...operation, kind: 'repair', operation_id: 1 }] : recentOperations,
    total: 51, active_count: 1, next_cursor: after ? null : 'older',
  }))
  const detail = vi.fn().mockResolvedValue({ ...operation, kind: 'repair', operation_id: 1, retryable_units: [], result: { file_id: 8 } })
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations, getOperation: detail, importReceipt: vi.fn() } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-list li:last-child button').trigger('click')
    await flushPromises()
    expect(operations.mock.calls.at(-1)?.[0].after).toBe('older')
    await taskBarWrapper.get('.task-panel-heading button[aria-label="Refresh"]').trigger('click')
    await flushPromises()
    expect(taskBarWrapper.findAll('.task-open')).toHaveLength(51)
    await taskBarWrapper.findAll('.task-open')[50]!.trigger('click')
    await flushPromises()
    expect(detail).toHaveBeenCalledExactlyOnceWith(1)
    expect(taskBarWrapper.get('details').text()).toContain('file_id')
  } finally {
    taskBarWrapper.unmount()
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
  vi.mocked(createMediaService).mockReturnValue({
    listOperations: vi.fn().mockResolvedValue({ items: [row], total: 1, active_count: 0, next_cursor: null }),
    importReceipt: vi.fn().mockResolvedValue({ ...row, ...append, added_count: null, file_count: null, row_version: null }),
    preview, retryImport, cancelPreview: vi.fn().mockResolvedValue(null),
  } as never)
  const taskBarWrapper = mountTasks({ availableStorageTarget: () => storageTarget, client: {} } as unknown as Owner)
  try {
    await taskBarWrapper.get('.toggle').trigger('click')
    await flushPromises()
    await taskBarWrapper.get('.task-open').trigger('click')
    await flushPromises()
    await taskBarWrapper.findAll('.task-detail button').find(button => button.text().includes('Enter file paths'))!.trigger('click')
    await taskBarWrapper.get('.retry-source textarea').setValue('D:/frame.fit')
    await taskBarWrapper.findAll('.retry-source button').find(button => button.text().includes('Start check'))!.trigger('click')
    await flushPromises()
    expect(preview.mock.calls[0][0]).toMatchObject({ media_type: 'sequence', append_to: append, retry_for: { operation_id: 7, unit_index: 0 } })
    await taskBarWrapper.findAll('.retry-source button').at(-1)!.trigger('click')
    await flushPromises()
    expect(retryImport).toHaveBeenCalledWith(7, [0], expect.any(String), 'new')
  } finally {
    taskBarWrapper.unmount()
  }
})
