// Adapted from Comfy-Org/ComfyUI_frontend c62d747 workflowService.openWorkflow
// and ChangeTracker (GPL-3.0). The host owns tabs, graph snapshots and history.
import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'
import { available } from '@/api/software'
import { isRecord } from '@/api/errors'
import type { nodePreviewBridge } from './preview'
import { applyEdits, catalog, required, type Args } from './graph'

type Workflow = ComfyApp['extensionManager']['workflow']['openWorkflows'][number]
type State = NonNullable<Workflow['activeState']>

function official(value: unknown): value is State {
  return isRecord(value) && typeof value.version === 'number' && Array.isArray(value.nodes)
    && value.nodes.every(n => isRecord(n) && typeof n.type === 'string'
      && typeof n.id === 'number' && Number.isSafeInteger(n.id) && n.id >= 0)
    && Array.isArray(value.links)
}

function filename(name: unknown) {
  if (typeof name !== 'string' || !name.trim() || /[\\/:*?"<>|]/.test(name)) throw new Error('INVALID_NAME')
  return name.trim().replace(/\.json$/i, '') + '.json'
}

export function controller(app: ComfyApp, preview?: ReturnType<typeof nodePreviewBridge>) {
  const store = app.extensionManager.workflow
  function requireManualEdits() {
    // The host's ChangeTracker can enqueue a prompt even without a queuePrompt call.
    const manager = app.extensionManager
    const queue = 'queueSettings' in manager ? manager.queueSettings : undefined
    if ((isRecord(queue) && queue.mode === 'change') || (app.ui.autoQueueEnabled && app.ui.autoQueueMode === 'change'))
      throw new Error('AUTO_QUEUE_ON_CHANGE')
  }
  function fit() {
    const nodes = app.rootGraphOrUndefined?.nodes
    if (!nodes?.length) return
    const x = Math.min(...nodes.map(n => n.pos[0]))
    const y = Math.min(...nodes.map(n => n.pos[1])) - 30
    const right = Math.max(...nodes.map(n => n.pos[0] + n.size[0]))
    const bottom = Math.max(...nodes.map(n => n.pos[1] + n.size[1]))
    app.canvas.ds.fitToBounds([x, y, right - x, bottom - y])
    app.canvas.setDirty(true, true)
  }
  const ids = new WeakMap<Workflow, number>()
  let next = Date.now()
  function id(w: Workflow) {
    const value = ids.get(w) ?? ++next
    ids.set(w, value)
    return value
  }
  function active(w: Workflow) {
    return store.activeWorkflow?.path === w.path
  }
  function summary(w: Workflow) {
    return {
      canvas_id: id(w), name: w.path.replace(/^workflows\//, '').replace(/\.json$/i, ''),
      active: active(w), saved: !w.isTemporary, modified: w.isModified,
      node_count: active(w) ? app.rootGraphOrUndefined?.nodes.length : w.activeState?.nodes.length ?? null,
    }
  }

  async function activate(w: Workflow, replacement?: State) {
    if (active(w) && !replacement) return
    if (!w.isLoaded) await w.load()
    const tracker = required(w.changeTracker, 'WORKFLOW_NOT_LOADED')
    const baseline = tracker.initialState
    const previous = tracker.activeState
    const state = replacement ? { ...replacement, id: previous.id } : previous
    // clean=true lets the host snapshot and restore the existing graph on configuration failure.
    const result = await app.loadGraphData(structuredClone(state), true, !replacement, w)
    if (!result || !active(w)) throw new Error('WORKFLOW_LOAD_FAILED')
    tracker.initialState = baseline
    if (replacement) tracker.activeState = previous
    tracker.captureCanvasState()
    tracker.updateModified()
  }

  async function create(name: string, state?: State) {
    const empty = { version: 0.4, nodes: [], links: [], groups: [], last_node_id: 0, last_link_id: 0, extra: {}, config: {} }
    // A copied graph must not share the original tab's host identity.
    const initial = state ? { ...state } : empty
    if ('id' in initial) delete initial.id
    const file = store.createNewTemporary(filename(name), initial)
    await activate(file)
    return required(store.activeWorkflow, 'WORKFLOW_LOAD_FAILED')
  }

  return async (op: string, args: Args) => {
    if (op === 'list_node' || op === 'get_node_definition') {
      const language = String(app.extensionManager.setting?.get('Comfy.Locale') || navigator.language).startsWith('zh') ? 'zh' : 'en'
      return { ok: true, data: catalog(op, args, language) }
    }
    if (!app.isGraphReady || app.configuringGraph) throw new Error('GRAPH_BUSY')
    if (op === 'list_canvas') {
      const workflows = store.openWorkflows.map(summary)
      return { ok: true, data: { workflows, total: workflows.length } }
    }
    const state = args.workflow
    if (state != null && !official(state)) throw new Error('INVALID_WORKFLOW')
    if (state) {
      const types = required(window.LiteGraph?.registered_node_types, 'REGISTRY_UNAVAILABLE')
      if (state.nodes.some(node => !available(node.type))
        || state.definitions?.subgraphs?.some(group => isRecord(group) && Array.isArray(group.nodes)
          && group.nodes.some((node: unknown) => isRecord(node) && typeof node.type === 'string' && !available(node.type))))
        throw new Error('SOFTWARE_DISABLED')
      const subgraphs = new Set(state.definitions?.subgraphs?.map(subgraph => subgraph.id))
      if (state.nodes.some(node => !Object.hasOwn(types, node.type) && !subgraphs.has(node.type)))
        throw new Error('UNKNOWN_NODE_TYPE')
    }
    if (op === 'create_workflow') {
      requireManualEdits()
      store.activeWorkflow?.changeTracker.captureCanvasState()
      return { ok: true, data: summary(await create(String(args.name), state ?? undefined)) }
    }

    const w = required(store.openWorkflows.find(tab => id(tab) === args.canvas_id), 'CANVAS_NOT_FOUND')
    if (preview && ['get_preview', 'crop_preview', 'inspect_preview', 'compare_preview', 'refresh_preview'].includes(op)) {
      if (!active(w) || store.isSubgraphActive) throw new Error('ROOT_GRAPH_REQUIRED')
      return preview(op, args)
    }
    if (op === 'close_workflow') {
      // Restored background tabs only know their draft state after load().
      if (!w.isLoaded) {
        await w.load()
        if (!store.openWorkflows.includes(w)) throw new Error('CANVAS_CHANGED')
      }
      if (active(w)) {
        requireManualEdits()
        w.changeTracker?.captureCanvasState()
      }
      if ((w.isModified || (w.isTemporary && w.activeState?.nodes.length)) && args.discard_changes !== true)
        throw new Error('DISCARD_CONFIRMATION_REQUIRED')
      if (active(w)) {
        const other = store.getMostRecentWorkflow() ?? store.openWorkflows.find(tab => !active(tab))
        if (other) await activate(other)
        else await create('Unsaved Workflow')
      }
      await store.closeWorkflow(w)
      if (store.isOpen(w)) throw new Error('CLOSE_FAILED')
      return { ok: true, data: { closed: id(w) } }
    }
    if (op === 'update_workflow' && args.name != null) {
      if (!w.isTemporary) throw new Error('SAVED_WORKFLOW')
      const path = 'workflows/' + filename(args.name)
      if (path !== w.path) {
        if (store.getWorkflowByPath(path)) throw new Error('NAME_IN_USE')
        await store.renameWorkflow(w, path)
      }
      return { ok: true, data: summary(w) }
    }
    if (['get_workflow', 'list_workflow_nodes', 'get_node', 'list_links'].includes(op)) {
      if (!w.isLoaded) await w.load()
      const json = required(active(w) ? app.rootGraphOrUndefined?.serialize() : w.activeState, 'WORKFLOW_NOT_LOADED')
      if (op === 'get_workflow') return { ok: true, data: { ...summary(w), workflow: json } }
      if (op === 'list_links') return { ok: true, data: { links: json.links } }
      if (op === 'get_node') return { ok: true, data: { node: required(json.nodes.find(n => n.id === args.node_id), 'NODE_NOT_FOUND') } }
      return { ok: true, data: { nodes: json.nodes.map(({ id, type, title, pos }) => ({ id, type, title, pos })) } }
    }

    requireManualEdits()
    store.activeWorkflow?.changeTracker.captureCanvasState()
    if (!active(w)) {
      await activate(w)
      requireManualEdits()
    }
    if (!active(w) || !store.isOpen(w)) throw new Error('CANVAS_CHANGED')
    if (op === 'activate_workflow') return { ok: true, data: summary(w) }
    if (app.canvas.state.readOnly || store.isSubgraphActive) throw new Error('ROOT_GRAPH_REQUIRED')
    const graph = required(app.rootGraphOrUndefined, 'GRAPH_BUSY')
    const tracker = required(w.changeTracker, 'WORKFLOW_NOT_LOADED')
    if (op === 'update_workflow') {
      await activate(w, required(state, 'INVALID_WORKFLOW'))
    } else if (op === 'undo' || op === 'redo') {
      await tracker[op]()
    } else if (op === 'fit_view') {
      fit()
    } else {
      const wasEmpty = !graph.nodes.length
      tracker.beforeChange()
      try {
        return applyEdits(graph, op, args)
      } finally {
        graph.setDirtyCanvas(true, true)
        tracker.afterChange()
        if (wasEmpty) fit()
      }
    }
    return { ok: true, data: summary(w) }
  }
}
