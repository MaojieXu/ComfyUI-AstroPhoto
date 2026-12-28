import type { Definition } from '@/contracts/nodeEditor'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { available } from '@/api/software'
import type { Host } from '../types'
import { hasPreviewReceipt, link, readGraph, remember } from '../nodePreviewSession'
import { reference, type Reference } from '../nodeRender'
import { runTrial, trialPrompt } from '../nodeTrial'
import { required, type Args } from './graph'

export function nodePreviewBridge(host: Host, definitions: ReadonlyMap<string, Definition>, scope: () => Promise<number>,
  display: (id: string) => void, listMemberNames?: (source: Reference, signal: AbortSignal) => Promise<string[]>) {
  type PreviewJob = { jobStatus: 'running' | 'ready' | 'failed'; generation?: number; requestId: number }
  const jobs = new Map<string, PreviewJob>()
  let nextRequestId = 0
  host.api.addEventListener('reconnecting', () => jobs.clear())
  return async (op: string, args: Args) => {
    const app = required(window.app, 'GRAPH_BUSY')
    const graph = required(host.rootGraphOrUndefined, 'GRAPH_BUSY')
    const owner = host.extensionManager.workflow.activeWorkflow
    const canvas = await scope()
    const { output } = await app.graphToPrompt()
    const isCurrentCanvas = () => host.rootGraphOrUndefined === graph && host.extensionManager.workflow.activeWorkflow === owner
    if (!isCurrentCanvas()) throw new Error('CANVAS_CHANGED')

    if (op === 'read_members') {
      const nodeOperation = required(output[String(args.node_id)], 'NODE_NOT_FOUND')
      const edge = required(link(nodeOperation, String(args.input_port)), 'MISSING_INPUT')
      const readSequenceReceipt = () => readGraph(host, definitions, output, canvas, edge).get(edge[0])
      const sequenceReceipt = required(readSequenceReceipt(), 'PREVIEW_NOT_READY')
      const sourceReference = required(reference(sequenceReceipt, edge[1], 0), 'PREVIEW_NOT_READY')
      const names = await required(listMemberNames, 'PREVIEW_UNSUPPORTED')(sourceReference, AbortSignal.timeout(5000))
      if (!isCurrentCanvas() || readSequenceReceipt()?.generation !== sequenceReceipt.generation) throw new Error('PREVIEW_STALE')
      return { ok: true, data: { generation: sequenceReceipt.generation, names } }
    }

    function target(previewTargetFields: Args) {
      const id = String(previewTargetFields.node_id)
      const node = required(graph.getNodeById(id as LGraphNode['id']), 'NODE_NOT_FOUND')
      if (!available(node.type)) throw new Error('SOFTWARE_DISABLED')
      const definition = required(definitions.get(node.type), 'PREVIEW_UNSUPPORTED')
      const viewer = definition.viewers[0]
      const ports = definition.viewers.flatMap(view => view.sources.filter(p => p.direction === 'output'))
      const preferred = viewer?.sources[viewer.default]
      const port = previewTargetFields.port == null ? (preferred?.direction === 'output' ? preferred : ports[0])
        : ports.find(p => p.port === previewTargetFields.port)
      if (!port) throw new Error(previewTargetFields.port == null ? 'PREVIEW_UNSUPPORTED' : 'INVALID_PORT')
      const frame = Number(previewTargetFields.frame ?? 0)
      if (!port.sequence && frame !== 0) throw new Error('INVALID_FRAME')
      const saved = readGraph(host, definitions, output, canvas, [id, port.slot]).get(id)
      if (saved?.ports[port.slot]?.canPreview === false) throw new Error('PREVIEW_UNSUPPORTED')
      if (saved && frame >= saved.ports[port.slot].count) throw new Error('INVALID_FRAME')
      const ref = saved && reference(saved, port.slot, frame)
      if (previewTargetFields.expected_generation != null && ref?.generation !== previewTargetFields.expected_generation) throw new Error('PREVIEW_STALE')
      return { id, node, port, frame, ref, requestId: previewTargetFields.request_id }
    }
    const before = op === 'compare_preview' ? target(args.before as Args) : target(args)
    const after = op === 'compare_preview' ? target(args.after as Args) : undefined
    function prompt(item: ReturnType<typeof target>) {
      return trialPrompt(output, item.id, item.port.slot, canvas, definitions, item.frame)
    }
    const buildPreviewJobKey = (selectedPreviewTarget: ReturnType<typeof target>) => JSON.stringify(prompt(selectedPreviewTarget))
    function resolve(item: ReturnType<typeof target>) {
      const job = jobs.size ? jobs.get(buildPreviewJobKey(item)) : undefined
      if (item.requestId != null && job?.requestId !== item.requestId) throw new Error('PREVIEW_STALE')
      if (item.requestId != null && job?.jobStatus === 'running') throw new Error('PREVIEW_RUNNING')
      if (item.requestId != null && job?.jobStatus === 'failed') throw new Error('PREVIEW_FAILED')
      if (item.requestId != null && job?.jobStatus === 'ready' && item.ref?.generation !== job.generation)
        throw new Error('PREVIEW_STALE')
      if (job && job.jobStatus !== 'ready' && (!item.ref || item.ref.generation === job.generation))
        throw new Error(job.jobStatus === 'running' ? 'PREVIEW_RUNNING' : 'PREVIEW_FAILED')
      if (item.ref) return item.ref
      throw new Error(hasPreviewReceipt(item.node) ? 'PREVIEW_STALE' : 'PREVIEW_NOT_READY')
    }
    if (op !== 'refresh_preview') {
      return { ok: true, data: { sources: after ? [resolve(before), resolve(after)] : [resolve(before)] } }
    }
    // The host reuses valid publications and reruns ones reclaimed since the receipt arrived.
    const body = prompt(before)
    const key = JSON.stringify(body)
    const currentJob = jobs.get(key)
    if (currentJob?.jobStatus === 'running') return { ok: true, data: { status: 'running', request_id: currentJob.requestId } }
    const job: PreviewJob = { jobStatus: 'running', generation: before.ref?.generation, requestId: ++nextRequestId }
    jobs.set(key, job)
    if (jobs.size > 64) {
      const oldestKey = jobs.keys().next().value
      if (oldestKey && oldestKey !== key) jobs.delete(oldestKey)
    }
    void runTrial(host.api, body, AbortSignal.timeout(180000)).then(({ results }) => {
      if (jobs.get(key) !== job) return
      if (!isCurrentCanvas()) { job.jobStatus = 'failed'; return }
      for (const [id, receipt] of results) {
        const node = graph.getNodeById(id as LGraphNode['id'])
        if (node && node.type === receipt.type && receipt.canvas_id === canvas) {
          remember(node, receipt)
          if (id === before.id) job.generation = receipt.generation
        }
      }
      job.jobStatus = 'ready'
      display(before.id)
    }).catch(() => {
      if (jobs.get(key) === job) job.jobStatus = 'failed'
    })
    return { ok: true, data: { status: 'running', request_id: job.requestId } }
  }
}
