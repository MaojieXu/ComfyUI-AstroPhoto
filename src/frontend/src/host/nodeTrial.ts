import { isRecord } from '@/api/errors'
import type { Host } from './types'

type Operation = { class_type: string; inputs: Record<string, unknown> }
const sink = 'astrophoto_preview_target'

/** Only SDK producers can enter a trial. Never send a saved graph or downstream outputs. */
export function trialPrompt(graph: Record<string, Operation>, target: string, port: number, scope: number,
  producers: ReadonlySet<string>) {
  const prompt: Record<string, Operation> = {}
  function collect(id: string) {
    if (Object.hasOwn(prompt, id)) return
    const op = graph[id]
    if (!op || !producers.has(op.class_type)) throw new Error('UNSUPPORTED_PREVIEW_INPUT')
    prompt[id] = { class_type: op.class_type, inputs: { ...op.inputs,
      astrophoto_preview: true, astrophoto_canvas_id: scope } }
    for (const value of Object.values(op.inputs)) {
      if (Array.isArray(value) && typeof value[0] === 'string') collect(value[0])
    }
  }
  collect(target)
  prompt[sink] = { class_type: 'AstroPhotoPreviewTarget', inputs: { image: [target, port], canvas_id: scope } }
  return { prompt, partial_execution_targets: [sink] }
}

export async function runTrial(api: Host['api'], body: ReturnType<typeof trialPrompt>, signal: AbortSignal) {
  async function json(path: string, options?: RequestInit) {
    const response = await api.fetchApi(path, { ...options, signal })
    if (!response.ok) throw new Error('HTTP ' + response.status)
    const data: unknown = await response.json()
    if (!isRecord(data)) throw new Error('INVALID_RESPONSE')
    return data
  }
  const job = await json('/prompt', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body) })
  if (typeof job.prompt_id !== 'string') throw new Error('INVALID_PROMPT')
  const id = job.prompt_id
  const key = encodeURIComponent(id)
  let missing = 0
  for (let delay = 100; !signal.aborted; delay = Math.min(delay * 2, 1500)) {
    await new Promise(resolve => setTimeout(resolve, delay))
    signal.throwIfAborted()
    const item = (await json('/history/' + key))[id]
    if (!isRecord(item)) {
      // Removing a queued prompt leaves no history. Check only after repeated misses.
      if (++missing % 4 === 0) {
        const jobStatus = await api.fetchApi('/jobs/' + key, { signal })
        if (jobStatus.status === 404) throw new Error('PREVIEW_REMOVED')
        if (!jobStatus.ok) throw new Error('HTTP ' + jobStatus.status)
      }
      continue
    }
    const value = isRecord(item.outputs) && item.outputs[sink]
    if (!isRecord(value) || !Array.isArray(value.png) || typeof value.png[0] !== 'string'
      || !Array.isArray(value.size) || !Array.isArray(value.kind) || !Array.isArray(value.generation))
      throw new Error('PREVIEW_FAILED')
    return { url: 'data:image/png;base64,' + value.png[0], size: String(value.size[0]),
      formal: value.kind[0] === 'output', generation: Number(value.generation[0]) }
  }
  throw new Error('CANCELLED')
}
