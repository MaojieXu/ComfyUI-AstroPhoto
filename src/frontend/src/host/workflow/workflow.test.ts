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
  const store = { activeWorkflow: tab, openWorkflows: [tab, other], isOpen: () => true, closeWorkflow: vi.fn(),
    getWorkflowByPath: vi.fn(), saveWorkflow: vi.fn(), saveAs: vi.fn(), syncWorkflowsResult: vi.fn().mockResolvedValue(true) }
  const widget = { name: 'value', value: 'old', callback: vi.fn() }
  const node = {
    id: '7', widgets: [widget], pos: [10, 20], size: [80, 40], inputs: [{ link: 9 }], outputs: [{}],
    serialize: () => ({ id: Number(node.id), pos: node.pos, widgets_values: [widget.value] }),
  }
  const nodes = [node]
  const graph = {
    nodes, links: new Map(), setDirtyCanvas: vi.fn(), serialize: () => ({ nodes: nodes.map(n => n.serialize()) }),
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
  const tabs = (listing.data as { workflows: { canvas_id: number; version: number }[] }).workflows
  return { run, app, node, store, canvas, tracker, widget, nodes, lite, background: other,
    canvas_id: tabs[0]!.canvas_id, version: tabs[0]!.version, other: tabs[1]!.canvas_id, otherVersion: tabs[1]!.version }
}

it.each([true, false])('loads background drafts before deciding to discard (temporary=%s)', async temporary => {
  const { run, background, other, store } = await setup()
  Object.assign(background, { isLoaded: false, isTemporary: temporary, isModified: false, activeState: null })
  background.load.mockImplementation(async () => {
    Object.assign(background, { isLoaded: true, isModified: !temporary, activeState: { nodes: [{ id: 8 }] } })
  })
  const backgroundResult = await run('get_workflow', { canvas_id: other })
  const backgroundVersion = (backgroundResult.data as { version: number }).version
  await expect(run('close_workflow', { canvas_id: other, expected_version: backgroundVersion }))
    .rejects.toThrow('DISCARD_CONFIRMATION_REQUIRED')
  expect(background.load).toHaveBeenCalledOnce()
  expect(store.closeWorkflow).not.toHaveBeenCalled()
  expect(store.activeWorkflow.path).toBe('workflows/Live.json')
})

it('does not close a background tab when loading its draft fails', async () => {
  const { run, background, other, store } = await setup()
  background.isLoaded = false
  background.load.mockRejectedValue(new Error('draft unavailable'))
  await expect(run('close_workflow', { canvas_id: other, expected_version: 1 })).rejects.toThrow('draft unavailable')
  expect(store.closeWorkflow).not.toHaveBeenCalled()
})

it('uses the host recovery snapshot for a malformed replacement without changing history', async () => {
  const { run, app, tracker, canvas_id, store, version } = await setup()
  const original = tracker.activeState
  const saved = tracker.initialState
  const workflow = { version: 0.4, nodes: [], links: [], groups: [{ title: 'Missing bounds' }] }
  app.loadGraphData.mockResolvedValue(false)
  await expect(run('update_workflow', { canvas_id, expected_version: version, workflow })).rejects.toThrow('WORKFLOW_LOAD_FAILED')
  expect(app.loadGraphData).toHaveBeenCalledWith({ ...workflow, id: 'live' }, true, false, store.activeWorkflow)
  expect(tracker.activeState).toBe(original)
  expect(tracker.initialState).toBe(saved)
  expect(tracker.updateModified).not.toHaveBeenCalled()
  expect(store.activeWorkflow.isModified).toBe(true)
})

it('records a successful replacement against the original saved state', async () => {
  const { run, app, tracker, canvas_id, version } = await setup()
  const original = tracker.activeState
  const saved = tracker.initialState
  app.loadGraphData.mockImplementation(async state => {
    tracker.initialState = tracker.activeState = state
    return true
  })
  await run('update_workflow', { canvas_id, expected_version: version, workflow: { version: 0.4, nodes: [], links: [] } })
  expect(tracker.initialState).toBe(saved)
  expect(tracker.activeState).toBe(original)
  expect(tracker.updateModified).toHaveBeenCalledOnce()
})

it.each(['modern', 'legacy'])('blocks execution-triggering edits before capture in %s change mode', async mode => {
  const { run, app, tracker, canvas_id, widget, version } = await setup()
  if (mode === 'modern') app.extensionManager.queueSettings.mode = 'change'
  else Object.assign(app.ui, { autoQueueEnabled: true, autoQueueMode: 'change' })
  const change = { node_id: 7, parameters: { value: 'changed' } }
  const commands = {
    update_node: { canvas_id, expected_version: version, ...change },
    edit_workflow: { canvas_id, expected_version: version, operations: [{ op: 'update_node', ...change }] },
    undo: { canvas_id, expected_version: version }, redo: { canvas_id, expected_version: version },
    update_workflow: { canvas_id, expected_version: version, workflow: { version: 0.4, nodes: [], links: [] } },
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

it('reads browser edits and isolates background tabs', async () => {
  const { run, node, canvas_id, other } = await setup()
  node.pos = [55, 70]
  expect(await run('get_node', { canvas_id, node_id: 7 })).toMatchObject({ data: { node: { pos: [55, 70] } } })
  expect(await run('get_node', { canvas_id: other, node_id: 8 })).toMatchObject({ data: { node: { id: 8 } } })
  await expect(run('delete_node', { canvas_id: -1, node_id: 7 })).rejects.toThrow('CANVAS_NOT_FOUND')
})

it('matches numeric JSON IDs to live string IDs and preserves unrelated fields', async () => {
  const { run, widget, canvas_id, node, version } = await setup()
  const result = await run('update_node', { canvas_id, node_id: 7, expected_version: version, parameters: { value: 'Orion' } })
  expect(result).toMatchObject({ data: { node_id: 7, parameters: { value: 'Orion' } } })
  expect(widget.callback).toHaveBeenCalledOnce()
  expect(node.pos).toEqual([10, 20])
})

it('rejects an edit after the user changes the target canvas', async () => {
  const { run, widget, canvas_id, node, version } = await setup()
  node.pos = [55, 70]
  await expect(run('update_node', { canvas_id, node_id: 7, expected_version: version, parameters: { value: 'Orion' } }))
    .rejects.toThrow('CANVAS_CHANGED')
  expect(widget.value).toBe('old')
})

it('rejects a current-tab edit when the user changes the active workflow', async () => {
  const { run, store: workflowStore, background, canvas_id: canvasId, version, widget } = await setup()
  workflowStore.activeWorkflow = background
  await expect(run('update_node', {
    canvas_id: canvasId, node_id: 7, expected_version: version, require_active: true, parameters: { value: 'Orion' },
  })).rejects.toThrow('CANVAS_CHANGED')
  expect(widget.value).toBe('old')
})

it('saves a separate workflow through the host without changing the source', async () => {
  const { run, app, store: workflowStore, canvas_id: canvasId, version } = await setup()
  const sourceWorkflow = workflowStore.activeWorkflow
  const copy = { ...sourceWorkflow, isModified: false, path: 'workflows/Copy.json', load: vi.fn(), save: vi.fn() }
  workflowStore.saveAs.mockReturnValue(copy)
  app.loadGraphData.mockImplementation(async () => { workflowStore.activeWorkflow = copy; return true })
  const saveResult = await run('save_workflow_as', { canvas_id: canvasId, expected_version: version, name: 'Copy' })
  expect(workflowStore.saveAs).toHaveBeenCalledWith(sourceWorkflow, 'workflows/Copy.json')
  expect(copy.load).toHaveBeenCalledOnce()
  expect(copy.save).toHaveBeenCalledOnce()
  expect(saveResult.data).toMatchObject({ name: 'Copy', activated: true })
})

it('does not overwrite an existing workflow while saving a copy', async () => {
  const { run, store: workflowStore, canvas_id: canvasId, version } = await setup()
  workflowStore.getWorkflowByPath.mockReturnValue(workflowStore.activeWorkflow)
  await expect(run('save_workflow_as', { canvas_id: canvasId, expected_version: version, name: 'Live' }))
    .rejects.toThrow('NAME_IN_USE')
  expect(workflowStore.saveAs).not.toHaveBeenCalled()
})

it('reads named background controls without activating the tab and returns definitions in order', async () => {
  const { run, other, background, app, lite } = await setup()
  Object.assign(background, { activeState: { nodes: [{ id: 0, type: 'Demo', widgets_values_named: { linked: false, targetbg: 0 } }] } })
  Object.assign(lite.registered_node_types, { Second: {} })
  expect(await run('get_node', { canvas_id: other, node_id: 0 })).toMatchObject({
    data: { parameters: { linked: false, targetbg: 0 }, active: false },
  })
  expect(await run('get_node_definition', { types: ['Second', 'Demo'] })).toMatchObject({
    data: { definitions: [{ type: 'Second' }, { type: 'Demo' }] },
  })
  expect(app.loadGraphData).not.toHaveBeenCalled()
})

it('requires a fresh confirmation for the exact closed destination before overwriting', async () => {
  const { run, store: workflowStore, canvas_id: canvasId, version } = await setup()
  const destinationWorkflow = { path: 'workflows/Copy.json', lastModified: 10, isTemporary: false, isModified: false }
  workflowStore.getWorkflowByPath.mockReturnValue(destinationWorkflow)
  workflowStore.isOpen = (candidate?: unknown) => candidate === workflowStore.activeWorkflow
  const saveArguments = { canvas_id: canvasId, expected_version: version, name: 'Copy' }
  const conflictReply = await run('save_workflow_as', saveArguments)
  expect(conflictReply).toMatchObject({ ok: false, error: 'NAME_IN_USE' })
  const confirmationId = 'overwrite_confirmation' in conflictReply.data && conflictReply.data.overwrite_confirmation
  destinationWorkflow.lastModified++
  await expect(run('save_workflow_as', { ...saveArguments, overwrite_confirmation: confirmationId }))
    .rejects.toThrow('OVERWRITE_CONFIRMATION_INVALID')
  expect(workflowStore.saveAs).not.toHaveBeenCalled()
  const renewedConflict = await run('save_workflow_as', saveArguments)
  const confirmedCopy = { ...workflowStore.activeWorkflow, isModified: false, path: destinationWorkflow.path, load: vi.fn(), save: vi.fn() }
  workflowStore.saveAs.mockReturnValue(confirmedCopy)
  await run('save_workflow_as', { ...saveArguments,
    overwrite_confirmation: 'overwrite_confirmation' in renewedConflict.data && renewedConflict.data.overwrite_confirmation })
  expect(confirmedCopy.save).toHaveBeenCalledExactlyOnceWith({ overwrite: true })
})

it('rejects a missing batch target before changing any widget', async () => {
  const { run, tracker, canvas_id, widget, version } = await setup()
  const update = { op: 'update_node', node_id: 7, parameters: { value: 'first' } }
  const operations = [update, { ...update, node_id: 99 }, { ...update, parameters: { value: 'last' } }]
  const result = await run('edit_workflow', { canvas_id, expected_version: version, operations })
  expect(result).toMatchObject({ ok: false, data: { failed_index: 1 }, error: 'NODE_NOT_FOUND' })
  expect(widget.value).toBe('old')
  expect(widget.callback).not.toHaveBeenCalled()
  expect(tracker.beforeChange).toHaveBeenCalledOnce()
  expect(tracker.afterChange).toHaveBeenCalledOnce()
})

it('fits the first node without waiting for an animation frame', async () => {
  const { run, nodes, canvas, canvas_id } = await setup()
  nodes.length = 0
  const listing = await run('list_canvas', {})
  const canvasVersion = (listing.data as { workflows: { version: number }[] }).workflows[0]!.version
  await run('add_node', { canvas_id, expected_version: canvasVersion, type: 'Demo', position: [200, 300] })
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
    const listing = await run('list_canvas', {})
    const canvasVersion = (listing.data as { workflows: { version: number }[] }).workflows[0]!.version
    const args = { canvas_id, expected_version: canvasVersion, type, title, parameters: { source } }
    expect(await run('add_node', args)).toMatchObject({ ok: true, data: { node_id: 11 + index, parameters: { source } } })
    expect(await run('get_node', { canvas_id, node_id: 11 + index }))
      .toMatchObject({ ok: true, data: { node: { title, type, widgets_values: [source] } } })
  }
  expect(nodes[1]?.widgets[0]?.value).toBe('asset:library:8:21')
  expect(tracker.beforeChange).toHaveBeenCalledTimes(2)
  expect(tracker.afterChange).toHaveBeenCalledTimes(2)
})

it('rejects unavailable types and unknown parameters before mutation', async () => {
  const { run, canvas_id, nodes, node, version } = await setup()
  await expect(run('add_node', { canvas_id, expected_version: version, type: 'Unavailable' })).rejects.toThrow('UNKNOWN_NODE_TYPE')
  await expect(run('update_node', { canvas_id, expected_version: version, node_id: 7, position: [0, 0], parameters: { bad: 2 } }))
    .rejects.toThrow('UNKNOWN_WIDGET')
  expect(nodes).toHaveLength(1)
  expect(node.pos).toEqual([10, 20])
})

it('requires confirmation to close and cannot rename a saved file', async () => {
  const { run, store: workflowStore, canvas_id, other, version, otherVersion } = await setup()
  await expect(run('close_workflow', { canvas_id, expected_version: version })).rejects.toThrow('DISCARD_CONFIRMATION_REQUIRED')
  await expect(run('update_workflow', { canvas_id: other, expected_version: otherVersion, name: 'New' })).rejects.toThrow('SAVED_WORKFLOW')
  expect(workflowStore.closeWorkflow).not.toHaveBeenCalled()
})

it('omits the display widget from MCP without changing the host definition', async () => {
  const { run } = await setup()
  const factor = { type: 'FLOAT' }
  const inputs = { factor, astrophoto_view: { type: 'ASTROPHOTO_VIEW' } }
  const registry = { Demo: { nodeData: { inputs, outputs: [] } } }
  vi.stubGlobal('window', { LiteGraph: { registered_node_types: registry } })
  const definitionResult = await run('get_node_definition', { type: 'Demo' })
  expect(definitionResult.data).toEqual({ type: 'Demo', inputs: { factor }, outputs: [] })
  expect(registry.Demo.nodeData.inputs.astrophoto_view.type).toBe('ASTROPHOTO_VIEW')
})

it('keeps managed software unavailable during a failed status refresh and allows reads of the open graph', async () => {
  const { run, nodes, canvas_id: canvasId, version } = await setup()
  const name = { en: 'Demo', zh: 'Demo' }
  managedNodeTypes.add('Demo')
  software.value = parseSoftware({ revision: 1, items: [
    { id: 'demo', name, description: name, enabled: false, available: false, external: null, node_ids: ['Demo'], groups: [] },
  ] })
  expect(await run('list_node', { limit: 1 })).toMatchObject({ data: { total: 0, types: [] } })
  await expect(run('get_node_definition', { type: 'Demo' })).rejects.toThrow('SOFTWARE_DISABLED')
  await expect(run('add_node', { canvas_id: canvasId, expected_version: version, type: 'Demo' })).rejects.toThrow('SOFTWARE_DISABLED')
  const workflow = { version: 1, nodes: [{ id: 3, type: 'Demo' }], links: [] }
  await expect(run('create_workflow', { workflow })).rejects.toThrow('SOFTWARE_DISABLED')
  await expect(run('update_workflow', { canvas_id: canvasId, expected_version: version, workflow: { ...workflow, nodes: [],
    definitions: { subgraphs: [workflow] } } })).rejects.toThrow('SOFTWARE_DISABLED')
  expect(nodes).toHaveLength(1)
  expect(await run('list_workflow_nodes', { canvas_id: canvasId })).toMatchObject({ ok: true })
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
