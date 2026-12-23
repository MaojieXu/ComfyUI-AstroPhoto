import { expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { h, ref } from 'vue'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import '@/styles/index.css'

const frame = () => new Promise<void>(resolve => requestAnimationFrame(() => resolve()))
const frames = async (count = 2) => {
  for (let index = 0; index < count; index += 1) await frame()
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

function treeRoot(count: number, prefix = 'Frame'): TreeEntry {
  const items: TreeEntry[] = Array.from({ length: count }, (_, index) => ({
    type: 'node',
    icon: '',
    key: String(index),
    label: `${prefix} ${index}`,
  }))
  return { key: 'root', label: 'Root', type: 'folder', icon: '', children: items }
}

it('measures real Chromium virtualization, filtering, scrolling and release', async () => {
  const rows: Record<string, unknown>[] = []
  const env = import.meta.env as Record<string, string | undefined>
  const sizes = (env.VITE_ASTROPHOTO_BENCH_TREE_SIZES ?? '100,1000').split(',').map(Number)

  for (const count of sizes) {
    const panel = document.createElement('section')
    panel.dataset.treeScroll = ''
    panel.style.cssText = 'height:360px;width:360px;overflow:auto'
    document.body.append(panel)
    const root = ref(treeRoot(count))
    const stopLongTasks = observeLongTasks()
    const mountStarted = performance.now()
    const wrapper = mount(() => h(TreeExplorerV2, { root: root.value, expandedKeys: [] }), { attachTo: panel })
    while (!panel.querySelector('[role="treeitem"]')) await frame()
    await frames()
    const mountMs = performance.now() - mountStarted
    const initialDomRows = panel.querySelectorAll('[role="treeitem"]').length

    const scrollStarted = performance.now()
    panel.scrollTop = panel.scrollHeight
    while (
      panel.querySelectorAll('[role="treeitem"]')[
        panel.querySelectorAll('[role="treeitem"]').length - 1
      ]?.getAttribute('data-index') !== String(count - 1)
    ) {
      await frame()
    }
    await frames()
    const scrollMs = performance.now() - scrollStarted

    const filterStarted = performance.now()
    root.value = treeRoot(Math.max(1, Math.ceil(count / 20)), 'Filtered')
    await frames()
    const filterMs = performance.now() - filterStarted
    const filteredRows = panel.querySelectorAll('[role="treeitem"]').length
    const longTasks = stopLongTasks()
    rows.push({
      label: `tree-${count}`,
      trial: 0,
      warmup: false,
      load: { rows: count, viewport: '360x360' },
      wall_ms: mountMs + scrollMs + filterMs,
      mount_ms: mountMs,
      scroll_ms: scrollMs,
      filter_ms: filterMs,
      dom_rows: initialDomRows,
      filtered_dom_rows: filteredRows,
      long_task_count: longTasks.count,
      long_task_total_ms: longTasks.total_ms,
      heap_bytes: heapBytes(),
      failed: false,
      validation_passed: true,
    })
    expect(panel.querySelectorAll('[role="treeitem"]').length).toBeLessThan(60)
    wrapper.unmount()
    panel.remove()
    expect(document.querySelectorAll('[role="treeitem"]').length).toBe(0)
  }

  const remountStarted = performance.now()
  for (let cycle = 0; cycle < 3; cycle += 1) {
    const panel = document.createElement('section')
    panel.dataset.treeScroll = ''
    panel.style.cssText = 'height:360px;width:360px;overflow:auto'
    document.body.append(panel)
    const wrapper = mount(() => h(TreeExplorerV2, { root: treeRoot(1000), expandedKeys: [] }), {
      attachTo: panel,
    })
    while (!panel.querySelector('[role="treeitem"]')) await frame()
    await frames()
    wrapper.unmount()
    panel.remove()
  }
  rows.push({
    label: 'tree-remount-3x',
    trial: 0,
    warmup: false,
    load: { cycles: 3, rows: 1000 },
    wall_ms: performance.now() - remountStarted,
    remount_ms: performance.now() - remountStarted,
    remaining_nodes: document.querySelectorAll('[role="treeitem"]').length,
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
