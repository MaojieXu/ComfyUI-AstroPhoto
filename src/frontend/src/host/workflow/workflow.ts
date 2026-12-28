// Adapted from Comfy-Org/ComfyUI_frontend c62d747 workflowService.openWorkflow
// and ChangeTracker (GPL-3.0). The host owns tabs, graph snapshots and history.
import type { ComfyApp } from '@comfyorg/comfyui-frontend-types'
import { available } from '@/api/software'
import { isRecord } from '@/api/errors'
import type { nodePreviewBridge } from './preview'
import { readWorkflowJob, submitWorkflowJob } from './jobs'
import { applyEdits, catalog, readWorkflowParameters, required, listSequenceControls, message, type Args } from './graph'

type Workflow = ComfyApp['extensionManager']['workflow']['openWorkflows'][number]
type State = NonNullable<Workflow['activeState']>

function official(value: unknown): value is State {
  return isRecord(value) && typeof value.version === 'number' && Array.isArray(value.nodes)
    && value.nodes.every(n => isRecord(n) && typeof n.type === 'string'
      && typeof n.id === 'number' && Number.isSafeInteger(n.id) && n.id >= 0)
    && Array.isArray(value.links)
}

function readStoredParameters(serializedNode: { widgets_values?: unknown; inputs?: readonly unknown[] }) {
  if ('widgets_values_named' in serializedNode && isRecord(serializedNode.widgets_values_named))
    return serializedNode.widgets_values_named
  const widgetValues = serializedNode.widgets_values
  if (isRecord(widgetValues)) return widgetValues
  const widgetNames = serializedNode.inputs?.flatMap(inputPort =>
    isRecord(inputPort) && isRecord(inputPort.widget) && typeof inputPort.widget.name === 'string' &&
    !inputPort.widget.name.startsWith('astrophoto_') ? [inputPort.widget.name] : []) ?? []
  if (Array.isArray(widgetValues) && widgetNames.length === widgetValues.length && new Set(widgetNames).size === widgetNames.length)
    return Object.fromEntries(widgetNames.map((widgetName, widgetIndex) => [widgetName, widgetValues[widgetIndex]]))
  return undefined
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
  const canvasStates = new WeakMap<Workflow, { serialized: string; version: number }>()
  let next = Date.now()
  let nextVersion = 0
  const pendingOverwrites = new WeakMap<Workflow, { destination: Workflow; modifiedAt: number; version: number; confirmationId: number }>()
  function id(w: Workflow) {
    const value = ids.get(w) ?? ++next
    ids.set(w, value)
    return value
  }
  function active(w: Workflow) {
    return store.activeWorkflow === w
  }
  function readCanvasSnapshot(w: Workflow) {
    return active(w) ? app.rootGraphOrUndefined?.serialize() : w.activeState
  }
  function readCanvasVersion(w: Workflow) {
    const canvasSnapshot = readCanvasSnapshot(w)
    if (!canvasSnapshot) return undefined
    const serialized = JSON.stringify(canvasSnapshot)
    const previous = canvasStates.get(w)
    if (previous?.serialized === serialized) return previous.version
    const version = ++nextVersion
    canvasStates.set(w, { serialized, version })
    return version
  }
  function summary(w: Workflow) {
    return {
      canvas_id: id(w), name: w.path.replace(/^workflows\//, '').replace(/\.json$/i, ''),
      path: w.path,
      active: active(w), saved: !w.isTemporary, modified: w.isModified,
      node_count: active(w) ? app.rootGraphOrUndefined?.nodes.length : w.activeState?.nodes.length ?? null,
      version: readCanvasVersion(w),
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
    if (op === 'get_workflow_job' || op === 'cancel_workflow_job')
      return readWorkflowJob(app, args, op === 'cancel_workflow_job')
    if (op === 'list_node' || op === 'get_node_definition') {
      const language = String(app.extensionManager.setting?.get('Comfy.Locale') || navigator.language).startsWith('zh') ? 'zh' : 'en'
      if (op === 'get_node_definition' && Array.isArray(args.types))
        return { ok: true, data: { definitions: args.types.map(nodeType => catalog(op, { type: nodeType }, language)) } }
      return { ok: true, data: catalog(op, args, language) }
    }
    if (!app.isGraphReady || app.configuringGraph) throw new Error('GRAPH_BUSY')
    if (op === 'list_canvas') {
      const workflows = store.openWorkflows.map(w => {
        const canvasSnapshot = args.include_nodes ? readCanvasSnapshot(w) : undefined
        return canvasSnapshot ? { ...summary(w), nodes: canvasSnapshot.nodes, links: canvasSnapshot.links } : summary(w)
      })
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
    if (op === 'run_workflow') {
      const verifyWorkflowVersion = () => {
        if (!active(w) || !store.isOpen(w) || readCanvasVersion(w) !== args.expected_version) throw new Error('CANVAS_CHANGED')
        if (store.isSubgraphActive || app.configuringGraph) throw new Error('ROOT_GRAPH_REQUIRED')
      }
      verifyWorkflowVersion()
      return submitWorkflowJob(app, args, verifyWorkflowVersion)
    }
    if (preview && ['get_preview', 'crop_preview', 'inspect_preview', 'compare_preview', 'refresh_preview'].includes(op)) {
      if (!active(w) || store.isSubgraphActive) throw new Error('ROOT_GRAPH_REQUIRED')
      const version = readCanvasVersion(w)
      const observation = await preview(op, args)
      if (!active(w) || readCanvasVersion(w) !== version) throw new Error('CANVAS_CHANGED')
      return { ...observation, data: { ...observation.data, version } }
    }
    const isGuardedMutation = ['update_workflow', 'close_workflow', 'save_workflow', 'save_workflow_as', 'add_node', 'update_node', 'delete_node', 'connect_nodes',
      'disconnect_nodes', 'edit_workflow', 'undo', 'redo'].includes(op)
    if (isGuardedMutation) {
      if (args.require_active === true && !active(w)) throw new Error('CANVAS_CHANGED')
      if (!w.isLoaded) await w.load()
      if (args.require_active === true && !active(w)) throw new Error('CANVAS_CHANGED')
      if (!store.openWorkflows.includes(w) || readCanvasVersion(w) !== args.expected_version) throw new Error('CANVAS_CHANGED')
    }
    if (op === 'save_workflow' || op === 'save_workflow_as') {
      if (active(w)) w.changeTracker?.captureCanvasState()
      if (readCanvasVersion(w) !== args.expected_version) throw new Error('CANVAS_CHANGED')
      if (op === 'save_workflow') {
        await store.saveWorkflow(w)
        return { ok: true, data: summary(w) }
      }
      const path = 'workflows/' + filename(args.name)
      const pendingOverwrite = pendingOverwrites.get(w)
      pendingOverwrites.delete(w)
      if (args.overwrite_confirmation != null) {
        if (!pendingOverwrite || args.overwrite_confirmation !== pendingOverwrite.confirmationId
          || pendingOverwrite.version !== args.expected_version || pendingOverwrite.destination.path !== path)
          throw new Error('OVERWRITE_CONFIRMATION_INVALID')
        if (!('syncWorkflowsResult' in store) || typeof store.syncWorkflowsResult !== 'function'
          || !await store.syncWorkflowsResult()) throw new Error('OVERWRITE_CONFIRMATION_INVALID')
        if (!store.openWorkflows.includes(w) || readCanvasVersion(w) !== args.expected_version
          || (args.require_active === true && !active(w))) throw new Error('CANVAS_CHANGED')
      }
      const destinationWorkflow = store.getWorkflowByPath(path)
      if (destinationWorkflow && (destinationWorkflow === w || destinationWorkflow.isTemporary
        || destinationWorkflow.isModified || store.isOpen(destinationWorkflow))) throw new Error('NAME_IN_USE')
      if (destinationWorkflow && args.overwrite_confirmation == null) {
        const confirmationId = ++next
        pendingOverwrites.set(w, { destination: destinationWorkflow, modifiedAt: destinationWorkflow.lastModified,
          version: Number(args.expected_version), confirmationId })
        return { ok: false, error: 'NAME_IN_USE', data: { path, overwrite_confirmation: confirmationId } }
      }
      if (args.overwrite_confirmation != null && (!destinationWorkflow || destinationWorkflow !== pendingOverwrite?.destination
        || destinationWorkflow.lastModified !== pendingOverwrite.modifiedAt)) throw new Error('OVERWRITE_CONFIRMATION_INVALID')
      if ('isPathClaimable' in store && typeof store.isPathClaimable === 'function' && !store.isPathClaimable(w, path))
        throw new Error('NAME_IN_USE')
      const copy = store.saveAs(w, path)
      const savedCopy = store.getWorkflowByPath(path) ?? copy
      try {
        await copy.load()
        if (copy.isModified) throw new Error('NAME_IN_USE')
        if (!store.isOpen(w) || readCanvasVersion(w) !== args.expected_version || (args.require_active === true && !active(w)))
          throw new Error('CANVAS_CHANGED')
        if (destinationWorkflow) {
          // The installed ComfyWorkflow.save accepts overwrite, absent from the published type.
          await Reflect.apply(copy.save, copy, [{ overwrite: true }])
        } else await copy.save()
      } catch (error) {
        if (copy.isTemporary && !store.isOpen(copy) && store.getWorkflowByPath(path) === savedCopy) {
          if (destinationWorkflow) store.attachWorkflow(destinationWorkflow)
          else await Reflect.apply(store.closeWorkflow, store, [copy, { keepDraft: true }])
        }
        throw error
      }
      if (!store.isOpen(w) || readCanvasVersion(w) !== args.expected_version || (args.require_active === true && !active(w)))
        return { ok: true, data: { name: copy.path.replace(/^workflows\//, '').replace(/\.json$/i, ''), path: copy.path, saved: true, activated: false } }
      try {
        requireManualEdits()
        await activate(savedCopy)
      } catch {
        return { ok: true, data: { name: copy.path.replace(/^workflows\//, '').replace(/\.json$/i, ''), path: copy.path, saved: true, activated: false } }
      }
      return { ok: true, data: { ...summary(savedCopy), activated: true } }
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
      if (op === 'get_node') {
        const node = required(json.nodes.find(n => Number(n.id) === args.node_id), 'NODE_NOT_FOUND')
        const live = active(w) ? app.rootGraphOrUndefined?.nodes.find(graphNode => Number(graphNode.id) === args.node_id) : undefined
        const parameters = live ? readWorkflowParameters(live) : readStoredParameters(node)
        const inputs = live?.inputs?.map(inputPort => {
          const link = inputPort.link == null ? undefined : app.rootGraphOrUndefined?.links.get(inputPort.link)
          return { port: inputPort.name, source: link ? { node_id: Number(link.origin_id), slot: link.origin_slot } : null }
        })
        const language = String(app.extensionManager.setting?.get('Comfy.Locale') || navigator.language).startsWith('zh') ? 'zh' : 'en'
        const registry = window.LiteGraph?.registered_node_types
        const nodeDefinition = typeof node.type === 'string' && registry && Object.hasOwn(registry, node.type) && available(node.type)
          ? catalog('get_node_definition', { type: node.type }, language) : undefined
        const members: Args = {}
        const trialPolicy = nodeDefinition && 'trial_policy' in nodeDefinition ? nodeDefinition.trial_policy : undefined
        const version = readCanvasVersion(w)
        const trialFields: Args = { policy: trialPolicy, ready: false }
        if (trialPolicy && trialPolicy !== 'disabled') {
          if (!live || !preview) trialFields.reason = 'ROOT_GRAPH_REQUIRED'
          else {
            try {
              const observation = await preview('get_preview', { node_id: args.node_id })
              const previewReference = required(observation.data.sources?.[0], 'PREVIEW_NOT_READY')
              trialFields.publication = previewReference
              trialFields.generation = previewReference.generation
              trialFields.port = previewReference.port.split('.')[0]
              trialFields.frame = 0
            } catch (error) {
              trialFields.reason = message(error)
            }
          }
        }
        if (args.include_members) {
          for (const memberControl of listSequenceControls(required(live, 'ROOT_GRAPH_REQUIRED').type)) {
            const memberResult = await required(preview, 'PREVIEW_UNSUPPORTED')('read_members', { node_id: args.node_id, input_port: memberControl.relativeTo })
            members[memberControl.id] = memberResult.data
          }
        }
        if (live && (!active(w) || version !== readCanvasVersion(w))) throw new Error('CANVAS_CHANGED')
        return { ok: true, data: { ...summary(w), node, inputs, parameters, definition: nodeDefinition, links: json.links,
          ...(trialPolicy ? { trial: trialFields } : {}),
          ...(args.include_members ? { members } : {}) } }
      }
      return { ok: true, data: { nodes: json.nodes.map(({ id, type, title, pos }) => ({ id, type, title, pos })) } }
    }

    requireManualEdits()
    store.activeWorkflow?.changeTracker.captureCanvasState()
    if (!active(w)) {
      if (args.require_active === true) throw new Error('CANVAS_CHANGED')
      await activate(w)
      requireManualEdits()
    }
    if (!active(w) || !store.isOpen(w)) throw new Error('CANVAS_CHANGED')
    if (isGuardedMutation && readCanvasVersion(w) !== args.expected_version) throw new Error('CANVAS_CHANGED')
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
      const edits = op === 'edit_workflow' && Array.isArray(args.operations) ? args.operations : [{ ...args, op }]
      const sourceTypes = new Map<unknown, string>(graph.nodes.map(node => [Number(node.id), node.type]))
      for (const [failedIndex, edit] of edits.entries()) {
        if (!isRecord(edit)) continue
        if (edit.ref && typeof edit.type === 'string') sourceTypes.set(edit.ref, edit.type)
        if (!isRecord(edit.parameters)) continue
        const nodeType = typeof edit.type === 'string' ? edit.type : sourceTypes.get(edit.node_id)
        for (const memberControl of listSequenceControls(nodeType ?? '')) {
          if (!Object.hasOwn(edit.parameters, memberControl.id)) continue
          try {
            if (typeof edit.node_id !== 'number' || !edit.member_generation || edits.some(change => isRecord(change)
              && !['update_node', 'add_node'].includes(String(change.op)))) throw new Error('MEMBER_SOURCE_REQUIRED')
            const memberResult = await required(preview, 'PREVIEW_UNSUPPORTED')('read_members', { node_id: edit.node_id, input_port: memberControl.relativeTo })
            const selectedNames = memberControl.kind === 'member' ? [edit.parameters[memberControl.id]] : edit.parameters[memberControl.id]
            if (!('names' in memberResult.data) || memberResult.data.generation !== edit.member_generation) throw new Error('PREVIEW_STALE')
            const availableNames = new Set(memberResult.data.names)
            if (!Array.isArray(selectedNames) || !selectedNames.every(name => availableNames.has(name))) throw new Error('UNKNOWN_MEMBER')
            if (!active(w) || !store.isOpen(w) || app.rootGraphOrUndefined !== graph || readCanvasVersion(w) !== args.expected_version
              || app.canvas.state.readOnly || store.isSubgraphActive) throw new Error('CANVAS_CHANGED')
            requireManualEdits()
          } catch (error) {
            return { ok: false, data: { failed_index: failedIndex, completed: [], ...summary(w) },
              error: message(error) }
          }
        }
      }
      tracker.beforeChange()
      try {
        const editResult = applyEdits(graph, op, args)
        return { ...editResult, data: { ...editResult.data, ...summary(w) } }
      } finally {
        graph.setDirtyCanvas(true, true)
        tracker.afterChange()
        if (wasEmpty) fit()
      }
    }
    return { ok: true, data: summary(w) }
  }
}
