import type { Definition } from '@/contracts/nodeEditor'
import { readReceipt, type Results } from './nodeRender'
import { available } from '@/api/software'
import { isRecord } from '@/api/errors'
import type { Host } from './types'

export type Operation = { class_type: string; inputs: Record<string, unknown> }
const sink = 'astrophoto_preview_target'
const fallbackDelay = 1000
const jobsCheckInterval = 1000
export const PROMPT_TIMEOUT_MS = 10_000

async function boundedRequest<T>(request: (signal: AbortSignal) => Promise<T>) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(new Error('PROMPT_TIMEOUT')), PROMPT_TIMEOUT_MS)
  try {
    return await request(controller.signal)
  } finally {
    clearTimeout(timer)
  }
}

function wait(delay: number, signal: AbortSignal) {
  let wake: (() => void) | undefined
  const promise = new Promise<void>((resolve, reject) => {
    if (signal.aborted) {
      reject(signal.reason)
      return
    }
    const timer = setTimeout(finish, delay)
    function cleanup() {
      clearTimeout(timer)
      signal.removeEventListener('abort', abort)
      wake = undefined
    }
    function finish() {
      cleanup()
      resolve()
    }
    function abort() {
      cleanup()
      reject(signal.reason)
    }
    wake = finish
    signal.addEventListener('abort', abort, { once: true })
  })
  return { promise, wake: () => wake?.() }
}

/** Only SDK producers can enter a trial. Never send a saved graph or downstream outputs. */
export function trialPrompt(graph: Record<string, Operation>, target: string, port: number, scope: number,
  definitions: ReadonlyMap<string, Definition>, frame = 0, readonly = false) {
  const prompt: Record<string, Operation> = {}
  function collect(id: string, selected: number) {
    if (Object.hasOwn(prompt, id)) {
      // A shared producer can feed both a selected frame and a whole-sequence consumer.
      const existing = prompt[id].inputs.astrophoto_frame
      if (existing == null || existing === -1 || existing === selected) return
      selected = -1
    }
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

export async function runTrial(
  api: Host['api'], body: ReturnType<typeof trialPrompt>, signal: AbortSignal,
  reportTrialPhase?: (phase: 'queued' | 'computing') => void,
) {
  async function json(path: string, options?: RequestInit) {
    const response = await api.fetchApi(path, { signal, ...options })
    if (!response.ok) throw new Error('HTTP ' + response.status)
    const data: unknown = await response.json()
    if (!isRecord(data)) throw new Error('INVALID_RESPONSE')
    return data
  }
  let notified = false
  let wake: (() => void) | undefined
  function onStatus({ detail }: CustomEvent<unknown>) {
    if (detail == null) return
    notified = true
    wake?.()
  }
  try {
    api.addEventListener('status', onStatus)
    signal.throwIfAborted()
    // Once submitted, a delayed prompt response may still carry the only job ID.
    const job = await boundedRequest(submission => json('/prompt', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal: submission,
    }))
    if (typeof job.prompt_id !== 'string') throw new Error('INVALID_PROMPT')
    const id = job.prompt_id
    const key = encodeURIComponent(id)
    let cancelling: Promise<void> | undefined
    function cancel() {
      cancelling ??= boundedRequest(signal => api.fetchApi('/jobs/' + key + '/cancel', { method: 'POST', signal }))
        .then(() => undefined, () => undefined)
    }
    try {
      signal.addEventListener('abort', cancel, { once: true })
      if (signal.aborted) {
        cancel()
        signal.throwIfAborted()
      }
      reportTrialPhase?.('queued')
      let lastJobCheck = Date.now()
      for (;;) {
        signal.throwIfAborted()
        if (!notified) {
          const waiting = wait(fallbackDelay, signal)
          wake = waiting.wake
          try {
            await waiting.promise
          } finally {
            wake = undefined
          }
        }
        signal.throwIfAborted()
        notified = false
        const item = (await json('/history/' + key))[id]
        signal.throwIfAborted()
        if (!isRecord(item)) {
          const now = Date.now()
          if (now - lastJobCheck >= jobsCheckInterval) {
            lastJobCheck = now
            const jobStatus = await api.fetchApi('/jobs/' + key, { signal })
            signal.throwIfAborted()
            if (jobStatus.status === 404) throw new Error('PREVIEW_REMOVED')
            if (!jobStatus.ok) throw new Error('HTTP ' + jobStatus.status)
            if (reportTrialPhase) {
              const jobDetails: unknown = await jobStatus.json()
              signal.throwIfAborted()
              if (isRecord(jobDetails) && jobDetails.id === id) {
                if (jobDetails.status === 'in_progress') reportTrialPhase('computing')
                if (jobDetails.status === 'pending') reportTrialPhase('queued')
              }
            }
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
    } finally {
      signal.removeEventListener('abort', cancel)
      await cancelling
    }
  } finally {
    api.removeEventListener('status', onStatus)
  }
}
