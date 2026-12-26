import { mount } from '@vue/test-utils'
import { expect, it } from 'vitest'
import { page } from 'vitest/browser'
import { createFrontendI18n } from '@/i18n'
import type { OperationSummaryResponse } from '@/api/media/mediaTypes'
import '@/styles/index.css'
import TaskListItem from './TaskListItem.vue'

const runningImport: OperationSummaryResponse = {
  operation_id: 2, kind: 'import', media_type: 'sequence', asset_name: 'Green_120.00s_2023-12-11_04-36-15_0000.fits',
  status: 'running', phase: 'preparing', prepared: 3, processed: 0, total: 8,
  cancel_requested: false, cancellable: true, cleanup_pending: false,
  created_at_utc: '2026-12-26T10:00:00Z', updated_at_utc: '2026-12-26T10:00:01Z', error: null,
}

it.each([
  { width: 196, locale: 'en', cancel: 'Cancel', publishing: 'Registering assets · Prepared 8/8 frames', receipt: 'Imported 1 sequence of 8 frames' },
  { width: 484, locale: 'zh', cancel: '取消', publishing: '正在入库 · 已准备 8/8 帧', receipt: '已导入 1 条序列，共 8 帧' },
])('keeps preparation, cancellation and the final receipt distinct at $width px', async ({ width, locale, cancel, publishing, receipt }) => {
  const taskList = document.createElement('ul')
  taskList.className = 'astrophoto-ui'
  taskList.style.cssText = 'margin:0; padding:0; width:' + width + 'px;'
  document.body.append(taskList)
  const taskRow = mount(TaskListItem, {
    attachTo: taskList, props: { operation: runningImport, busy: false },
    global: { plugins: [createFrontendI18n(locale)] },
  })
  try {
    const progressBar = page.getByRole('progressbar', { name: /Green.*#2/ })
    await expect.element(progressBar).toHaveAttribute('aria-valuenow', '3')
    await expect.element(progressBar).toHaveAttribute('aria-valuemax', '8')
    await expect.element(page.getByText(/3\/8/)).toBeVisible()
    const progressTrack = progressBar.element()
    const fillWidth = progressTrack.firstElementChild!.getBoundingClientRect().width
    expect(fillWidth / progressTrack.getBoundingClientRect().width).toBeCloseTo(3 / 8)
    expect(taskList.scrollWidth).toBe(taskList.clientWidth)
    await page.getByRole('button', { name: cancel, exact: true }).click()
    expect(taskRow.emitted('cancel')).toHaveLength(1)
    expect(taskRow.emitted('open')).toBeUndefined()
    await taskRow.setProps({ operation: { ...runningImport, prepared: 8, phase: 'publishing', cancellable: false } })
    await expect.element(page.getByText(publishing)).toBeVisible()
    expect(taskRow.text()).not.toContain(receipt)
    await taskRow.setProps({ operation: { ...runningImport, status: 'completed', imported: 1, processed: 8, cancellable: false } })
    await expect.element(page.getByText(receipt)).toBeVisible()
    expect(progressBar.elements()).toHaveLength(0)
    await page.getByRole('button', { name: /Green.*#2/ }).click()
    expect(taskRow.emitted('open')).toHaveLength(1)
  } finally {
    taskRow.unmount()
    taskList.remove()
  }
})
