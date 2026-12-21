import type { Definition } from '@/contracts/nodeEditor'
import { readReceipt, type Results } from './nodeRender'
import { available } from '@/api/software'
import { isRecord } from '@/api/errors'
import type { Host } from './types'

export type Operation = { class_type: string; inputs: Record<string, unknown> }
const sink = 'astrophoto_preview_target'

/** Only SDK producers can enter a trial. Never send a saved graph or downstream outputs. */
export function trialPrompt(graph: Record<string, Operation>, target: string, port: number, scope: number,
  definitions: ReadonlyMap<string, Definition>, frame = 0, readonly = false) {
  const prompt: Record<string, Operation> = {}
  function collect(id: string, selected: number) {
    if (Object.hasOwn(prompt, id)) return
    const op = graph[id]
    const definition = op && definitions.get(op.class_type)
    if (!definition) throw new Error('UNSUPPORTED_PREVIEW_INPUT')
    if (definition.importSink) throw new Error('IMPORT_REQUIRES_FORMAL_RUN')
    if (!available(op.class_type)) throw new Error('SOFTWARE_DISABLED')
    const selection = definition.batch ? { astrophoto_frame: selected } : {}
    prompt[id] = { class_type: op.class_type, inputs: { ...op.inputs, ...selection,
      ...(readonly && !definition.dynamicInputs ? { astrophoto_readonly: true } : {}),
      astrophoto_preview: true, astrophoto_canvas_id: scope } }
    for (const name of definition.inputs) {
      if (definition.dynamicInputs?.includes(name)) {
        for (const [key, value] of Object.entries(op.inputs)) {
          if (key.startsWith(name + '.') && Array.isArray(value) && typeof value[0] === 'string') collect(value[0], -1)
        }
        continue
      }
      const value = op.inputs[name]
      if (value == null && definition.optionalInputs?.includes(name)) continue
      if (Array.isArray(value) && typeof value[0] === 'string') collect(value[0], definition.batch === name ? selected : -1)
      else throw new Error('MISSING_INPUT ' + name)
    }
  }
  collect(target, frame)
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
    if (!isRecord(value) || !Array.isArray(value.generation) || !isRecord(item.outputs))
      throw new Error('PREVIEW_FAILED')
    const results: Results = new Map()
    for (const [node, output] of Object.entries(item.outputs)) {
      const entry = readReceipt(output)
      if (entry && entry.node_id === node) results.set(node, entry)
    }
    return { results, generation: Number(value.generation[0]) }
  }
  throw new Error('CANCELLED')
}
