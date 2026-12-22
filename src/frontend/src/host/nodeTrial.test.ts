import type { Definition } from '@/contracts/nodeEditor'
import { describe, expect, it, vi } from 'vitest'
import { nodeDefinition } from './widgets/bindings'
import { readImportTask, readReceipt, reference } from './nodeRender'
import { PROMPT_TIMEOUT_MS, runTrial, trialPrompt } from './nodeTrial'
import type { Host } from './types'

const graph = {
  '1': { class_type: 'Source', inputs: { level: 3 } },
  '2': { class_type: 'Multiply', inputs: { image: ['1', 0], factor: 2 } },
  '3': { class_type: 'Import', inputs: { image: ['2', 0] } },
}
const definitions = new Map<string, Definition>([
  ['Source', { inputs: [], viewers: [], controls: [] }],
  ['Multiply', { inputs: ['image'], viewers: [], controls: [] }],
])
const make = () => trialPrompt(graph, '2', 0, 7, definitions)

function trialApi(fetchApi: Host['api']['fetchApi']) {
  const events = new EventTarget()
  return { events, api: Object.assign(events, { fetchApi }) as unknown as Host['api'] }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(accept => { resolve = accept })
  return { promise, resolve }
}

it('only collects connected optional images and keeps them fixed in batch trials', () => {
  const schema = nodeDefinition({ optional: {
    reference: ['IMAGE', {}],
    astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
      inputs: ['image', 'reference'], batch: 'image', viewers: [], controls: [],
    } }],
  } })!
  const layout = new Map<string, Definition>([...definitions, ['Multiply', schema]])
  const source = { ...graph, '4': graph['1'] }
  expect(trialPrompt(source, '2', 0, 7, layout, 2).prompt['4']).toBeUndefined()
  const connected = { ...source, '2': { ...graph['2'], inputs: { image: ['1', 0], reference: ['4', 0] } } }
  const trial = trialPrompt(connected, '2', 0, 7, layout, 2)
  expect(trial.prompt['2'].inputs.astrophoto_frame).toBe(2)
  expect(trial.prompt['4'].inputs).not.toHaveProperty('astrophoto_frame')
  expect(() => trialPrompt({ ...connected, '2': { class_type: 'Multiply', inputs: {} } }, '2', 0, 7, layout))
    .toThrow('MISSING_INPUT image')
})

it.each([true, false])('propagates a full-sequence requirement through shared Batch parents (frame first=%s)', frameFirst => {
  const schema = (inputs: string[], batch?: string): Definition => ({ inputs, batch, controls: [], viewers: [] })
  const types = new Map([
    ['Source', schema([])],
    ['ClipBatch', schema(['image'], 'image')],
    ['Stack', schema(['frames'])],
    ['CalibrationBatch', schema(frameFirst ? ['image', 'bias'] : ['bias', 'image'], 'image')],
  ])
  const operations = {
    '1': graph['1'],
    '2': { class_type: 'ClipBatch', inputs: { image: ['1', 0] } },
    '3': { class_type: 'ClipBatch', inputs: { image: ['2', 0] } },
    '4': { class_type: 'Stack', inputs: { frames: ['3', 0] } },
    '5': { class_type: 'CalibrationBatch', inputs: { image: ['3', 0], bias: ['4', 0] } },
  }
  const { prompt } = trialPrompt(operations, '5', 0, 7, types, 1)
  expect(prompt['5'].inputs.astrophoto_frame).toBe(1)
  expect(prompt['3'].inputs.astrophoto_frame).toBe(-1)
  expect(prompt['2'].inputs.astrophoto_frame).toBe(-1)
  expect(prompt['4'].inputs).not.toHaveProperty('astrophoto_frame')
})

it('rejects mismatched region channels while allowing missing residuals', () => {
  const row = { index: 0, total: 20, valid: [18], levels: [0.25], dispersion: [0.1],
    accepted: [true], residual_sigma: [null], reason: 'accepted' }
  const message = { astrophoto_result: [{ canvas_id: 1, node_id: '1', generation: 1, type: 'Transform',
    kind: 'preview', parameters: {}, parents: {}, ports: [], region_report: [row], sampling_size: [10, 10] }] }
  expect(readReceipt(message)?.region_report).toEqual([row])
  row.valid.push(10)
  expect(readReceipt(message)).toBeUndefined()
})

describe('SDK trial submission', () => {
  it('targets only a temporary output and never mutates the formal graph', () => {
    const { prompt, partial_execution_targets: [target] } = make()
    expect(Object.keys(prompt)).toEqual(['1', '2', target])
    expect(prompt[target].inputs.image).toEqual(['2', 0])
    expect(prompt['1'].inputs).toEqual({ level: 3, astrophoto_preview: true, astrophoto_canvas_id: 7 })
    expect(graph['1'].inputs).toEqual({ level: 3 })
    expect(() => trialPrompt(graph, '3', 0, 7, definitions)).toThrow('UNSUPPORTED')
  })

  it('reads only the accepted prompt and rejects a failed preview', async () => {
    const fetchApi = vi.fn().mockResolvedValueOnce(Response.json({ prompt_id: 'job' }))
      .mockResolvedValueOnce(Response.json({ job: { outputs: {} } }))
    const { api } = trialApi(fetchApi)
    await expect(runTrial(api, make(), new AbortController().signal))
      .rejects.toThrow('PREVIEW_FAILED')
    expect(fetchApi.mock.calls[1][0]).toBe('/history/job')
  })

  it('registers before submission and coalesces early status notifications', async () => {
    vi.useFakeTimers()
    try {
      const events = new EventTarget()
      const add = vi.spyOn(events, 'addEventListener')
      const remove = vi.spyOn(events, 'removeEventListener')
      const prompt = deferred<Response>()
      const fetchApi = vi.fn((path: string) => {
        if (path === '/prompt') {
          expect(add).toHaveBeenCalledWith('status', expect.any(Function))
          return prompt.promise
        }
        if (path === '/history/job') return Promise.resolve(Response.json({
          job: { outputs: { astrophoto_preview_target: { generation: [4] } } },
        }))
        return Promise.resolve(Response.json({}))
      })
      const api = Object.assign(events, { fetchApi }) as unknown as Host['api']
      const pending = runTrial(api, make(), new AbortController().signal)
      expect(add).toHaveBeenCalledTimes(1)
      const emit = (detail: unknown) => events.dispatchEvent(new CustomEvent('status', { detail }))
      emit({ exec_info: { queue_remaining: 2 } })
      emit({ exec_info: { queue_remaining: 1 } })
      prompt.resolve(Response.json({ prompt_id: 'job' }))
      await vi.advanceTimersByTimeAsync(0)
      await expect(pending).resolves.toMatchObject({ generation: 4 })
      expect(fetchApi.mock.calls.filter(([path]) => path === '/history/job')).toHaveLength(1)
      expect(remove).toHaveBeenCalledWith('status', add.mock.calls[0][1])
      expect(remove).toHaveBeenCalledTimes(1)
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('does not submit a prompt cancelling before the request starts', async () => {
    const fetchApi = vi.fn()
    const { api } = trialApi(fetchApi)
    const controller = new AbortController()
    controller.abort()
    await expect(runTrial(api, make(), controller.signal)).rejects.toThrow()
    expect(fetchApi).not.toHaveBeenCalled()
  })

  it('waits for a delayed prompt receipt and completes targeted cancellation before rejecting', async () => {
    const prompt = deferred<Response>()
    const cancel = deferred<Response>()
    let submissionSignal!: AbortSignal
    const fetchApi = vi.fn((path: string, options?: RequestInit) => {
      if (path === '/prompt') {
        submissionSignal = options?.signal as AbortSignal
        return prompt.promise
      }
      if (path === '/jobs/job/cancel') return cancel.promise
      return Promise.resolve(Response.json({}))
    })
    const { api } = trialApi(fetchApi)
    const controller = new AbortController()
    let settled = false
    let error: unknown
    const pending = runTrial(api, make(), controller.signal).then(
      () => { settled = true },
      reason => { settled = true; error = reason },
    )
    expect(submissionSignal).toBeInstanceOf(AbortSignal)
    expect(submissionSignal).not.toBe(controller.signal)
    controller.abort()
    await Promise.resolve()
    expect(settled).toBe(false)
    expect(submissionSignal.aborted).toBe(false)
    expect(fetchApi.mock.calls.some(([path]) => path === '/jobs/job/cancel')).toBe(false)

    prompt.resolve(Response.json({ prompt_id: 'job' }))
    await vi.waitFor(() => {
      expect(fetchApi).toHaveBeenCalledWith('/jobs/job/cancel', { method: 'POST', signal: expect.any(AbortSignal) })
    })
    expect(settled).toBe(false)

    cancel.resolve(Response.json({ cancelled: true }))
    await pending
    expect(settled).toBe(true)
    expect((error as Error).name).toBe('AbortError')
  })

  it('releases a cancelled trial if the cancel endpoint stops responding', async () => {
    vi.useFakeTimers()
    try {
      let cancelSignal!: AbortSignal
      const { api } = trialApi(vi.fn(async (path: string, options?: RequestInit) => {
        if (path === '/prompt') return Response.json({ prompt_id: 'job' })
        if (path !== '/jobs/job/cancel') throw new Error(path)
        cancelSignal = options!.signal!
        return new Promise<Response>((_, reject) => {
          cancelSignal.addEventListener('abort', () => reject(cancelSignal.reason), { once: true })
        })
      }))
      const controller = new AbortController()
      const pending = runTrial(api, make(), controller.signal).catch(error => error)
      await vi.advanceTimersByTimeAsync(0)
      controller.abort()
      expect(cancelSignal.aborted).toBe(false)
      await vi.advanceTimersByTimeAsync(PROMPT_TIMEOUT_MS)
      expect(cancelSignal.aborted).toBe(true)
      expect(await pending).toBe(controller.signal.reason)
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('times out a disconnected prompt response on its independent submission signal', async () => {
    vi.useFakeTimers()
    try {
      let submissionSignal!: AbortSignal
      const fetchApi = vi.fn((path: string, options?: RequestInit) => {
        if (path === '/prompt') {
          submissionSignal = options?.signal as AbortSignal
          return new Promise<Response>((_, reject) => {
            submissionSignal.addEventListener('abort', () => reject(submissionSignal.reason), { once: true })
          })
        }
        return Promise.resolve(Response.json({}))
      })
      const { api } = trialApi(fetchApi)
      const trial = new AbortController()
      const pending = runTrial(api, make(), trial.signal).then(() => undefined, reason => reason)
      expect(submissionSignal).not.toBe(trial.signal)
      await vi.advanceTimersByTimeAsync(PROMPT_TIMEOUT_MS - 1)
      expect(submissionSignal.aborted).toBe(false)
      await vi.advanceTimersByTimeAsync(1)
      expect(submissionSignal.aborted).toBe(true)
      await expect(pending).resolves.toMatchObject({ message: 'PROMPT_TIMEOUT' })
      expect(fetchApi.mock.calls.some(([path]) => path.startsWith('/jobs/'))).toBe(false)
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('ignores disconnected null status and falls back after 1000 ms', async () => {
    vi.useFakeTimers()
    try {
      let historyCalls = 0
      const fetchApi = vi.fn((path: string) => {
        if (path === '/prompt') return Promise.resolve(Response.json({ prompt_id: 'job' }))
        if (path === '/history/job') {
          historyCalls += 1
          return Promise.resolve(Response.json({
            job: { outputs: { astrophoto_preview_target: { generation: [7] } } },
          }))
        }
        return Promise.resolve(Response.json({}))
      })
      const { api, events } = trialApi(fetchApi)
      const pending = runTrial(api, make(), new AbortController().signal)
      await vi.advanceTimersByTimeAsync(0)
      events.dispatchEvent(new CustomEvent('status', { detail: null }))
      await vi.advanceTimersByTimeAsync(999)
      expect(historyCalls).toBe(0)
      expect(vi.getTimerCount()).toBe(1)
      await vi.advanceTimersByTimeAsync(1)
      await expect(pending).resolves.toMatchObject({ generation: 7 })
      expect(historyCalls).toBe(1)
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('reads its own history immediately on a non-null status event', async () => {
    vi.useFakeTimers()
    try {
      const fetchApi = vi.fn((path: string) => {
        if (path === '/prompt') return Promise.resolve(Response.json({ prompt_id: 'job' }))
        if (path === '/history/job') return Promise.resolve(Response.json({
          job: { outputs: { astrophoto_preview_target: { generation: [8] } } },
        }))
        return Promise.resolve(Response.json({}))
      })
      const { api, events } = trialApi(fetchApi)
      const pending = runTrial(api, make(), new AbortController().signal)
      await vi.advanceTimersByTimeAsync(0)
      events.dispatchEvent(new CustomEvent('status', { detail: { exec_info: { queue_remaining: 0 } } }))
      await expect(pending).resolves.toMatchObject({ generation: 8 })
      expect(fetchApi.mock.calls.filter(([path]) => path === '/history/job')).toHaveLength(1)
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('coalesces status notifications while a history read is in flight', async () => {
    vi.useFakeTimers()
    try {
      const reads: Array<ReturnType<typeof deferred<Response>>> = []
      let active = 0
      let maxActive = 0
      const fetchApi = vi.fn((path: string) => {
        if (path === '/prompt') return Promise.resolve(Response.json({ prompt_id: 'job' }))
        if (path === '/history/job') {
          const read = deferred<Response>()
          reads.push(read)
          active += 1
          maxActive = Math.max(maxActive, active)
          return read.promise.finally(() => { active -= 1 })
        }
        return Promise.resolve(Response.json({ status: 'in_progress' }))
      })
      const { api, events } = trialApi(fetchApi)
      const pending = runTrial(api, make(), new AbortController().signal)
      await vi.advanceTimersByTimeAsync(0)
      const emit = (detail: unknown) => events.dispatchEvent(new CustomEvent('status', { detail }))
      emit({ exec_info: { queue_remaining: 2 } })
      await vi.advanceTimersByTimeAsync(0)
      expect(reads).toHaveLength(1)
      emit({ exec_info: { queue_remaining: 1 } })
      emit({ exec_info: { queue_remaining: 0 } })
      emit(null)
      await vi.advanceTimersByTimeAsync(0)
      expect(reads).toHaveLength(1)
      reads[0].resolve(Response.json({}))
      await vi.advanceTimersByTimeAsync(0)
      expect(reads).toHaveLength(2)
      expect(maxActive).toBe(1)
      reads[1].resolve(Response.json({
        job: { outputs: { astrophoto_preview_target: { generation: [9] } } },
      }))
      await expect(pending).resolves.toMatchObject({ generation: 9 })
      expect(reads).toHaveLength(2)
      expect(maxActive).toBe(1)
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('throttles job checks by elapsed time rather than status event count', async () => {
    vi.useFakeTimers()
    try {
      let history: Record<string, unknown> = {}
      const fetchApi = vi.fn((path: string) => {
        if (path === '/prompt') return Promise.resolve(Response.json({ prompt_id: 'job' }))
        if (path === '/history/job') return Promise.resolve(Response.json(history))
        if (path === '/jobs/job') return Promise.resolve(Response.json({ status: 'in_progress' }))
        return Promise.resolve(Response.json({}))
      })
      const { api, events } = trialApi(fetchApi)
      const pending = runTrial(api, make(), new AbortController().signal)
      await vi.advanceTimersByTimeAsync(0)
      const emit = (detail: unknown) => events.dispatchEvent(new CustomEvent('status', { detail }))
      const jobChecks = () => fetchApi.mock.calls.filter(([path]) => path === '/jobs/job').length
      for (let index = 0; index < 6; index += 1) {
        emit({ exec_info: { queue_remaining: 1 } })
        await vi.advanceTimersByTimeAsync(0)
      }
      expect(jobChecks()).toBe(0)
      await vi.advanceTimersByTimeAsync(999)
      emit({ exec_info: { queue_remaining: 1 } })
      await vi.advanceTimersByTimeAsync(0)
      expect(jobChecks()).toBe(0)
      await vi.advanceTimersByTimeAsync(1)
      emit({ exec_info: { queue_remaining: 1 } })
      await vi.advanceTimersByTimeAsync(0)
      expect(jobChecks()).toBe(1)
      for (let index = 0; index < 3; index += 1) {
        emit({ exec_info: { queue_remaining: 1 } })
        await vi.advanceTimersByTimeAsync(0)
      }
      expect(jobChecks()).toBe(1)
      await vi.advanceTimersByTimeAsync(999)
      emit({ exec_info: { queue_remaining: 1 } })
      await vi.advanceTimersByTimeAsync(0)
      expect(jobChecks()).toBe(1)
      await vi.advanceTimersByTimeAsync(1)
      emit({ exec_info: { queue_remaining: 1 } })
      await vi.advanceTimersByTimeAsync(0)
      expect(jobChecks()).toBe(2)
      history = { job: { outputs: { astrophoto_preview_target: { generation: [3] } } } }
      emit({ exec_info: { queue_remaining: 0 } })
      await expect(pending).resolves.toMatchObject({ generation: 3 })
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('removes the status listener when submission fails', async () => {
    const events = new EventTarget()
    const add = vi.spyOn(events, 'addEventListener')
    const remove = vi.spyOn(events, 'removeEventListener')
    const fetchApi = vi.fn(() => Promise.reject(new Error('OFFLINE')))
    const api = Object.assign(events, { fetchApi }) as unknown as Host['api']
    await expect(runTrial(api, make(), new AbortController().signal)).rejects.toThrow('OFFLINE')
    expect(remove).toHaveBeenCalledWith('status', add.mock.calls[0][1])
    expect(remove).toHaveBeenCalledTimes(1)
  })

  it('cleans up the status listener and timer when history fails', async () => {
    vi.useFakeTimers()
    try {
      const fetchApi = vi.fn((path: string) => {
        if (path === '/prompt') return Promise.resolve(Response.json({ prompt_id: 'job' }))
        if (path === '/history/job') return Promise.resolve(Response.json({ job: { outputs: {} } }))
        return Promise.resolve(Response.json({}))
      })
      const { api, events } = trialApi(fetchApi)
      const remove = vi.spyOn(events, 'removeEventListener')
      const pending = runTrial(api, make(), new AbortController().signal)
      await vi.advanceTimersByTimeAsync(0)
      expect(vi.getTimerCount()).toBe(1)
      events.dispatchEvent(new CustomEvent('status', { detail: { exec_info: { queue_remaining: 0 } } }))
      await expect(pending).rejects.toThrow('PREVIEW_FAILED')
      expect(remove).toHaveBeenCalledWith('status', expect.any(Function))
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('cancels the accepted prompt when its signal aborts', async () => {
    vi.useFakeTimers()
    try {
      const controller = new AbortController()
      const fetchApi = vi.fn(async (path: string) => {
        if (path === '/prompt') return Response.json({ prompt_id: 'job' })
        if (path === '/jobs/job/cancel') return Response.json({ cancelled: true })
        return Response.json({})
      })
      const { api, events } = trialApi(fetchApi)
      const remove = vi.spyOn(events, 'removeEventListener')
      const pending = runTrial(api, make(), controller.signal)
      await vi.advanceTimersByTimeAsync(0)
      controller.abort()
      await expect(pending).rejects.toThrow()
      expect(fetchApi).toHaveBeenCalledWith('/jobs/job/cancel', { method: 'POST', signal: expect.any(AbortSignal) })
      expect(remove).toHaveBeenCalledWith('status', expect.any(Function))
      expect(vi.getTimerCount()).toBe(0)
    } finally {
      vi.useRealTimers()
    }
  })

  it('stops on a removed queue item but accepts a slow retry', async () => {
    vi.useFakeTimers()
    try {
      const fetchApi = vi.fn(async (path: string) => {
        if (path === '/prompt') return Response.json({ prompt_id: 'job' })
        if (path === '/jobs/job') return new Response(null, { status: 404 })
        return Response.json({})
      })
      const { api } = trialApi(fetchApi)
      const removed = expect(runTrial(api, make(), new AbortController().signal)).rejects.toThrow('PREVIEW_REMOVED')
      await vi.advanceTimersByTimeAsync(1500)
      await removed
      expect(fetchApi).toHaveBeenLastCalledWith('/jobs/job', expect.anything())
      expect(vi.getTimerCount()).toBe(0)
      let checked = false
      fetchApi.mockImplementation(async path => {
        if (path === '/prompt') return Response.json({ prompt_id: 'retry' })
        if (path === '/jobs/retry') {
          checked = true
          return Response.json({ status: 'in_progress' })
        }
        const result = { generation: [5] }
        return Response.json(checked ? { retry: { outputs: { astrophoto_preview_target: result } } } : {})
      })
      const retry = runTrial(api, make(), new AbortController().signal)
      await vi.advanceTimersByTimeAsync(3000)
      await expect(retry).resolves.toMatchObject({ generation: 5 })
    } finally {
      vi.useRealTimers()
    }
  })
})

it('reads the V3 component projection and requests only the selected frame along the batch input', () => {
  const source = { direction: 'input', port: 'image', slot: 0, sequence: true }
  const schema = nodeDefinition({
    required: { factor: ['FLOAT', { default: 2, min: 0, max: 10, step: 0.1 }] },
    optional: { astrophoto_preview: ['BOOLEAN', { astrophoto_components: {
      inputs: ['image'], batch: 'image', viewers: [{ id: '0', sources: [source], default: 0 }],
      controls: [{ kind: 'slider', id: 'factor' }],
    } }] },
  })!
  expect(schema.controls[0]).toMatchObject({ id: 'factor', default: 2, step: 0.1 })
  const layout = new Map<string, Definition>([...definitions, ['Multiply', schema]])
  const body = trialPrompt(graph, '2', 0, 7, layout, 1)
  expect(body.prompt['2'].inputs.astrophoto_frame).toBe(1)
  expect(body.prompt['1'].inputs.astrophoto_frame).toBeUndefined()
  expect(body.prompt['3']).toBeUndefined()
  expect(() => trialPrompt({ '2': { class_type: 'Multiply', inputs: {} } }, '2', 0, 7,
    layout)).toThrow('MISSING_INPUT image')
})

it('resolves a compact history receipt without confusing frame 1 with frame 0', async () => {
  const receipt = { canvas_id: 7, node_id: '2', generation: 5, kind: 'preview', trial: true,
    ports: [{ id: 'result', count: 3, frame: 1, sequence: true }], parents: {}, type: 'Multiply', parameters: {} }
  const fetchApi = vi.fn().mockResolvedValueOnce(Response.json({ prompt_id: 'job' }))
    .mockResolvedValueOnce(Response.json({ job: { outputs: {
      '2': { astrophoto_result: [receipt] }, astrophoto_preview_target: { generation: [5] },
    } } }))
  const { api } = trialApi(fetchApi)
  const data = await runTrial(api, make(), new AbortController().signal)
  const record = data.results.get('2')!
  expect(reference(record, 0, 0)).toBeUndefined()
  expect(reference(record, 0, 1)).toEqual({ canvas_id: 7, node_id: '2', generation: 5, port: 'result.1' })
})

it('keeps dynamic legacy connections and submits only the dependencies of a read-only Core preview', () => {
  const producer = { controls: [], viewers: [] }
  const layout = new Map<string, Definition>([
    ['ImportFile', { ...producer, inputs: [], dynamicInputs: [] }],
    ['CollectFiles', { ...producer, inputs: ['files', 'folders'], dynamicInputs: ['files', 'folders'] }],
    ['CollectFolder', { ...producer, inputs: ['source'], importSink: true, dynamicInputs: [] }],
    ['ImageOp', { ...producer, inputs: ['image'] }],
  ])
  const core = {
    '1': { class_type: 'ImportFile', inputs: { source: 'asset:test:27' } },
    '2': { class_type: 'ImageOp', inputs: { image: ['1', 0] } },
    '3': { class_type: 'CollectFiles', inputs: { 'files.file2': ['2', 0], 'files.file0': ['1', 0] } },
    '4': { class_type: 'CollectFolder', inputs: { source: ['3', 0], catalog: '{"name":"Sequence"}' } },
  }
  const { prompt } = trialPrompt(core, '3', 0, 7, layout, 0, true)
  expect(prompt['4']).toBeUndefined()
  expect(prompt['3'].inputs['files.file2']).toEqual(['2', 0])
  expect(prompt['3'].inputs.astrophoto_readonly).toBeUndefined()
  expect(prompt['2'].inputs.astrophoto_readonly).toBe(true)
  expect(() => trialPrompt(core, '4', 0, 7, layout, 0, true)).toThrow('IMPORT_REQUIRES_FORMAL_RUN')
})

it('requires canvas and node ownership on import receipts', () => {
  const task = { id: 12, canvas_id: 7, node_id: '3' }
  expect(readImportTask({ astrophoto_import_task: [task] })).toEqual(task)
  expect(readImportTask({ astrophoto_import_task: [12] })).toBeUndefined()
  expect(readImportTask({ astrophoto_result: [{ generation: 12 }] })).toBeUndefined()
})
