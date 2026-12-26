import { computed } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { createApiClient } from '@/api/client'
import { createMediaService } from '@/api/media/mediaService'
import { createFrontendI18n } from '@/i18n'
import type { AssetSummary, Owner } from '@/features/assets/model/types'
import AssetPreviewCard from '@/features/assets/components/AssetPreviewCard.vue'
import TaskBar from '@/features/tasks/TaskBar.vue'

vi.mock('@/api/media/mediaService', () => ({ createMediaService: vi.fn() }))

const waitForAnimationFrame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
const waitForRenderFrames = async (frameCount = 2) => {
  for (let frameIndex = 0; frameIndex < frameCount; frameIndex += 1) await waitForAnimationFrame()
}

function readHeapBytes() {
  const memory = (performance as unknown as { memory?: { usedJSHeapSize?: number } }).memory
  return memory?.usedJSHeapSize ?? null
}

it('measures task refresh and image preview readiness in real Chromium', async () => {
  const rows: Record<string, unknown>[] = []
  const storageTarget = { scope: 'storage', runtimeId: 'runtime', instanceId: 'store' } as const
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
  vi.mocked(createMediaService).mockReturnValue({ listOperations: operations } as never)
  const owner = {
    availableStorageTarget: () => storageTarget,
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
    while (!taskWrapper.find('.task-open').exists()) await waitForAnimationFrame()
    await waitForRenderFrames()
    const revealMs = performance.now() - taskStarted
    const refreshStarted = performance.now()
    await taskWrapper.get('button[aria-label="Refresh"]').trigger('click')
    await flushPromises()
    while (operations.mock.calls.length < 2) await waitForAnimationFrame()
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
      heap_bytes: readHeapBytes(),
      failed: false,
      validation_passed: true,
    })
    expect(operations).toHaveBeenCalledTimes(2)
  } finally {
    taskWrapper.unmount()
    taskHost.remove()
  }
  expect(document.querySelector('.task-footer')).toBeNull()

  const pixels = new Uint8Array(512 * 288).fill(127)
  const transport = vi.fn(async () => new Response(pixels, { headers: {
    'Content-Type': 'application/octet-stream', 'X-AstroPhoto-Width': '512',
    'X-AstroPhoto-Height': '288', 'X-AstroPhoto-Channels': '1',
  } }))
  const previewOwner = {
    client: createApiClient(transport, { check: vi.fn(), rejected: vi.fn() }),
    availableStorageTarget: () => storageTarget,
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
      const image = previewWrapper.element.querySelector('canvas')
      if (image?.width === 512 && image.height === 288) {
        imageReady = true
        break
      }
      await waitForAnimationFrame()
    }
    await waitForRenderFrames()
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
      response_bytes: pixels.byteLength,
      heap_bytes: readHeapBytes(),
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
    const reportResponse = await fetch(reportUrl, { method: 'POST', body: JSON.stringify(rows) })
    expect(reportResponse.ok).toBe(true)
  } else {
    console.log('ASTROPHOTO_BENCH_JSON ' + JSON.stringify(rows))
  }
})
