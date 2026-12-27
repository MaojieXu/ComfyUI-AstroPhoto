import { afterEach, expect, it, vi } from 'vitest'
import { observeCanvases, type Snapshot } from './canvasCache'
import { deferred } from '../../tests/support/runtimeFixtures'
import type { Host } from './types'
import { sourcePreparationByNode } from './sourcePreparation'

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

const owned = 'RegisteredNode'
const ordinary = 'LoadImage'
const createNode = (id: number, nodeType = owned, title = 'Input') => ({ title, id, type: nodeType, isSubgraphNode: () => false })
type Tab = { path: string; instanceId: string; activeState?: object }

function setup() {
  vi.useFakeTimers()
  const activeWorkflow: Tab = { path: 'workflows/Unsaved Workflow.json', instanceId: 'first' }
  const other: Tab = { path: 'workflows/night/M31.json', instanceId: 'second' }
  let notifyActionCompleted: () => void = () => {}
  const workflow = {
    activeWorkflow, openWorkflows: [activeWorkflow, other], isBusy: false,
    $onAction(hook: (action: { after: (cb: () => void) => void }) => void) {
      hook({ after: cb => { notifyActionCompleted = cb } })
    },
  }
  const nodes: ReturnType<typeof createNode>[] = []
  const api = new EventTarget()
  const host = { api, extensionManager: { workflow }, rootGraphOrUndefined: { nodes }, isGraphReady: true }
  const publish = vi.fn<(snapshot: Snapshot) => Promise<unknown>>().mockResolvedValue({ canvas_id: 7 })
  vi.stubGlobal('window', { LiteGraph: { registered_node_types: {
    [owned]: { title: 'Default' }, MarkdownNote: { title: 'Markdown Note' },
  } } })
  const cache = observeCanvases(host as unknown as Host, publish, new Set([owned, 'AstroPhotoFileSource']))
  async function change() {
    api.dispatchEvent(new Event('graphChanged'))
    await vi.runAllTimersAsync()
  }
  return { cache, nodes, workflow, publish, api, notifyActionCompleted, change, other }
}

it('reports the preparation and disk failure for the selected source node', async () => {
  const { nodes, api, publish } = setup()
  const sourceNode = Object.assign(createNode(1, 'AstroPhotoFileSource'), { widgets: [{ name: 'source', value: 'asset:test:3' }] })
  const sourcePreparation = deferred<unknown>()
  publish.mockReturnValueOnce(sourcePreparation.promise)
  nodes.push(sourceNode)
  api.dispatchEvent(new Event('graphChanged'))
  await vi.advanceTimersByTimeAsync(80)
  expect(sourcePreparationByNode.get(sourceNode as never)).toBe('preparing')
  sourcePreparation.resolve({ canvas_id: 7, source_failures: { '1': 'disk_full' } })
  await vi.runAllTimersAsync()
  expect(sourcePreparationByNode.get(sourceNode as never)).toBe('disk_full')
})

it('keeps identical workflow paths separate across pages when one closes', async () => {
  const originalCanvasHost = setup()
  const duplicateCanvasHost = setup()
  duplicateCanvasHost.workflow.activeWorkflow.instanceId = 'another-page'
  originalCanvasHost.nodes.push(createNode(1))
  duplicateCanvasHost.nodes.push(createNode(1))
  await originalCanvasHost.change()
  const firstLabel = originalCanvasHost.publish.mock.calls[0][0].canvas
  const secondLabel = duplicateCanvasHost.publish.mock.calls[0][0].canvas
  expect(firstLabel).not.toBe(secondLabel)
  originalCanvasHost.workflow.openWorkflows.shift()
  await originalCanvasHost.change()
  expect(originalCanvasHost.publish).toHaveBeenLastCalledWith({ canvas: firstLabel })
  expect(duplicateCanvasHost.publish).toHaveBeenCalledOnce()
})

it('sends a new library snapshot when the source selection changes', async () => {
  const { nodes, cache, publish, change } = setup()
  const sourceWidget = { name: 'source', value: 'asset:test:3' }
  nodes.push(Object.assign(createNode(1, 'AstroPhotoFileSource'), { widgets: [sourceWidget] }))
  await cache.getScope()
  expect(publish).toHaveBeenLastCalledWith(expect.objectContaining({ nodes: [expect.objectContaining({ asset_locator: 'asset:test:3' })] }))
  sourceWidget.value = 'asset:test:4'
  await change()
  expect(publish).toHaveBeenLastCalledWith(expect.objectContaining({ nodes: [expect.objectContaining({ asset_locator: 'asset:test:4' })] }))
})

it('flushes a new node before prompt serialization and rejects closed scopes', async () => {
  const { nodes, cache, publish, notifyActionCompleted } = setup()
  nodes.push(createNode(1))
  expect(await cache.getScope()).toBe(7)
  expect(await cache.getScope()).toBe(7)
  expect(publish).toHaveBeenCalledTimes(1)
  nodes.pop()
  notifyActionCompleted()
  await expect(cache.getScope()).rejects.toThrow()
})

it('rejects an unacknowledged scope and refreshes the number on reconnect', async () => {
  const { nodes, cache, publish, notifyActionCompleted } = setup()
  const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
  nodes.push(createNode(1))
  publish.mockResolvedValueOnce({ canvas_id: null })
  await expect(cache.getScope()).rejects.toThrow()
  expect(warn).not.toHaveBeenCalled()
  expect(await cache.getScope()).toBe(7)
  const pendingCanvasSync = deferred<unknown>()
  publish.mockReturnValueOnce(pendingCanvasSync.promise)
  nodes.push(createNode(2))
  notifyActionCompleted()
  await vi.advanceTimersByTimeAsync(80)
  cache.disconnect()
  expect(cache.findOwner(7)).toBeUndefined()
  pendingCanvasSync.resolve({ canvas_id: 9 })
  await vi.runAllTimersAsync()
  expect(cache.findOwner(9)).toBeUndefined()
  await expect(cache.getScope()).rejects.toThrow()
  publish.mockRejectedValueOnce(new Error('offline'))
  cache.reconnect()
  await expect(cache.getScope()).rejects.toThrow()
  expect(cache.findOwner(7)).toBeUndefined()
  publish.mockResolvedValueOnce({ canvas_id: 8 })
  cache.reconnect()
  expect(await cache.getScope()).toBe(8)
  publish.mockClear()
  cache.reconnect()
  await vi.runAllTimersAsync()
  expect(await cache.getScope()).toBe(8)
  expect(publish).not.toHaveBeenCalled()
})

it('ignores empty, unloaded and ordinary tabs even with a misleading title', async () => {
  const { nodes, change, publish, other } = setup()
  await vi.runAllTimersAsync()
  nodes.push(createNode(1, ordinary, 'AstroPhoto Cache Test'))
  other.activeState = { nodes: [createNode(3, 'AstroPhotoFake')] }
  await change()
  expect(publish).not.toHaveBeenCalled()
})

it('mirrors every mixed node, then closes only after the last owned instance disappears', async () => {
  const { nodes, change, api, publish, cache: canvasCache } = setup()
  nodes.push(createNode(1, ordinary))
  for (const id of [4, 9]) {
    nodes.push(createNode(id))
    api.dispatchEvent(new Event('graphChanged'))
  }
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenCalledExactlyOnceWith({ canvas: 'first Unsaved Workflow', nodes: [
    { name: 'Input', id: '1', type: ordinary }, { name: 'Input', id: '4', type: owned }, { name: 'Input', id: '9', type: owned },
  ] })
  await change()
  expect(publish).toHaveBeenCalledOnce()
  nodes.pop()
  await change()
  expect(publish.mock.calls[1][0]).toHaveProperty('nodes.length', 2)
  nodes.pop()
  await change()
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'first Unsaved Workflow' })
  nodes.push(createNode(4))
  await change()
  canvasCache.disconnect()
  canvasCache.reconnect()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenCalledTimes(5)
})

it('preserves titles and tracks rename, switching and closure', async () => {
  const { workflow, nodes, other, notifyActionCompleted, publish, change } = setup()
  workflow.isBusy = true
  nodes.push(createNode(7))
  await change()
  expect(publish).not.toHaveBeenCalled()
  workflow.isBusy = false
  await change()
  workflow.activeWorkflow.path = 'workflows/M31.json'
  nodes[0].title = 'Custom'
  notifyActionCompleted()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenLastCalledWith({
    previous: 'first Unsaved Workflow', canvas: 'first M31', nodes: [{ name: 'Custom', id: '7', type: owned }],
  })
  workflow.activeWorkflow = other
  nodes.pop()
  await change()
  expect(publish).toHaveBeenCalledTimes(2)
  workflow.openWorkflows.shift()
  notifyActionCompleted()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'first M31' })
})

it('finds registered nodes inside live and restored subgraphs', async () => {
  const { nodes, other, change, publish } = setup()
  const group = { ...createNode(3, 'group'), isSubgraphNode: () => true, subgraph: { nodes: [createNode(2)] } }
  nodes.push(group)
  other.activeState = {
    nodes: [{ id: 1, type: 'group' }],
    definitions: { subgraphs: [{ id: 'group', name: 'Group', nodes: [{ id: 2, type: owned }] }] },
  }
  await change()
  expect(publish.mock.calls[0][0]).toHaveProperty('nodes.1.id', '3.2')
  expect(publish.mock.calls[1][0]).toHaveProperty('nodes.1', { id: '1.2', name: 'Default', type: owned })
  other.activeState = undefined
  await change()
  expect(publish).toHaveBeenCalledTimes(2)
})

it('closes a restored unloaded tab without deleting its cache during restoration', async () => {
  const { workflow, publish, change, nodes } = setup()
  nodes.push(createNode(1))
  await change()
  expect(publish).toHaveBeenCalledOnce()
  workflow.openWorkflows.pop()
  await change()
  expect(publish.mock.calls.slice(1)).toEqual([[{ canvas: 'second night/M31' }]])
  await change()
  expect(publish).toHaveBeenCalledTimes(2)
})

it('continues updating other canvases while one close fails and retries on the next change', async () => {
  const { workflow, publish, change, nodes, other } = setup()
  const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
  other.activeState = { nodes: [createNode(1)] }
  await change()
  workflow.openWorkflows.pop()
  let failures = 2
  publish.mockImplementation(async body => {
    if (body.canvas === 'second night/M31' && failures-- > 0) throw new Error('locked')
    return { canvas_id: 7 }
  })
  for (const id of [1, 2]) {
    nodes.push(createNode(id))
    await change()
    expect(publish.mock.calls.at(-1)?.[0]).toHaveProperty('nodes.length', id)
  }
  await change()
  expect(warning).toHaveBeenCalledTimes(2)
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'second night/M31' })
  const count = publish.mock.calls.length
  await change()
  expect(publish).toHaveBeenCalledTimes(count)
})

it('isolates a failed update and only resends the unconfirmed snapshot', async () => {
  const { nodes, other, publish, change, cache: canvasCache } = setup()
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  nodes.push(createNode(1))
  other.activeState = { nodes: [createNode(2)] }
  await change()
  nodes.push(createNode(3))
  publish.mockClear()
  publish.mockRejectedValueOnce(new Error('locked'))
  await change()
  expect(canvasCache.findOwner(7)).toBe(other)
  expect(publish.mock.calls.map(([body]) => body.canvas)).toEqual(['first Unsaved Workflow'])
  publish.mockClear()
  await change()
  expect(publish.mock.calls.map(([body]) => body.canvas)).toEqual(['first Unsaved Workflow'])
})

it('keeps frontend-only node titles on tab switch and respects explicit titles', async () => {
  const { workflow, publish, change, nodes, other } = setup()
  nodes.push(createNode(1), createNode(2, 'MarkdownNote', 'Markdown Note'))
  await change()
  const live = workflow.activeWorkflow
  live.activeState = { nodes: [createNode(1), { id: 2, type: 'MarkdownNote' }] }
  workflow.activeWorkflow = other
  nodes.length = 0
  await change()
  expect(publish).toHaveBeenCalledOnce()
  live.activeState = { nodes: [createNode(1), { id: 2, type: 'MarkdownNote', title: 'Notes' }] }
  await change()
  expect(publish.mock.calls.at(-1)?.[0]).toHaveProperty('nodes.1.name', 'Notes')
})

it('orders removal behind an outstanding write', async () => {
  const { nodes, notifyActionCompleted, publish } = setup()
  nodes.push(createNode(1))
  let release!: () => void
  publish.mockImplementationOnce(() => new Promise(resolve => { release = () => resolve({ canvas_id: 7 }) }))
  await vi.advanceTimersByTimeAsync(80)
  nodes.pop()
  notifyActionCompleted()
  await vi.advanceTimersByTimeAsync(80)
  expect(publish).toHaveBeenCalledOnce()
  release()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'first Unsaved Workflow' })
})
