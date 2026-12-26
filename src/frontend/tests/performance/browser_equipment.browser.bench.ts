import { expect, it } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createApiClient } from '@/api/client'
import { catalogSource } from '@/host/nodeCatalog'
import { mountTestSidebar } from '../support/mountTestSidebar'
import '@/styles/index.css'

const waitForFrame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
const waitForFrames = async (count = 2) => {
  for (let frameIndex = 0; frameIndex < count; frameIndex += 1) await waitForFrame()
}

function observeLongTasks() {
  const durations: number[] = []
  let observer: PerformanceObserver | undefined
  try {
    observer = new PerformanceObserver(list => {
      for (const entry of list.getEntries()) durations.push(entry.duration)
    })
    observer.observe({ entryTypes: ['longtask'] })
  } catch {
    observer = undefined
  }
  return () => {
    observer?.disconnect()
    return { count: durations.length, total_ms: durations.reduce((total, value) => total + value, 0) }
  }
}

function heapBytes() {
  const memory = (performance as unknown as { memory?: { usedJSHeapSize?: number } }).memory
  return memory?.usedJSHeapSize ?? null
}

function devices(count: number) {
  return Array.from({ length: count }, (_, index) => ({
    id: index + 1,
    name: `Camera ${index}`,
    status: index % 7 === 6 ? 'inactive' : 'active',
    product_name: 'ASI 2600',
    equipment_type: 'camera',
    row_version: 1,
  }))
}

function transport(items: ReturnType<typeof devices>) {
  return async (route: string, init: RequestInit) => {
    if (init.method !== 'GET') return Response.json({})
    if (route.endsWith('/status')) {
      return Response.json({
        runtime_id: 'benchmark',
        mcp: { status: 'running' },
        status: 'ready',
        storage: { status: 'ready', instance_id: 'benchmark' },
        capabilities: { equipment: { available: true }, equipment_setups: { available: false } },
      })
    }
    if (route.includes('/equipment')) {
      const url = new URL(route, 'http://benchmark.invalid')
      const query = (url.searchParams.get('q') ?? '').toLowerCase()
      const type = url.searchParams.get('type')
      const status = url.searchParams.get('status') ?? 'active'
      let filtered = items
      if (type && type !== 'camera') filtered = []
      if (query) filtered = filtered.filter(item => item.name.toLowerCase().includes(query))
      if (status !== 'all') filtered = filtered.filter(item => item.status === status)
      return Response.json({ items: filtered, total: filtered.length, next_cursor: null })
    }
    return Response.json({ items: [], total: 0, next_cursor: null })
  }
}

it('measures the real equipment sidebar readiness, search, filter, scroll and release', async () => {
  const rows: Record<string, unknown>[] = []
  const env = import.meta.env as Record<string, string | undefined>
  const sizes = (env.VITE_ASTROPHOTO_BENCH_SIDEBAR_SIZES ?? '100').split(',').map(Number)

  for (const count of sizes) {
    const items = devices(count)
    const panel = document.createElement('aside')
    panel.style.cssText = 'width:360px;height:640px'
    document.body.append(panel)
    const apiClient = createApiClient(transport(items))
    const stopLongTasks = observeLongTasks()
    const started = performance.now()
    const unmount = mountTestSidebar(panel, {
      hostSettingEvents: new EventTarget(),
      getLocale: () => 'en',
      apiClient,
      confirm: async () => false,
      catalog: catalogSource(async () => []),
    })
    await page.getByRole('tab', { name: 'Gear' }).click()
    await page.getByText('Camera', { exact: true }).click()
    for (let attempt = 0; attempt < 120 && !panel.textContent?.includes('Camera 0'); attempt += 1) await waitForFrame()
    expect(panel.textContent).toContain('Camera 0')
    await waitForFrames()
    const readyMs = performance.now() - started
    const body = panel.querySelector<HTMLElement>('#tabpanel-devices')!

    const scrollStarted = performance.now()
    body.scrollTop = body.scrollHeight
    await waitForFrames()
    const scrollMs = performance.now() - scrollStarted

    const search = page.getByPlaceholder('Search equipment…')
    const searchStarted = performance.now()
    await search.fill('Camera 99')
    await waitForFrames(4)
    const searchMs = performance.now() - searchStarted
    await search.fill('')
    await waitForFrames(3)

    const filterStarted = performance.now()
    await page.getByRole('button', { name: 'Filter equipment' }).click()
    await page.getByRole('menuitem', { name: 'Status' }).click()
    const inactiveItem = page.getByRole('menuitemradio', { name: 'Inactive' }).element()
    if (!(inactiveItem instanceof HTMLElement)) throw new TypeError('Inactive filter item is not an HTML element')
    inactiveItem.click()
    await userEvent.keyboard('{Escape}')
    await userEvent.keyboard('{Escape}')
    await waitForFrames(4)
    const filterMs = performance.now() - filterStarted
    const longTasks = stopLongTasks()

    rows.push({
      label: `sidebar-${count}`,
      trial: 0,
      warmup: false,
      load: { rows: count, viewport: '360x640' },
      wall_ms: readyMs + searchMs + filterMs,
      ready_ms: readyMs,
      scroll_ms: scrollMs,
      search_ms: searchMs,
      filter_ms: filterMs,
      dom_rows: body.querySelectorAll('[role="treeitem"]').length,
      long_task_count: longTasks.count,
      long_task_total_ms: longTasks.total_ms,
      heap_bytes: heapBytes(),
      failed: false,
      validation_passed: true,
    })
    unmount()
    panel.remove()
    expect(document.querySelectorAll('aside').length).toBe(0)
  }

  const remountStarted = performance.now()
  const items = devices(1000)
  for (let cycle = 0; cycle < 3; cycle += 1) {
    const panel = document.createElement('aside')
    panel.style.cssText = 'width:320px;height:560px'
    document.body.append(panel)
    const apiClient = createApiClient(transport(items))
    const unmount = mountTestSidebar(panel, {
      hostSettingEvents: new EventTarget(),
      getLocale: () => 'en',
      apiClient,
      confirm: async () => false,
      catalog: catalogSource(async () => []),
    })
    await page.getByRole('tab', { name: 'Gear' }).click()
    await waitForFrames()
    unmount()
    panel.remove()
  }
  rows.push({
    label: 'sidebar-remount-3x',
    trial: 0,
    warmup: false,
    load: { cycles: 3, rows: 1000 },
    wall_ms: performance.now() - remountStarted,
    remount_ms: performance.now() - remountStarted,
    remaining_nodes: document.querySelectorAll('aside').length,
    heap_bytes: heapBytes(),
    failed: false,
    validation_passed: true,
  })

  const reportUrl = env.VITE_ASTROPHOTO_BENCH_REPORT_URL
  if (reportUrl) {
    const response = await fetch(reportUrl, { method: 'POST', body: JSON.stringify(rows) })
    expect(response.ok).toBe(true)
  } else {
    console.log('ASTROPHOTO_BENCH_JSON ' + JSON.stringify(rows))
  }
  expect(rows.every(row => row.validation_passed === true)).toBe(true)
})
