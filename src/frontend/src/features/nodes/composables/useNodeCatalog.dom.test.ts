import { parseSoftware, software } from '@/api/software'
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, KeepAlive, nextTick, ref } from 'vue'
import { expect, it, vi } from 'vitest'
import { catalogKey, catalogSource, type CatalogNode, type LoadNodes } from '@/host/nodeCatalog'
import { createFrontendI18n } from '@/i18n'
import { useNodeCatalog } from './useNodeCatalog'

const items = [
  { id: 'A', title: 'Alpha', aliases: ['first'], categories: ['Common Nodes', 'Group'] },
  { id: 'B', title: 'Beta', aliases: [], categories: ['Other'] },
]

async function render(load: LoadNodes) {
  let catalog!: ReturnType<typeof useNodeCatalog>
  const active = ref(true)
  const source = catalogSource(load, 'https://host/extensions/pack/main.js')
  const i18n = createFrontendI18n('en')
  const page = defineComponent(() => {
    catalog = useNodeCatalog()
    return () => null
  })
  mount(() => h(KeepAlive, () => active.value ? h(page) : null), {
    global: { plugins: [i18n], provide: { [catalogKey]: source } },
  })
  await flushPromises()
  return { catalog, active, source, locale: i18n.global.locale }
}

it('preserves manual expansion across language changes and temporary search expansion', async () => {
  const { catalog, locale } = await render(async () => items)
  catalog.expandedKeys.value = ['all/Common Nodes']
  locale.value = 'zh'
  await nextTick()
  expect(catalog.root.value.children?.[0].label).toBe('公用节点')
  expect(catalog.expandedKeys.value).toEqual(['all/Common Nodes'])
  catalog.searchQuery.value = 'FIRST'
  await nextTick()
  expect(catalog.visible.value.map(node => node.id)).toEqual(['A'])
  expect(catalog.expandedKeys.value).toContain('all/Common Nodes/Group')
  catalog.searchQuery.value = ''
  expect(catalog.expandedKeys.value).toEqual(['all/Common Nodes'])
})

it('drops stale responses and does not strand a filter when its source disappears', async () => {
  let resolveFirst!: (nodes: CatalogNode[]) => void
  const load = vi.fn<LoadNodes>()
    .mockReturnValueOnce(new Promise(resolve => { resolveFirst = resolve }))
    .mockResolvedValueOnce(items)
    .mockResolvedValueOnce([items[1]])
  const { catalog, active } = await render(load)
  active.value = false
  await nextTick()
  expect(load.mock.calls[0][0].aborted).toBe(true)
  active.value = true
  await flushPromises()
  resolveFirst([])
  await flushPromises()
  expect(catalog.visible.value).toHaveLength(2)
  catalog.nodeFilters.value.Other = false
  expect(catalog.visible.value.map(node => node.id)).toEqual(['A'])
  await catalog.refresh()
  expect(catalog.visible.value.map(node => node.id)).toEqual(['B'])
})

it('reuses even an empty snapshot across ten activations, then reloads after reconnect', async () => {
  const load = vi.fn<LoadNodes>().mockResolvedValueOnce([]).mockResolvedValue(items)
  const { active, catalog, source } = await render(load)
  for (let i = 0; i < 10; i++) {
    active.value = false
    await nextTick()
    active.value = true
    await nextTick()
  }
  expect(load).toHaveBeenCalledOnce()
  active.value = false
  await nextTick()
  source.invalidate()
  expect(load).toHaveBeenCalledOnce()
  active.value = true
  await flushPromises()
  expect(load).toHaveBeenCalledTimes(2)
  expect(catalog.visible.value).toHaveLength(2)
})

it('prefers fresh host definitions over a late fetch and keeps canonical folder keys', async () => {
  let finish!: (rows: CatalogNode[]) => void
  const load = vi.fn<LoadNodes>(() => new Promise(resolve => { finish = resolve }))
  const { source, catalog, locale } = await render(load)
  source.publish([{ name: 'N', python_module: 'custom_nodes.pack', category: 'AstroPhoto/公用节点' }])
  expect(load.mock.calls[0][0].aborted).toBe(true)
  finish(items)
  await flushPromises()
  expect(catalog.visible.value.map(row => row.id)).toEqual(['N'])
  expect(catalog.root.value.children?.[0].label).toBe('Common Nodes')
  locale.value = 'zh'
  expect(catalog.root.value.children?.[0].label).toBe('公用节点')
  source.publish([])
  expect(catalog.visible.value).toEqual([])
})

it('retries a failed first load on return and supersedes a pending read on reconnect', async () => {
  const load = vi.fn<LoadNodes>().mockRejectedValueOnce(new Error('offline'))
    .mockReturnValueOnce(new Promise(() => {})).mockResolvedValue(items)
  const { source, catalog, active } = await render(load)
  expect(catalog.failed.value).toBe(true)
  active.value = false
  await nextTick()
  active.value = true
  await nextTick()
  source.invalidate()
  expect(load.mock.calls[1][0].aborted).toBe(true)
  await flushPromises()
  expect(catalog.visible.value).toHaveLength(2)
})

it('updates search and favorite candidates without changing the source or query', async () => {
  const load = vi.fn(async () => items)
  const { catalog } = await render(load)
  catalog.searchQuery.value = 'first'
  const name = { en: 'Demo', zh: 'Demo' }
  try {
    software.value = parseSoftware({ revision: 1, items: [
      { id: 'demo', enabled: true, available: false, name, description: name, external: null, groups: [], node_ids: ['A'] },
    ] })
    expect(catalog.visible.value).toEqual([])
    software.value = parseSoftware({ revision: 2, items: [] })
    expect(catalog.visible.value.map(node => node.id)).toEqual(['A'])
    expect(catalog.searchQuery.value).toBe('first')
    expect(load).toHaveBeenCalledOnce()
  } finally {
    software.value = undefined
  }
})
