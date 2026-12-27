import { managedNodeTypes, parseSoftware, software } from '@/api/software'
import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'
import { afterEach, expect, it, vi } from 'vitest'
import { catalog, registerFrameCatalog } from './graph'
import { controller } from './workflow'

afterEach(() => { software.value = undefined; managedNodeTypes.clear(); vi.unstubAllGlobals() })

async function setup() {
  const previous = { id: 'live', nodes: [{ id: 7 }], links: [[9, 7, 0, 8, 0, 'STRING']] }
  const tracker = {
    captureCanvasState: vi.fn(), beforeChange: vi.fn(), afterChange: vi.fn(), updateModified: vi.fn(),
    activeState: previous, initialState: { ...previous, nodes: [] }, undo: vi.fn(), redo: vi.fn(),
  }
  const tab = { path: 'workflows/Live.json', isLoaded: true, isTemporary: true, isModified: true, changeTracker: tracker }
  const other = { ...tab, path: 'workflows/Other.json', isTemporary: false, activeState: { nodes: [{ id: 8 }] }, load: vi.fn() }
  const store = { activeWorkflow: tab, openWorkflows: [tab, other], isOpen: () => true, closeWorkflow: vi.fn() }
  const widget = { name: 'value', value: 'old', callback: vi.fn() }
  const node = {
    id: '7', widgets: [widget], pos: [10, 20], size: [80, 40], inputs: [{ link: 9 }], outputs: [{}],
    serialize: () => ({ id: Number(node.id), pos: node.pos, widgets_values: [widget.value] }),
  }
  const nodes = [node]
  const graph = {
    nodes, setDirtyCanvas: vi.fn(), serialize: () => ({ nodes: nodes.map(n => n.serialize()) }),
    getNodeById: (id: string) => nodes.find(n => n.id === id),
    add: (item: typeof node) => nodes.push(item),
    remove: (item: typeof node) => nodes.splice(nodes.indexOf(item), 1),
  }
  const canvas = { state: {}, ds: { fitToBounds: vi.fn() }, setDirty: vi.fn() }
  const app = {
    extensionManager: { workflow: store, queueSettings: { mode: 'disabled' } },
    ui: { autoQueueEnabled: false, autoQueueMode: '' },
    rootGraphOrUndefined: graph, canvas, isGraphReady: true, loadGraphData: vi.fn(),
  }
  const lite = { registered_node_types: { Demo: {} }, createNode: () => ({ ...node, id: '9' }) }
  vi.stubGlobal('window', { app, LiteGraph: lite })
  const run = controller(app as unknown as ComfyApp)
  const listing = await run('list_canvas', {})
  const tabs = (listing.data as { workflows: { canvas_id: number }[] }).workflows
  return { run, app, node, store, canvas, tracker, widget, nodes, lite, background: other,
    canvas_id: tabs[0]!.canvas_id, other: tabs[1]!.canvas_id }
}

it.each([true, false])('loads background drafts before deciding to discard (temporary=%s)', async temporary => {
  const { run, background, other, store } = await setup()
  Object.assign(background, { isLoaded: false, isTemporary: temporary, isModified: false, activeState: null })
  background.load.mockImplementation(async () => {
    Object.assign(background, { isLoaded: true, isModified: !temporary, activeState: { nodes: [{ id: 8 }] } })
  })
  await expect(run('close_workflow', { canvas_id: other })).rejects.toThrow('DISCARD_CONFIRMATION_REQUIRED')
  expect(background.load).toHaveBeenCalledOnce()
  expect(store.closeWorkflow).not.toHaveBeenCalled()
  expect(store.activeWorkflow.path).toBe('workflows/Live.json')
})

it('does not close a background tab when loading its draft fails', async () => {
  const { run, background, other, store } = await setup()
  background.isLoaded = false
  background.load.mockRejectedValue(new Error('draft unavailable'))
  await expect(run('close_workflow', { canvas_id: other })).rejects.toThrow('draft unavailable')
  expect(store.closeWorkflow).not.toHaveBeenCalled()
})

it('uses the host recovery snapshot for a malformed replacement without changing history', async () => {
  const { run, app, tracker, canvas_id, store } = await setup()
  const original = tracker.activeState
  const saved = tracker.initialState
  const workflow = { version: 0.4, nodes: [], links: [], groups: [{ title: 'Missing bounds' }] }
  app.loadGraphData.mockResolvedValue(false)
  await expect(run('update_workflow', { canvas_id, workflow })).rejects.toThrow('WORKFLOW_LOAD_FAILED')
  expect(app.loadGraphData).toHaveBeenCalledWith({ ...workflow, id: 'live' }, true, false, store.activeWorkflow)
  expect(tracker.activeState).toBe(original)
  expect(tracker.initialState).toBe(saved)
  expect(tracker.updateModified).not.toHaveBeenCalled()
  expect(store.activeWorkflow.isModified).toBe(true)
})

it('records a successful replacement against the original saved state', async () => {
  const { run, app, tracker, canvas_id } = await setup()
  const original = tracker.activeState
  const saved = tracker.initialState
  app.loadGraphData.mockImplementation(async state => {
    tracker.initialState = tracker.activeState = state
    return true
  })
  await run('update_workflow', { canvas_id, workflow: { version: 0.4, nodes: [], links: [] } })
  expect(tracker.initialState).toBe(saved)
  expect(tracker.activeState).toBe(original)
  expect(tracker.updateModified).toHaveBeenCalledOnce()
})

it.each(['modern', 'legacy'])('blocks execution-triggering edits before capture in %s change mode', async mode => {
  const { run, app, tracker, canvas_id, widget } = await setup()
  if (mode === 'modern') app.extensionManager.queueSettings.mode = 'change'
  else Object.assign(app.ui, { autoQueueEnabled: true, autoQueueMode: 'change' })
  const change = { node_id: 7, parameters: { value: 'changed' } }
  const commands = {
    update_node: { canvas_id, ...change },
    edit_workflow: { canvas_id, operations: [{ op: 'update_node', ...change }] },
    undo: { canvas_id }, redo: { canvas_id },
    update_workflow: { canvas_id, workflow: { version: 0.4, nodes: [], links: [] } },
    create_workflow: { name: 'New' },
  }
  for (const [op, args] of Object.entries(commands)) {
    await expect(run(op, args)).rejects.toThrow('AUTO_QUEUE_ON_CHANGE')
  }
  expect(tracker.captureCanvasState).not.toHaveBeenCalled()
  expect(tracker.beforeChange).not.toHaveBeenCalled()
  expect(tracker.undo).not.toHaveBeenCalled()
  expect(tracker.redo).not.toHaveBeenCalled()
  expect(widget.value).toBe('old')
  expect(await run('get_node', { canvas_id, node_id: 7 })).toMatchObject({ ok: true })
})

it('reads, edits, connects and removes native node zero', async () => {
  const { run, canvas_id, node, nodes, widget } = await setup()
  node.id = '0'
  const target = { ...node, id: '3' }
  Object.assign(target, { inputs: [{ link: null }] })
  const connect = vi.fn(() => ({ id: 1, serialize: () => [1, 0, 0, 3, 0, 'STRING'] }))
  Object.assign(node, { connect })
  nodes.push(target)
  expect(await run('get_node', { canvas_id, node_id: 0 })).toMatchObject({ data: { node: { id: 0 } } })
  const operations = [
    { op: 'update_node', node_id: 0, parameters: { value: 'zero' } },
    { op: 'connect', from: [0, 0], to: [3, 0] },
  ]
  expect(await run('edit_workflow', { canvas_id, operations })).toMatchObject({ ok: true })
  expect(connect).toHaveBeenCalledWith(0, target, 0)
  expect(widget.value).toBe('zero')
  expect(await run('delete_node', { canvas_id, node_id: 0 })).toMatchObject({ data: { removed_node_id: 0 } })
  expect(nodes).toEqual([target])
})

it('reads browser edits and isolates background tabs', async () => {
  const { run, node, canvas_id, other } = await setup()
  node.pos = [55, 70]
  expect(await run('get_node', { canvas_id, node_id: 7 })).toMatchObject({ data: { node: { pos: [55, 70] } } })
  expect(await run('get_node', { canvas_id: other, node_id: 8 })).toMatchObject({ data: { node: { id: 8 } } })
  await expect(run('delete_node', { canvas_id: -1, node_id: 7 })).rejects.toThrow('CANVAS_NOT_FOUND')
})

it('matches numeric JSON IDs to live string IDs and preserves unrelated fields', async () => {
  const { run, widget, canvas_id, node } = await setup()
  const result = await run('update_node', { canvas_id, node_id: 7, parameters: { value: 'Orion' } })
  expect(result).toMatchObject({ data: { node_id: 7, parameters: { value: 'Orion' } } })
  expect(widget.callback).toHaveBeenCalledOnce()
  expect(node.pos).toEqual([10, 20])
})

it('groups edits in one undo entry and stops at the first failure', async () => {
  const { run, tracker, canvas_id, widget } = await setup()
  const update = { op: 'update_node', node_id: 7, parameters: { value: 'first' } }
  const operations = [update, { ...update, node_id: 99 }, { ...update, parameters: { value: 'last' } }]
  const result = await run('edit_workflow', { canvas_id, operations })
  expect(result).toMatchObject({ ok: false, data: { failed_index: 1 }, error: 'NODE_NOT_FOUND' })
  expect(widget.value).toBe('first')
  expect(tracker.beforeChange).toHaveBeenCalledOnce()
  expect(tracker.afterChange).toHaveBeenCalledOnce()
})

it('fits the first node without waiting for an animation frame', async () => {
  const { run, nodes, canvas, canvas_id } = await setup()
  nodes.length = 0
  await run('add_node', { canvas_id, type: 'Demo', position: [200, 300] })
  expect(canvas.ds.fitToBounds).toHaveBeenCalledOnce()
  expect(nodes[0]?.pos).toEqual([200, 300])
})

it('stores each library member in its own source widget and records each addition in host history', async () => {
  const { run, canvas_id, tracker, lite, node, nodes } = await setup()
  const type = 'AstroPhotoFileSource'
  Object.assign(lite.registered_node_types, { [type]: {} })
  lite.createNode = () => {
    const source = { name: 'source', value: '', callback: vi.fn() }
    const added = { ...node, id: String(nodes.length + 10), widgets: [source], title: '', type }
    added.serialize = () => ({
      id: Number(added.id), pos: added.pos, widgets_values: [source.value], title: added.title, type,
    })
    return added
  }
  for (const [index, source] of ['asset:library:8:21', 'asset:library:8:22'].entries()) {
    const title = `Member ${index + 1}.fit`
    const args = { canvas_id, type, title, parameters: { source } }
    expect(await run('add_node', args)).toMatchObject({ ok: true, data: { node_id: 11 + index, parameters: { source } } })
    expect(await run('get_node', { canvas_id, node_id: 11 + index }))
      .toMatchObject({ ok: true, data: { node: { title, type, widgets_values: [source] } } })
  }
  expect(nodes[1]?.widgets[0]?.value).toBe('asset:library:8:21')
  expect(tracker.beforeChange).toHaveBeenCalledTimes(2)
  expect(tracker.afterChange).toHaveBeenCalledTimes(2)
})

it('rejects unavailable types, occupied inputs and unknown parameters before mutation', async () => {
  const { run, canvas_id, nodes, node } = await setup()
  await expect(run('add_node', { canvas_id, type: 'Unavailable' })).rejects.toThrow('UNKNOWN_NODE_TYPE')
  await expect(run('connect_nodes', { canvas_id, source_node_id: 7, target_node_id: 7, source_slot: 0, target_slot: 0 }))
    .rejects.toThrow('INPUT_OCCUPIED')
  await expect(run('update_node', { canvas_id, node_id: 7, position: [0, 0], parameters: { bad: 2 } }))
    .rejects.toThrow('UNKNOWN_WIDGET')
  expect(nodes).toHaveLength(1)
  expect(node.pos).toEqual([10, 20])
})

it('requires confirmation to close and cannot rename a saved file', async () => {
  const { run, store, canvas_id, other } = await setup()
  await expect(run('close_workflow', { canvas_id })).rejects.toThrow('DISCARD_CONFIRMATION_REQUIRED')
  await expect(run('update_workflow', { canvas_id: other, name: 'New' })).rejects.toThrow('SAVED_WORKFLOW')
  expect(store.closeWorkflow).not.toHaveBeenCalled()
})

it('omits the display widget from MCP without changing the host definition', async () => {
  const { run } = await setup()
  const factor = { type: 'FLOAT' }
  const inputs = { factor, astrophoto_view: { type: 'ASTROPHOTO_VIEW' } }
  const registry = { Demo: { nodeData: { inputs, outputs: [] } } }
  vi.stubGlobal('window', { LiteGraph: { registered_node_types: registry } })
  const result = await run('get_node_definition', { type: 'Demo' })
  expect(result.data).toEqual({ type: 'Demo', inputs: { factor }, outputs: [] })
  expect(registry.Demo.nodeData.inputs.astrophoto_view.type).toBe('ASTROPHOTO_VIEW')
})

it('keeps managed software unavailable during a failed status refresh and allows reads of the open graph', async () => {
  const { run, nodes, canvas_id } = await setup()
  const name = { en: 'Demo', zh: 'Demo' }
  managedNodeTypes.add('Demo')
  software.value = parseSoftware({ revision: 1, items: [
    { id: 'demo', name, description: name, enabled: false, available: false, external: null, node_ids: ['Demo'], groups: [] },
  ] })
  expect(await run('list_node', { limit: 1 })).toMatchObject({ data: { total: 0, types: [] } })
  await expect(run('get_node_definition', { type: 'Demo' })).rejects.toThrow('SOFTWARE_DISABLED')
  await expect(run('add_node', { canvas_id, type: 'Demo' })).rejects.toThrow('SOFTWARE_DISABLED')
  const workflow = { version: 1, nodes: [{ id: 3, type: 'Demo' }], links: [] }
  await expect(run('create_workflow', { workflow })).rejects.toThrow('SOFTWARE_DISABLED')
  await expect(run('update_workflow', { canvas_id, workflow: { ...workflow, nodes: [],
    definitions: { subgraphs: [workflow] } } })).rejects.toThrow('SOFTWARE_DISABLED')
  expect(nodes).toHaveLength(1)
  expect(await run('list_workflow_nodes', { canvas_id })).toMatchObject({ ok: true })
  software.value = undefined
  expect(await run('list_node', {})).toMatchObject({ data: { total: 0 } })
  await expect(run('get_node_definition', { type: 'Demo' })).rejects.toThrow('SOFTWARE_DISABLED')
  software.value = parseSoftware({ revision: 2, items: [
    { id: 'demo', name, description: name, enabled: true, available: true, external: null, node_ids: ['Demo'], groups: [] },
  ] })
  expect(await run('list_node', {})).toMatchObject({ data: { total: 1 } })
})

it('finds frame aliases across languages and exposes only the selected language and public ports', () => {
  const frameNodeType = 'ExampleFrameNode'
  vi.stubGlobal('window', { LiteGraph: { registered_node_types: { [frameNodeType]: {} } } })
  const frameNodeFields = {
    inputs: { image: { type: 'IMAGE_PATH' } }, outputs: { image: { type: 'IMAGE_PATH' } },
    parameters: { targetbg: { default: 0.25 } },
  }
  const frameCatalog = {
    en: { ...frameNodeFields, title: 'Stretch', description: 'Stretch image. More.' },
    zh: { ...frameNodeFields, title: '自动拉伸', description: '拉伸图像。更多。' },
    aliases: ['Histogram Stretch'],
  }
  registerFrameCatalog(frameNodeType, ['BOOLEAN', { astrophoto_components: { frameCatalog } }])
  try {
    expect(catalog('list_node', { search: 'histogram' }, 'zh')).toMatchObject({
      total: 1, nodes: [{ title: '自动拉伸', description: '拉伸图像。', outputs: ['IMAGE_PATH'] }],
    })
    expect(catalog('get_node_definition', { type: frameNodeType }, 'en')).toEqual({
      type: frameNodeType, ...frameCatalog.en,
    })
  } finally {
    registerFrameCatalog(frameNodeType, undefined)
  }
})
