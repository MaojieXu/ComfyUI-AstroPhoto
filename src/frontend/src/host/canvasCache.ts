import type { LGraph, LGraphNode, Subgraph } from '@comfyorg/comfyui-frontend-types'
import { isRecord } from '@/api/errors'
import type { Host } from './types'
import { sourceCapacityByNode, sourcePreparationByNode, type SourcePreparationState } from './sourcePreparation'

type Workflow = Host['extensionManager']['workflow']['openWorkflows'][number]
type NodeEntry = { name: string; id: string; type: string; asset_locator?: string }
export type Snapshot = { canvas: string; previous?: string; nodes: NodeEntry[] | null } | { canvas: string }

function liveNodes(graph: LGraph | Subgraph, prefix = ''): NodeEntry[] {
  const result: NodeEntry[] = []
  for (const node of graph.nodes) {
    if (!/^\d+$/.test(String(node.id))) continue
    const id = prefix + node.id
    const assetLocator = node.type === 'AstroPhotoFileSource' || node.type === 'AstroPhotoFolderSource'
      ? node.widgets?.find(widget => widget.name === 'source')?.value : undefined
    result.push({ name: node.title || node.type, id, type: node.type,
      ...(typeof assetLocator === 'string' && assetLocator.startsWith('asset:') ? { asset_locator: assetLocator } : {}),
    })
    if (node.isSubgraphNode()) result.push(...liveNodes(node.subgraph, id + '.'))
  }
  return result
}

function backgroundNodes(state: NonNullable<Workflow['activeState']>): NodeEntry[] {
  const definitions = new Map(('definitions' in state ? state.definitions?.subgraphs : undefined)
    ?.map(def => [String(def.id), def]))
  const result: NodeEntry[] = []
  function visit(nodes: unknown[], prefix: string, parents: Set<string>) {
    for (const node of nodes) {
      if (!isRecord(node) || typeof node.type !== 'string' || !/^\d+$/.test(String(node.id))) continue
      const id = prefix + String(node.id)
      const def = definitions.get(node.type)
      const title = typeof node.title === 'string' && node.title
      // Frontend-only types bypass beforeRegisterNodeDef and omit default titles on save.
      const name = title || def?.name || window.LiteGraph?.registered_node_types[node.type]?.title || node.type
      result.push({ name, id, type: node.type })
      if (def && 'nodes' in def && Array.isArray(def.nodes) && !parents.has(node.type))
        visit(def.nodes, id + '.', new Set(parents).add(node.type))
    }
  }
  visit(state.nodes, '', new Set())
  return result
}

// Inline title changes in the host can bypass graphChanged.
export function observeTitleCommits(root: Document, schedule: () => void) {
  function commit(event: Event) {
    if (event instanceof KeyboardEvent && event.key !== 'Enter') return
    if (event.target instanceof HTMLInputElement && event.target.closest('.editable-text')) schedule()
  }
  root.addEventListener('keydown', commit, true)
  root.addEventListener('blur', commit, true)
}

export function observeCanvases(
  host: Host, publish: (snapshot: Snapshot) => Promise<unknown>, ownedTypes: ReadonlySet<string>,
) {
  const store = host.extensionManager.workflow
  // The host assigns a fresh instanceId per tab, including copies on other pages.
  // A missing key means the host restored a tab but has not yet loaded its graph.
  const tracked = new Map<Workflow, { canvas: string; key?: string; id?: number; nodeTitles?: Map<string, string> }>()
  let offline = false
  let generation = 0
  let activePath: string | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let pending = Promise.resolve()
  function findSourceNode(sourceNodeIdentifier: string): LGraphNode | undefined {
    let sourceGraph: LGraph | Subgraph | undefined = host.rootGraphOrUndefined
    const sourceNodeParts = sourceNodeIdentifier.split('.')
    for (const [sourceDepth, sourceNodePart] of sourceNodeParts.entries()) {
      const sourceNode: LGraphNode | undefined = sourceGraph?.nodes.find(candidate => String(candidate.id) === sourceNodePart)
      if (!sourceNode) return undefined
      if (sourceDepth === sourceNodeParts.length - 1) return sourceNode
      sourceGraph = sourceNode.isSubgraphNode() ? sourceNode.subgraph : undefined
    }
    return undefined
  }
  function updateSourcePreparation(workflow: Workflow, snapshot: Snapshot, preparation: SourcePreparationState,
    failures: Record<string, unknown> = {}, sourceCapacities: Record<string, unknown> = {}) {
    if (!('nodes' in snapshot) || store.activeWorkflow !== workflow || !host.rootGraphOrUndefined) return
    for (const sourceEntry of snapshot.nodes ?? []) {
      if (!sourceEntry.asset_locator) continue
      const sourceNode = findSourceNode(sourceEntry.id)
      if (!sourceNode || sourceNode.widgets?.find(widget => widget.name === 'source')?.value !== sourceEntry.asset_locator) continue
      const sourceFailure = failures[sourceEntry.id]
      sourcePreparationByNode.set(sourceNode, sourceFailure === 'disk_full' || sourceFailure === 'cache_limit' || sourceFailure === 'unavailable' ? sourceFailure : preparation)
      const sourceCapacity = sourceCapacities[sourceEntry.id]
      if (isRecord(sourceCapacity) && typeof sourceCapacity.required === 'number' && Number.isSafeInteger(sourceCapacity.required)
        && typeof sourceCapacity.available === 'number' && Number.isSafeInteger(sourceCapacity.available)
        && sourceCapacity.available >= 0 && sourceCapacity.required > sourceCapacity.available)
        sourceCapacityByNode.set(sourceNode, { requiredBytes: sourceCapacity.required, availableBytes: sourceCapacity.available })
      else sourceCapacityByNode.delete(sourceNode)
    }
  }
  function schedule() {
    clearTimeout(timer)
    timer = setTimeout(() => {
      timer = undefined
      // Serialize writes so a slow sync cannot recreate a closed tab.
      pending = pending.then(scan).catch((error: unknown) => {
        console.warn('AstroPhoto: canvas directory sync failed', error)
      })
    }, 60)
  }

  async function send(body: Snapshot) {
    try {
      const response = await publish(body)
      if (!('nodes' in body)) return true
      if (isRecord(response) && response.canvas_id === null) return null
      if (!isRecord(response) || typeof response.canvas_id !== 'number' || !Number.isSafeInteger(response.canvas_id))
        throw new Error('Invalid canvas scope')
      return { canvasId: response.canvas_id, sourceFailures: isRecord(response.source_failures) ? response.source_failures : {},
        sourceCapacities: isRecord(response.source_capacity) ? response.source_capacity : {} }
    } catch (error) {
      console.warn('AstroPhoto: canvas directory sync failed', body.canvas, error)
      return false
    }
  }

  async function scan() {
    if (offline || store.isBusy || host.configuringGraph) return
    const started = generation
    const nextPath = store.activeWorkflow?.path
    const switched = nextPath !== activePath
    activePath = nextPath
    const open = new Set(store.openWorkflows)
    const changes: { workflow: Workflow; body: Snapshot; key: string }[] = []
    const removed = new Set<Workflow>()
    for (const workflow of open) {
      const workflowTitle = workflow.path.replace(/^workflows\//, '').replace(/\.json$/i, '')
      const canvas = workflow.instanceId + ' ' + workflowTitle
      const last = tracked.get(workflow)
      const previous = last && last.canvas !== canvas ? last.canvas : undefined
      const graph = nextPath === workflow.path && host.isGraphReady && host.rootGraphOrUndefined
      // A background tab may not have loaded yet. Never interpret that as a deletion.
      const nodes = graph ? liveNodes(graph)
        : workflow.activeState ? backgroundNodes(workflow.activeState) : null
      if (!nodes && !previous) {
        if (!last) tracked.set(workflow, { canvas })
        continue
      }
      if (nodes && !nodes.some(node => ownedTypes.has(node.type))) {
        if (last?.key !== undefined) removed.add(workflow)
        else tracked.delete(workflow)
        continue
      }
      const key = JSON.stringify(nodes)
      if (last?.key === key && !previous && !(graph && switched)) continue
      changes.push({ workflow, body: { canvas, nodes, ...(previous && { previous }) }, key })
    }

    const failedCloses = new Set<string>()
    for (const [workflow, last] of tracked) {
      if (open.has(workflow) && !removed.has(workflow)) continue
      const closed = await send({ canvas: last.canvas })
      if (started !== generation) return
      if (closed) tracked.delete(workflow)
      else failedCloses.add(last.canvas)
    }
    for (const { workflow, body, key } of changes) {
      if (failedCloses.has(body.canvas)) continue
      updateSourcePreparation(workflow, body, 'preparing')
      const id = await send(body)
      if (started !== generation) return
      if (typeof id === 'object' && id !== null) {
        const nodeTitles = 'nodes' in body && body.nodes
          ? new Map(body.nodes.map(node => [node.id, node.name]))
          : tracked.get(workflow)?.nodeTitles
        tracked.set(workflow, { canvas: body.canvas, key: Object.keys(id.sourceFailures).length ? '' : key, id: id.canvasId, nodeTitles })
        updateSourcePreparation(workflow, body, 'ready', id.sourceFailures, id.sourceCapacities)
      }
      else if (id === null) tracked.set(workflow, { canvas: body.canvas })
      else {
        updateSourcePreparation(workflow, body, 'unavailable')
        const last = tracked.get(workflow)
        if (last) tracked.set(workflow, { canvas: last.canvas, key: '' })
      }
    }
  }
  host.api.addEventListener('graphChanged', schedule)
  // The host owns Pinia and its Vue instance. Observe workflow actions there.
  if ('$onAction' in store && typeof store.$onAction === 'function') {
    store.$onAction(({ after }: { after: (callback: () => void) => void }) => after(schedule))
  }
  schedule()
  function disconnect() {
    if (offline) return
    offline = true
    generation++
    for (const canvasState of tracked.values()) {
      delete canvasState.id
      if (canvasState.key !== undefined) canvasState.key = ''
    }
  }
  return {
    schedule,
    disconnect,
    resolveResourceOwner(canvasId: number, nodeId?: string) {
      const workflow = store.openWorkflows.find(candidate => tracked.get(candidate)?.id === canvasId)
      if (!workflow) return
      return {
        workflowTitle: workflow.path.replace(/^workflows\//, '').replace(/\.json$/i, ''),
        nodeTitle: nodeId ? tracked.get(workflow)?.nodeTitles?.get(nodeId) : undefined,
      }
    },
    findOwner(id: number) {
      return store.openWorkflows.find(workflow => tracked.get(workflow)?.id === id)
    },
    async getScope() {
      const workflow = store.activeWorkflow
      if (offline || !workflow || store.isBusy || host.configuringGraph) throw new Error('Canvas unavailable')
      if (!tracked.get(workflow)?.id || timer) {
        clearTimeout(timer)
        timer = undefined
        const syncRequest = pending.then(scan)
        pending = syncRequest.catch(() => {})
        await syncRequest
      } else await pending
      const id = tracked.get(workflow)?.id
      if (!id || workflow !== store.activeWorkflow) throw new Error('Canvas changed or unavailable')
      return id
    },
    reconnect() {
      offline = false
      schedule()
    },
  }
}
