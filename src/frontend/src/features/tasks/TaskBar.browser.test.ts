import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import '@/styles/index.css'
import type { TaskBarProps } from './model/task'
import { buildTaskVisibilityKey } from './model/taskBarVisibility'
import TaskBar from './TaskBar.vue'

it('keeps Close visible while scrolling and returns focus without cancelling an import', async () => {
  const sidebar = document.createElement('aside')
  sidebar.className = 'astrophoto-ui'
  sidebar.style.cssText = 'width: 240px; height: 420px; display: flex; flex-direction: column; justify-content: end; container-type: size'
  document.body.append(sidebar)
  const taskRows = Array.from({ length: 14 }, (_, taskIndex) => ({
    operation_id: taskIndex + 1, kind: 'import', media_type: 'sequence', asset_name: 'Green',
    status: taskIndex === 1 ? 'failed' : taskIndex ? 'completed' : 'running', phase: taskIndex ? 'finished' : 'preparing',
    updated_at_utc: '2026-12-26T12:00:00.000000Z',
    total: 3, processed: taskIndex ? 3 : 0, prepared: taskIndex ? 3 : 1, imported: taskIndex ? 1 : 0, cancellable: !taskIndex,
  }))
  const requestedTaskPaths: string[] = []
  async function readTasks(operationPath: string) {
    requestedTaskPaths.push(operationPath)
    return { items: taskRows, total: taskRows.length, active_count: 1, next_cursor: null }
  }
  const storageTarget = { scope: 'storage', runtimeId: 'runtime', instanceId: crypto.randomUUID() }
  const owner = { availableStorageTarget: () => storageTarget, client: { json: readTasks } } as unknown as TaskBarProps['owner']
  const taskBar = mount(TaskBar, {
    attachTo: sidebar, props: { owner, sync: {} as TaskBarProps['sync'], refreshKey: 0 },
    global: { plugins: [createFrontendI18n('en')] },
  })
  try {
    const taskToggle = page.getByRole('button', { name: /Tasks/ })
    await taskToggle.click()
    const taskPanel = page.getByRole('region', { name: 'Tasks' })
    const closeButton = taskPanel.getByRole('button', { name: 'Close' })
    await expect.element(taskPanel.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '1')
    const panelElement = taskPanel.element()
    const initialCloseTop = closeButton.element().getBoundingClientRect().top
    panelElement.scrollTop = panelElement.scrollHeight
    expect(panelElement.scrollTop).toBeGreaterThan(0)
    expect(closeButton.element().getBoundingClientRect().top).toBeCloseTo(initialCloseTop)
    expect(panelElement.scrollWidth).toBe(panelElement.clientWidth)
    await closeButton.click()
    await expect.element(taskToggle).toHaveFocus()
    await expect.element(taskToggle).toHaveAttribute('aria-expanded', 'false')
    await taskToggle.click()
    await expect.element(taskPanel.getByRole('progressbar')).toBeVisible()
    await expect.element(taskToggle).toHaveTextContent('Tasks 1 active · 14 total')
    await taskPanel.getByRole('button', { name: 'Remove Green #2 from the task list' }).click()
    await expect.element(taskToggle).toHaveTextContent('Tasks 1 active · 13 total')
    expect(taskPanel.getByRole('button', { name: 'Green #2', exact: true }).elements()).toHaveLength(0)
    const clearFinishedButton = taskPanel.getByRole('button', { name: 'Clear finished tasks' })
    await clearFinishedButton.click()
    await expect.element(taskToggle).toHaveTextContent('Tasks 1 active · 1 total')
    await expect.element(clearFinishedButton).toBeDisabled()
    await expect.element(taskPanel.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '1')
    await closeButton.click()
    await taskToggle.click()
    await expect.element(taskToggle).toHaveTextContent('Tasks 1 active · 1 total')
    await userEvent.tab()
    await userEvent.keyboard('{Escape}')
    await expect.element(taskToggle).toHaveFocus()
    expect(taskPanel.elements()).toHaveLength(0)
    expect(requestedTaskPaths.every(taskPath => taskPath.startsWith('/storage/operations?'))).toBe(true)
  } finally {
    taskBar.unmount()
    localStorage.removeItem(buildTaskVisibilityKey(storageTarget.instanceId))
    sidebar.remove()
  }
})
