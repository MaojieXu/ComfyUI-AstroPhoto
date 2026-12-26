import type { OperationPageResponse, OperationSummaryResponse } from '@/api/media/mediaTypes'

export function canDismissTask(operation: OperationSummaryResponse) {
  if (operation.cleanup_pending) return false
  return ['completed', 'failed', 'partial', 'cancelled'].includes(operation.status)
    || (operation.status === 'blocked' && operation.phase === 'finished')
}

// A retry keeps its operation ID but produces a new receipt. Only hide the version the user dismissed.
export type DismissedTaskVersions = Map<number, string>

export function buildTaskVisibilityKey(instanceId: string) {
  return 'AstroPhoto.TaskBar.Dismissed.' + instanceId
}

export function readDismissedTaskVersions(instanceId: string): DismissedTaskVersions {
  const storedVersions = localStorage.getItem(buildTaskVisibilityKey(instanceId))
  if (!storedVersions) return new Map()
  const taskEntries: unknown = JSON.parse(storedVersions)
  if (!Array.isArray(taskEntries) || !taskEntries.every(taskEntry => Array.isArray(taskEntry)
    && Number.isSafeInteger(taskEntry[0]) && taskEntry[0] > 0 && typeof taskEntry[1] === 'string'))
    throw new TypeError('Invalid task visibility preferences')
  return new Map(taskEntries)
}

export function saveDismissedTaskVersions(instanceId: string, dismissedVersions: DismissedTaskVersions) {
  localStorage.setItem(buildTaskVisibilityKey(instanceId), JSON.stringify([...dismissedVersions]))
}

export function selectVisibleTaskPage(taskPage: OperationPageResponse, dismissedVersions: DismissedTaskVersions): OperationPageResponse {
  if (!dismissedVersions.size) return taskPage
  let hiddenCount = dismissedVersions.size
  const visibleTasks = taskPage.items.filter(operation => {
    const dismissedVersion = dismissedVersions.get(operation.operation_id)
    if (dismissedVersion === undefined) return true
    if (canDismissTask(operation) && dismissedVersion === operation.updated_at_utc) return false
    hiddenCount--
    return true
  })
  const visibleCount = Math.max(taskPage.active_count, visibleTasks.length, taskPage.total - hiddenCount)
  return {
    ...taskPage, items: visibleTasks, total: visibleCount,
    next_cursor: visibleTasks.length < visibleCount ? taskPage.next_cursor : null,
  }
}
