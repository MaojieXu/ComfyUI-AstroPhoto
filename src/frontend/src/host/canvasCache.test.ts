import { afterEach, expect, it, vi } from 'vitest'
import { observeCanvases, type Snapshot } from './canvasCache'
import type { Host } from './types'

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

const owned = 'RegisteredNode'
const ordinary = 'LoadImage'
const node = (id: number, type = owned, title = 'Input') => ({ title, id, type, isSubgraphNode: () => false })
type Tab = { path: string; activeState?: object }

function setup() {
  vi.useFakeTimers()
  const activeWorkflow: Tab = { path: 'workflows/Unsaved Workflow.json' }
  const other: Tab = { path: 'workflows/night/M31.json' }
  let afterAction: () => void = () => {}
  const workflow = {
    activeWorkflow, openWorkflows: [activeWorkflow, other], isBusy: false,
    $onAction(hook: (action: { after: (cb: () => void) => void }) => void) {
      hook({ after: cb => { afterAction = cb } })
    },
  }
  const nodes: ReturnType<typeof node>[] = []
  const api = new EventTarget()
  const host = { api, extensionManager: { workflow }, rootGraphOrUndefined: { nodes }, isGraphReady: true }
  const publish = vi.fn<(snapshot: Snapshot) => Promise<unknown>>().mockResolvedValue({ canvas_id: 7 })
  vi.stubGlobal('window', { LiteGraph: { registered_node_types: {
    [owned]: { title: 'Default' }, MarkdownNote: { title: 'Markdown Note' },
  } } })
  const cache = observeCanvases(host as unknown as Host, publish, new Set([owned]))
  async function change() {
    api.dispatchEvent(new Event('graphChanged'))
    await vi.runAllTimersAsync()
  }
  return { cache, nodes, workflow, publish, api, afterAction, change, other }
}

it('flushes a new node before prompt serialization and rejects closed scopes', async () => {
  const { nodes, cache, publish, afterAction } = setup()
  nodes.push(node(1))
  expect(await cache.scope()).toBe(7)
  expect(await cache.scope()).toBe(7)
  expect(publish).toHaveBeenCalledTimes(1)
  nodes.pop()
  afterAction()
  await expect(cache.scope()).rejects.toThrow()
})

it('rejects an unacknowledged scope and refreshes the number on reconnect', async () => {
  const { nodes, cache, publish } = setup()
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  nodes.push(node(1))
  publish.mockResolvedValueOnce({ canvas_id: null })
  await expect(cache.scope()).rejects.toThrow()
  expect(await cache.scope()).toBe(7)
  publish.mockResolvedValueOnce({ canvas_id: 8 })
  cache.reconnect()
  expect(await cache.scope()).toBe(8)
})

it('ignores empty, unloaded and ordinary tabs even with a misleading title', async () => {
  const { nodes, change, publish, other } = setup()
  await vi.runAllTimersAsync()
  nodes.push(node(1, ordinary, 'AstroPhoto Cache Test'))
  other.activeState = { nodes: [node(3, 'AstroPhotoFake')] }
  await change()
  expect(publish).not.toHaveBeenCalled()
})

it('mirrors every mixed node, then closes only after the last owned instance disappears', async () => {
  const { nodes, change, api, publish, cache } = setup()
  nodes.push(node(1, ordinary))
  for (const id of [4, 9]) {
    nodes.push(node(id))
    api.dispatchEvent(new Event('graphChanged'))
  }
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenCalledExactlyOnceWith({ canvas: 'Unsaved Workflow', nodes: [
    { name: 'Input', id: '1', type: ordinary }, { name: 'Input', id: '4', type: owned }, { name: 'Input', id: '9', type: owned },
  ] })
  await change()
  expect(publish).toHaveBeenCalledOnce()
  nodes.pop()
  await change()
  expect(publish.mock.calls[1][0]).toHaveProperty('nodes.length', 2)
  nodes.pop()
  await change()
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'Unsaved Workflow' })
  nodes.push(node(4))
  await change()
  cache.reconnect()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenCalledTimes(5)
})

it('preserves titles and tracks rename, switching and closure', async () => {
  const { workflow, nodes, other, afterAction, publish, change } = setup()
  workflow.isBusy = true
  nodes.push(node(7))
  await change()
  expect(publish).not.toHaveBeenCalled()
  workflow.isBusy = false
  await change()
  workflow.activeWorkflow.path = 'workflows/M31.json'
  nodes[0].title = 'Custom'
  afterAction()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenLastCalledWith({
    previous: 'Unsaved Workflow', canvas: 'M31', nodes: [{ name: 'Custom', id: '7', type: owned }],
  })
  workflow.activeWorkflow = other
  nodes.pop()
  await change()
  expect(publish).toHaveBeenCalledTimes(2)
  workflow.openWorkflows.shift()
  afterAction()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'M31' })
})

it('finds registered nodes inside live and restored subgraphs', async () => {
  const { nodes, other, change, publish } = setup()
  const group = { ...node(3, 'group'), isSubgraphNode: () => true, subgraph: { nodes: [node(2)] } }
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
  nodes.push(node(1))
  await change()
  expect(publish).toHaveBeenCalledOnce()
  workflow.openWorkflows.pop()
  await change()
  expect(publish.mock.calls.slice(1)).toEqual([[{ canvas: 'night/M31' }]])
  await change()
  expect(publish).toHaveBeenCalledTimes(2)
})

it('continues updating other canvases while one close fails and retries on the next change', async () => {
  const { workflow, publish, change, nodes, other } = setup()
  const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
  other.activeState = { nodes: [node(1)] }
  await change()
  workflow.openWorkflows.pop()
  let failures = 2
  publish.mockImplementation(async body => {
    if (body.canvas === 'night/M31' && failures-- > 0) throw new Error('locked')
    return { canvas_id: 7 }
  })
  for (const id of [1, 2]) {
    nodes.push(node(id))
    await change()
    expect(publish.mock.calls.at(-1)?.[0]).toHaveProperty('nodes.length', id)
  }
  await change()
  expect(warning).toHaveBeenCalledTimes(2)
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'night/M31' })
  const count = publish.mock.calls.length
  await change()
  expect(publish).toHaveBeenCalledTimes(count)
})

it('isolates a failed update and only resends the unconfirmed snapshot', async () => {
  const { nodes, other, publish, change } = setup()
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  nodes.push(node(1))
  other.activeState = { nodes: [node(2)] }
  publish.mockRejectedValueOnce(new Error('locked'))
  await change()
  expect(publish.mock.calls.map(([body]) => body.canvas)).toEqual(['Unsaved Workflow', 'night/M31'])
  publish.mockClear()
  await change()
  expect(publish.mock.calls.map(([body]) => body.canvas)).toEqual(['Unsaved Workflow'])
})

it('keeps frontend-only node titles on tab switch and respects explicit titles', async () => {
  const { workflow, publish, change, nodes, other } = setup()
  nodes.push(node(1), node(2, 'MarkdownNote', 'Markdown Note'))
  await change()
  const live = workflow.activeWorkflow
  live.activeState = { nodes: [node(1), { id: 2, type: 'MarkdownNote' }] }
  workflow.activeWorkflow = other
  nodes.length = 0
  await change()
  expect(publish).toHaveBeenCalledOnce()
  live.activeState = { nodes: [node(1), { id: 2, type: 'MarkdownNote', title: 'Notes' }] }
  await change()
  expect(publish.mock.calls.at(-1)?.[0]).toHaveProperty('nodes.1.name', 'Notes')
})

it('orders removal behind an outstanding write', async () => {
  const { nodes, afterAction, publish } = setup()
  nodes.push(node(1))
  let release!: () => void
  publish.mockImplementationOnce(() => new Promise(resolve => { release = () => resolve({ canvas_id: 7 }) }))
  await vi.advanceTimersByTimeAsync(80)
  nodes.pop()
  afterAction()
  await vi.advanceTimersByTimeAsync(80)
  expect(publish).toHaveBeenCalledOnce()
  release()
  await vi.runAllTimersAsync()
  expect(publish).toHaveBeenLastCalledWith({ canvas: 'Unsaved Workflow' })
})
