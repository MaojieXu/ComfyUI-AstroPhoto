import { mount } from '@vue/test-utils'
import { defineComponent, h, KeepAlive, ref } from 'vue'
import { expect, it, vi } from 'vitest'
import { nodeBookmarksKey, nodeBookmarks } from '@/host/nodeBookmarks'
import { provideBookmarks, useNodeBookmarks } from './useNodeBookmarks'

const item = { id: 'A', title: 'Example', label: 'Example', aliases: [], categories: ['Group'] }

function render(adapter?: ReturnType<typeof nodeBookmarks>) {
  const nodes = ref([item])
  let paths = ['Saved/A', 'Other']
  let change!: () => void
  const host = {
    read: () => paths,
    subscribe: (listener: () => void) => {
      change = listener
      return vi.fn()
    },
    toggle: vi.fn<() => Promise<void>>(),
  }
  let store!: ReturnType<typeof useNodeBookmarks>
  let failed!: ReturnType<typeof provideBookmarks>
  const child = defineComponent(() => {
    store = useNodeBookmarks()
    return () => null
  })
  const provider = defineComponent(() => {
    failed = provideBookmarks(nodes)
    return () => h(child)
  })
  mount(() => h(KeepAlive, () => h(provider)), { global: { provide: { [nodeBookmarksKey]: adapter ?? host } } })
  return { nodes, store, failed, host, silent(next: string[]) { paths = next }, external(next: string[]) { paths = next; change() } }
}

it('hides unavailable nodes without deleting bookmarks and restores their folder', () => {
  const { nodes, store, host } = render()
  nodes.value = []
  expect(store.bookmarkedRoot.children).toEqual([])
  nodes.value = [item]
  expect(store.bookmarkedRoot.children?.[0].children?.[0].data?.bookmark).toBe('Saved/A')
  expect(host.toggle).not.toHaveBeenCalled()
})

it('reports failed persistence and follows the current host state without replay', async () => {
  const { store, host, failed, external, silent } = render()
  host.toggle.mockImplementationOnce(async () => {
    silent(['Saved/A', 'A'])
    throw new Error('Save failed')
  })
  await store.toggleBookmark(item)
  expect(failed.value).toBe('bookmarkFailure')
  expect(store.isBookmarked(item)).toBe(true)
  expect(host.toggle).toHaveBeenCalledOnce()
  external(['Saved/A'])
  expect(store.isBookmarked(item)).toBe(false)
  await store.toggleBookmark(item)
  expect(failed.value).toBeUndefined()
})

it.each([
  ['refused', false, 'bookmarkFailure'],
  ['indeterminate', true, 'bookmarkUnknown'],
] as const)('interprets a resolved %s outcome without replay', async (status, retained, message) => {
  let paths: string[] = []
  const set = vi.fn(async (_key: string, value: unknown) => {
    if (retained) paths = value as string[]
    return { status }
  })
  const adapter = nodeBookmarks({ get: <T,>() => paths as T, set }, new EventTarget())
  const { store, failed } = render(adapter)
  await store.toggleBookmark(item)
  expect(failed.value).toBe(message)
  expect(store.isBookmarked(item)).toBe(retained)
  expect(set).toHaveBeenCalledOnce()
})
