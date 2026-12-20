import type { LGraph, Subgraph } from '@comfyorg/comfyui-frontend-types'
import { isRecord } from '@/api/errors'
import type { Host } from './types'

type Workflow = Host['extensionManager']['workflow']['openWorkflows'][number]
type NodeEntry = { name: string; id: string; type: string }
export type Snapshot = { canvas: string; previous?: string; nodes: NodeEntry[] | null } | { canvas: string }

function liveNodes(graph: LGraph | Subgraph, prefix = ''): NodeEntry[] {
  const result: NodeEntry[] = []
  for (const node of graph.nodes) {
    if (!/^\d+$/.test(String(node.id))) continue
    const id = prefix + node.id
    result.push({ name: node.title || node.type, id, type: node.type })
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
  host: Host, publish: (snapshot: Snapshot) => Promise<void>, ownedTypes: ReadonlySet<string>,
) {
  const store = host.extensionManager.workflow
  // Workflow objects survive host renames. Only readable names go over the wire.
  // A missing key means the host restored a tab but has not yet loaded its graph.
  const tracked = new Map<Workflow, { canvas: string; key?: string }>()
  let activePath: string | undefined
  let timer: ReturnType<typeof setTimeout>
  let pending = Promise.resolve()
  function schedule() {
    clearTimeout(timer)
    timer = setTimeout(() => {
      // Serialize writes so a slow sync cannot recreate a closed tab.
      pending = pending.then(scan).catch((error: unknown) => {
        console.warn('AstroPhoto: canvas directory sync failed', error)
      })
    }, 60)
  }

  async function send(body: Snapshot) {
    try {
      await publish(body)
      return true
    } catch (error) {
      console.warn('AstroPhoto: canvas directory sync failed', body.canvas, error)
      return false
    }
  }

  async function scan() {
    if (store.isBusy || host.configuringGraph) return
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
      if (await send({ canvas: last.canvas })) tracked.delete(workflow)
      else failedCloses.add(last.canvas)
    }
    for (const { workflow, body, key } of changes) {
      if (failedCloses.has(body.canvas)) continue
      if (await send(body)) tracked.set(workflow, { canvas: body.canvas, key })
    }
  }
  host.api.addEventListener('graphChanged', schedule)
  // The host owns Pinia and its Vue instance. Observe workflow actions there.
  if ('$onAction' in store && typeof store.$onAction === 'function') {
    store.$onAction(({ after }: { after: (callback: () => void) => void }) => after(schedule))
  }
  schedule()
  return {
    schedule,
    reconnect() {
      pending = pending.then(() => {
        for (const last of tracked.values()) if (last.key !== undefined) last.key = ''
      })
      schedule()
    },
  }
}
