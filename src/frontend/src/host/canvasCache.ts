import type { LGraph, Subgraph } from '@comfyorg/comfyui-frontend-types'
import { isRecord } from '@/api/errors'
import type { Host } from './types'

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
  // Workflow objects survive host renames. Only readable names go over the wire.
  // A missing key means the host restored a tab but has not yet loaded its graph.
  const tracked = new Map<Workflow, { canvas: string; key?: string; id?: number }>()
  let offline = false
  let generation = 0
  let activePath: string | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let pending = Promise.resolve()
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
      return response.canvas_id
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
      const canvas = workflow.path.replace(/^workflows\//, '').replace(/\.json$/i, '')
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
      const id = await send(body)
      if (started !== generation) return
      if (typeof id === 'number') tracked.set(workflow, { canvas: body.canvas, key, id })
      else if (id === null) tracked.set(workflow, { canvas: body.canvas })
      else {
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
