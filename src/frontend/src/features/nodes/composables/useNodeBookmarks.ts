import { computed, inject, onActivated, onScopeDispose, provide, ref, type InjectionKey, type Ref } from 'vue'
import { nodeBookmarksKey, UnconfirmedBookmarkWrite } from '@/host/nodeBookmarks'
import { buildTree } from '../model/nodeTree'
import type { NodeLibraryItem, TreeNode } from '../model/types'

const storeKey: InjectionKey<{
  readonly bookmarkedRoot: TreeNode
  isBookmarked: (node: NodeLibraryItem) => boolean
  toggleBookmark: (node: NodeLibraryItem) => Promise<void>
}> = Symbol('nodeBookmarks')

export function useNodeBookmarks() {
  return inject(storeKey)!
}

export function provideBookmarks(nodes: Ref<NodeLibraryItem[]>) {
  const host = inject(nodeBookmarksKey, undefined)
  const paths = ref<string[]>([])
  const error = ref<'bookmarkFailure' | 'bookmarkUnknown'>()
  function sync() {
    paths.value = host?.read() ?? []
  }
  onActivated(sync)
  const unsubscribe = host?.subscribe(sync)
  if (unsubscribe) onScopeDispose(unsubscribe)

  const root = computed(() => {
    const byId = new Map(nodes.value.map(node => [node.id, node]))
    const visible: NodeLibraryItem[] = []
    for (const bookmark of paths.value) {
      const categories = bookmark.split('/')
      const id = categories.pop()
      const node = id && byId.get(id)
      if (node) visible.push({ ...node, categories, bookmark })
    }
    return buildTree(visible, 'favorites')
  })

  provide(storeKey, {
    get bookmarkedRoot() { return root.value },
    isBookmarked: node => paths.value.includes(node.bookmark ?? node.id),
    async toggleBookmark(node) {
      if (!host) {
        error.value = 'bookmarkFailure'
        return
      }
      try {
        await host.toggle(node.bookmark ?? node.id)
        error.value = undefined
      } catch (cause) {
        error.value = cause instanceof UnconfirmedBookmarkWrite ? 'bookmarkUnknown' : 'bookmarkFailure'
      } finally {
        // A failed persistence request may still have changed ComfyUI's in-memory setting.
        sync()
      }
    },
  })
  return error
}
