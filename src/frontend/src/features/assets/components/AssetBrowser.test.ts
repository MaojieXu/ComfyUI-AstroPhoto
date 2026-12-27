import { shallowMount } from '@vue/test-utils'
import { nextTick, ref } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { createFrontendI18n } from '@/i18n'
import NodeDragPreview from '@/host/components/NodeDragPreview.vue'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import type { MediaType, Owner, Sync } from '../model/types'
import AssetBrowser from './AssetBrowser.vue'

afterEach(() => vi.unstubAllGlobals())

function fixture(media_type: MediaType) {
  const asset = { id: 12, name: 'NGC7000', media_type, file_count: 1 }
  const owner = {
    state: ref({ phase: 'ready' }), offline: ref(false), availableStorageTarget: () => ({ instanceId: 'test' }),
  } as unknown as Owner
  const library = {
    query: ref(''), sort: ref('created'), direction: ref('desc'), selectedId: ref(), visibleTypes: ref([]),
    categories: [media_type], sections: new Map(), expanded: ref([]), instance: ref('test'),
    data: () => ({ items: [asset], total: 1 }), selection: { selectingImages: ref(false) },
  } as unknown as ReturnType<typeof useAssetLibrary>
  const wrapper = shallowMount(AssetBrowser, {
    props: { owner, sync: {} as Sync, library, active: true, importOpen: false },
    global: { plugins: [createFrontendI18n('en')] },
  })
  const tree = wrapper.getComponent(TreeExplorerV2).props() as unknown as Parameters<typeof TreeExplorerV2<unknown>>[0]
  const group = tree.root.children![0]
  return { wrapper, tree, group, row: group.children![0] }
}

function host(source = 'asset:test:12') {
  const canvas = document.body.appendChild(document.createElement('canvas'))
  canvas.getBoundingClientRect = () => new DOMRect(0, 0, 200, 200)
  const node = { widgets: [{ name: 'source', value: '' }] }
  const createNode = vi.fn(() => node)
  const graph = { add: vi.fn((item: typeof node) => expect(item.widgets[0].value).toBe(source)) }
  const selectItems = vi.fn()
  const captureCanvasState = vi.fn()
  vi.stubGlobal('LiteGraph', { createNode })
  vi.stubGlobal('app', {
    isGraphReady: true,
    canvas: { canvas, graph, state: { readOnly: false }, selectItems, convertEventToCanvasOffset: () => [30, 50] },
    extensionManager: { workflow: { activeWorkflow: { changeTracker: { captureCanvasState } } } },
  })
  return { canvas, node, createNode, graph, selectItems, captureCanvasState }
}

function dragEvents() {
  const payload = new Map<string, string>()
  const transfer = {
    setData: (mime: string, value: string) => payload.set(mime, value),
    getData: (mime: string) => payload.get(mime),
    setDragImage: vi.fn(),
  }
  return (type: string) => Object.assign(new MouseEvent(type, { bubbles: true, cancelable: true, clientX: 60, clientY: 80 }),
    { dataTransfer: transfer }) as unknown as DragEvent
}

it('keeps videos out of the image workflow', () => {
  const { tree, row } = fixture('video')
  expect(tree.canDrag!(row)).toBe(false)
})

it.each([
  ['image', 'AstroPhotoFileSource'], ['sequence', 'AstroPhotoFolderSource'],
] as const)('drops a %s asset as a configured native node', async (media, id) => {
  const { canvas, node, createNode, graph, selectItems, captureCanvasState } = host()
  try {
    const { wrapper, tree, group, row } = fixture(media)
    const event = dragEvents()
    expect(tree.canDrag!(group)).toBe(false)
    expect(tree.canDrag!(row)).toBe(true)
    tree.dragNode!(row, event('dragstart'))
    await nextTick()
    expect(wrapper.getComponent(NodeDragPreview).props()).toMatchObject({ id, title: 'NGC7000', x: 60, y: 80 })
    expect(createNode).not.toHaveBeenCalled()
    expect(canvas.dispatchEvent(event('dragover'))).toBe(false)
    canvas.dispatchEvent(event('drop'))
    expect(createNode).toHaveBeenCalledExactlyOnceWith(id, 'NGC7000', { pos: [30, 50] })
    expect(graph.add).toHaveBeenCalledExactlyOnceWith(node)
    expect(selectItems).toHaveBeenCalledExactlyOnceWith([node])
    expect(captureCanvasState).toHaveBeenCalledOnce()
    await nextTick()
    expect(wrapper.findComponent(NodeDragPreview).exists()).toBe(false)
  } finally { canvas.remove() }
})

it('drops a sequence member as a native file node pinned to that file ID', async () => {
  const { canvas, createNode, graph, node } = host('asset:test:12:37')
  const { wrapper, tree } = fixture('sequence')
  try {
    const row = {
      type: 'node' as const, key: 'frame-12-37', label: 'B.fit', icon: 'icon-[lucide--image]',
      data: { parent: { id: 12, name: 'NGC7000', media_type: 'sequence' }, frame: { file: { file_id: 37, name: 'B.fit' }, ordinal: 2 } },
    }
    const event = dragEvents()
    expect(tree.canDrag!(row)).toBe(true)
    tree.dragNode!(row, event('dragstart'))
    await nextTick()
    expect(wrapper.getComponent(NodeDragPreview).props()).toMatchObject({ id: 'AstroPhotoFileSource', title: 'B.fit' })
    canvas.dispatchEvent(event('drop'))
    expect(createNode).toHaveBeenCalledExactlyOnceWith('AstroPhotoFileSource', 'B.fit', { pos: [30, 50] })
    expect(graph.add).toHaveBeenCalledExactlyOnceWith(node)
  } finally {
    wrapper.unmount()
    canvas.remove()
  }
})

it('clears the floating preview and leaves the graph untouched on Escape', async () => {
  const { canvas, createNode } = host()
  try {
    const { wrapper, tree: assetTree, row } = fixture('sequence')
    const event = dragEvents()
    assetTree.dragNode!(row, event('dragstart'))
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    canvas.dispatchEvent(event('drop'))
    await nextTick()
    expect(createNode).not.toHaveBeenCalled()
    expect(wrapper.findComponent(NodeDragPreview).exists()).toBe(false)
  } finally { canvas.remove() }
})
