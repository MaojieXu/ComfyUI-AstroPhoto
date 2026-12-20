import { computed } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { mediaService } from '@/api/media/mediaService'
import { createFrontendI18n } from '@/i18n'
import type { AssetSummary, Owner } from '@/features/assets/model/types'
import AssetPreviewCard from '@/features/assets/components/AssetPreviewCard.vue'
import TaskBar from '@/features/tasks/TaskBar.vue'

vi.mock('@/api/media/mediaService', () => ({ mediaService: vi.fn() }))

const frame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
const frames = async (count = 2) => {
  for (let index = 0; index < count; index += 1) await frame()
}

function heapBytes() {
  const memory = (performance as unknown as { memory?: { usedJSHeapSize?: number } }).memory
  return memory?.usedJSHeapSize ?? null
}

it('measures task refresh and image preview readiness in real Chromium', async () => {
  const rows: Record<string, unknown>[] = []
  const target = { scope: 'storage', runtimeId: 'runtime', instanceId: 'store' } as const
  const operation = {
    operation_id: 7,
    kind: 'import' as const,
    status: 'running' as const,
    phase: 'converting' as const,
    processed: 1,
    total: 2,
    cancel_requested: false,
    cancellable: true,
    can_verify_export: false,
    cleanup_pending: false,
    created_at_utc: '2026-12-18T10:00:00.000000Z',
    updated_at_utc: '2026-12-18T10:00:00.000000Z',
    error: null,
  }
  const operations = vi
    .fn()
    .mockResolvedValue({ items: [operation], total: 1, active_count: 1, next_cursor: null })
  vi.mocked(mediaService).mockReturnValue({ operations } as never)
  const owner = {
    availableStorageTarget: () => target,
    state: computed(() => ({ phase: 'ready', snapshot: { runtime_id: 'runtime', storage: { instance_id: 'store' } } })),
    offline: computed(() => false),
    client: {},
  } as unknown as Owner
  const sync = { checkIdentity() {}, invalidateScope() {} }
  const taskHost = document.createElement('div')
  document.body.append(taskHost)
  const taskStarted = performance.now()
  const taskWrapper = mount(TaskBar, {
    attachTo: taskHost,
    props: { owner, sync: sync as never, refreshKey: 0 },
    global: { plugins: [createFrontendI18n('en')] },
  })
  try {
    await taskWrapper.get('button.toggle').trigger('click')
    await flushPromises()
    while (!taskWrapper.find('.task-open').exists()) await frame()
    await frames()
    const revealMs = performance.now() - taskStarted
    const refreshStarted = performance.now()
    await taskWrapper.get('button[aria-label="Refresh"]').trigger('click')
    await flushPromises()
    while (operations.mock.calls.length < 2) await frame()
    const refreshMs = performance.now() - refreshStarted
    rows.push({
      label: 'taskbar-refresh',
      trial: 0,
      warmup: false,
      load: { operations: 1, requests: 2 },
      wall_ms: revealMs + refreshMs,
      ready_ms: revealMs,
      refresh_ms: refreshMs,
      request_count: operations.mock.calls.length,
      heap_bytes: heapBytes(),
      failed: false,
      validation_passed: true,
    })
    expect(operations).toHaveBeenCalledTimes(2)
  } finally {
    taskWrapper.unmount()
    taskHost.remove()
  }
  expect(document.querySelector('.task-footer')).toBeNull()

  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = 288
  const jpeg = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.9))
  expect(jpeg).not.toBeNull()
  const transport = vi.fn(async () => new Response(jpeg, { headers: { 'Content-Type': 'image/jpeg' } }))
  const previewOwner = {
    client: createApiClient(transport, { check: vi.fn(), rejected: vi.fn() }),
    availableStorageTarget: () => target,
  } as unknown as Owner
  const asset = {
    id: 2,
    name: 'Preview',
    row_version: 3,
    media_type: 'image',
  } as AssetSummary
  const previewHost = document.createElement('div')
  previewHost.style.width = '220px'
  document.body.append(previewHost)
  const previewStarted = performance.now()
  const previewWrapper = mount(AssetPreviewCard, {
    attachTo: previewHost,
    props: { asset, owner: previewOwner },
    global: { plugins: [createFrontendI18n('en')] },
  })
  try {
    let imageReady = false
    for (let attempt = 0; attempt < 240; attempt += 1) {
      const image = previewWrapper.element.querySelector<HTMLImageElement>('img')
      if (image?.naturalWidth === 512) {
        imageReady = true
        break
      }
      await frame()
    }
    await frames()
    const previewMs = performance.now() - previewStarted
    expect(imageReady).toBe(true)
    expect(transport).toHaveBeenCalledOnce()
    rows.push({
      label: 'asset-preview-open',
      trial: 0,
      warmup: false,
      load: { width: 512, height: 288 },
      wall_ms: previewMs,
      preview_ms: previewMs,
      response_bytes: jpeg!.size,
      heap_bytes: heapBytes(),
      failed: false,
      validation_passed: true,
    })
  } finally {
    previewWrapper.unmount()
    previewHost.remove()
  }

  const env = import.meta.env as Record<string, string | undefined>
  const reportUrl = env.VITE_ASTROPHOTO_BENCH_REPORT_URL
  if (reportUrl) {
    const response = await fetch(reportUrl, { method: 'POST', body: JSON.stringify(rows) })
    expect(response.ok).toBe(true)
  } else {
    console.log('ASTROPHOTO_BENCH_JSON ' + JSON.stringify(rows))
  }
})
