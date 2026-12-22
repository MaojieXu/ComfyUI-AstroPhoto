import type { Definition } from '@/contracts/nodeEditor'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { available } from '@/api/software'
import type { Host } from '../types'
import { hasPreviewReceipt, readGraph, remember } from '../nodePreviewSession'
import { reference } from '../nodeRender'
import { runTrial, trialPrompt } from '../nodeTrial'
import { required, type Args } from './graph'

export function nodePreviewBridge(host: Host, definitions: ReadonlyMap<string, Definition>, scope: () => Promise<number>,
  display: (id: string) => void) {
  type Job = { status: 'running' | 'failed'; generation?: number }
  const jobs = new Map<string, Job>()
  host.api.addEventListener('reconnecting', () => jobs.clear())
  return async (op: string, args: Args) => {
    const app = required(window.app, 'GRAPH_BUSY')
    const graph = required(host.rootGraphOrUndefined, 'GRAPH_BUSY')
    const owner = host.extensionManager.workflow.activeWorkflow
    const canvas = await scope()
    const { output } = await app.graphToPrompt()
    const active = () => host.rootGraphOrUndefined === graph && host.extensionManager.workflow.activeWorkflow === owner
    if (!active()) throw new Error('CANVAS_CHANGED')

    function target(spec: Args) {
      const id = String(spec.node_id)
      const node = required(graph.getNodeById(id as LGraphNode['id']), 'NODE_NOT_FOUND')
      if (!available(node.type)) throw new Error('SOFTWARE_DISABLED')
      const definition = required(definitions.get(node.type), 'PREVIEW_UNSUPPORTED')
      const viewer = definition.viewers[0]
      const ports = definition.viewers.flatMap(view => view.sources.filter(p => p.direction === 'output'))
      const preferred = viewer?.sources[viewer.default]
      const port = spec.port == null ? (preferred?.direction === 'output' ? preferred : ports[0])
        : ports.find(p => p.port === spec.port)
      if (!port) throw new Error(spec.port == null ? 'PREVIEW_UNSUPPORTED' : 'INVALID_PORT')
      const frame = Number(spec.frame ?? 0)
      if (!port.sequence && frame !== 0) throw new Error('INVALID_FRAME')
      const saved = readGraph(host, definitions, output, canvas, [id, port.slot]).get(id)
      if (saved?.ports[port.slot]?.previewable === false) throw new Error('PREVIEW_UNSUPPORTED')
      if (saved && frame >= saved.ports[port.slot].count) throw new Error('INVALID_FRAME')
      const ref = saved && reference(saved, port.slot, frame)
      if (spec.expected_generation != null && ref?.generation !== spec.expected_generation) throw new Error('PREVIEW_STALE')
      return { id, node, port, frame, ref }
    }
    const before = op === 'compare_preview' ? target(args.before as Args) : target(args)
    const after = op === 'compare_preview' ? target(args.after as Args) : undefined
    function prompt(item: ReturnType<typeof target>) {
      return trialPrompt(output, item.id, item.port.slot, canvas, definitions, item.frame)
    }
    const statusKey = (item: ReturnType<typeof target>) => JSON.stringify(prompt(item))
    function resolve(item: ReturnType<typeof target>) {
      const job = jobs.size ? jobs.get(statusKey(item)) : undefined
      if (job && (!item.ref || item.ref.generation === job.generation))
        throw new Error(job.status === 'running' ? 'PREVIEW_RUNNING' : 'PREVIEW_FAILED')
      if (item.ref) return item.ref
      throw new Error(hasPreviewReceipt(item.node) ? 'PREVIEW_STALE' : 'PREVIEW_NOT_READY')
    }
    if (op !== 'refresh_preview') {
      return { ok: true, data: { sources: after ? [resolve(before), resolve(after)] : [resolve(before)] } }
    }
    // The host reuses valid publications and reruns ones reclaimed since the receipt arrived.
    const body = prompt(before)
    const key = JSON.stringify(body)
    if (jobs.get(key)?.status === 'running') return { ok: true, data: { status: 'running' } }
    const job: Job = { status: 'running', generation: before.ref?.generation }
    jobs.set(key, job)
    void runTrial(host.api, body, AbortSignal.timeout(180000)).then(({ results }) => {
      if (jobs.get(key) !== job) return
      jobs.delete(key)
      if (!active()) return
      for (const [id, receipt] of results) {
        const node = graph.getNodeById(id as LGraphNode['id'])
        if (node && node.type === receipt.type && receipt.canvas_id === canvas) remember(node, receipt)
      }
      display(before.id)
    }).catch(() => {
      if (jobs.get(key) === job) job.status = 'failed'
    })
    return { ok: true, data: { status: 'running' } }
  }
}
