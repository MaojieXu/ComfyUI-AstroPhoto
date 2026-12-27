import { afterEach, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Definition, NamedSource } from '@/contracts/nodeEditor'
import { NODE_PREVIEW_DEBOUNCE_MS, previewSession, readGraph, remember } from './nodePreviewSession'
import type { Host } from './types'
import type { ReadImage, Receipt } from './nodeRender'

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

const input: NamedSource = { direction: 'input', port: 'files', slot: 0, sequence: true, label: 'Input' }
const output: NamedSource = { direction: 'output', port: 'folder', slot: 0, sequence: true, label: 'Output' }
const PREVIEW_FALLBACK_MS = 1_000

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>(accept => { resolve = accept })
  return { promise, resolve }
}

function frameBytes(marker = 0, independent = false) {
  const buffer = new ArrayBuffer(8 * 8)
  new Uint8Array(buffer).fill(marker)
  return {
    buffer,
    headers: new Headers({
      'Content-Type': 'application/octet-stream',
      'X-AstroPhoto-Pixel-Format': 'uint8',
      'X-AstroPhoto-Width': '8',
      'X-AstroPhoto-Height': '8',
      'X-AstroPhoto-Channels': '1',
      'X-AstroPhoto-Original-Width': '8',
      'X-AstroPhoto-Original-Height': '8',
      'X-AstroPhoto-Independent': independent ? '1' : '0',
    }),
  }
}

function fixture(previewable = true, linearDisplay = false, automatic = false) {
  vi.useFakeTimers()
  const nodes = new Map<string, LGraphNode>()
  const graph = { getNodeById: (id: string) => nodes.get(id) }
  const definition = { inputs: ['files'], dynamicInputs: ['files'], viewers: [], controls: [] }
  const definitions = new Map<string, Definition>([['Collect', definition], ['File', { ...definition, inputs: [] }]])
  for (const id of ['1', '2', '3']) nodes.set(id, { id, type: id === '3' ? 'Collect' : 'File', graph } as unknown as LGraphNode)
  const parents: Receipt['parents'] = { 'files.file1': ['1', 1, 'file'] }
  const receipt: Receipt = { canvas_id: 1, node_id: '3', generation: 2, type: 'Collect', kind: 'preview', trial: true,
    ports: [{ id: 'folder', count: 2, sequence: true, canPreview: previewable }], parameters: {},
    parents: { ...parents, 'files.file2': ['2', 1, 'file'] } }
  remember(nodes.get('3')!, { ...receipt, generation: 1, parents })
  for (const id of ['1', '2']) remember(nodes.get(id)!, { ...receipt, generation: 1, node_id: id, type: 'File',
    parents: {}, ports: [{ id: 'file', count: 1, sequence: false }] })
  vi.stubGlobal('app', { graphToPrompt: async () => ({ output: {
    '1': { class_type: 'File', inputs: {} }, '2': { class_type: 'File', inputs: {} },
    '3': { class_type: 'Collect', inputs: { 'files.file1': ['1', 0], 'files.file2': ['2', 0] } },
  } }) })
  const fetchApi = vi.fn<(path: string, options?: RequestInit) => Promise<Response>>(async path => Response.json(path === '/prompt' ? { prompt_id: 'job' } : {
    job: { outputs: {
      '3': { astrophoto_result: [{ ...receipt, ports: [{ id: 'folder', count: 2, sequence: true, previewable }] }] },
      astrophoto_preview_target: { generation: [2] },
    } },
  }))
  const api = Object.assign(new EventTarget(), { fetchApi })
  const host = { rootGraphOrUndefined: graph, extensionManager: { workflow: {} }, api } as unknown as Host
  const read = vi.fn<ReadImage>(async () => frameBytes())
  const auto = ref(automatic)
  const session = previewSession({ host, scope: async () => 1, node: nodes.get('3')!, definitions, read, zh: ref(false),
    automatic: auto, disabled: () => false, actions: { write: vi.fn(), reset: vi.fn() } },
  { id: '0', default: 1, sources: [input, output], compareInputs: false, linearDisplay })
  session.state.sources = [input, output]
  return { session, automatic: auto, api, fetchApi, read, definitions, receipt, host, nodes }

}

it('tracks one preview job until the current image is painted and discards stale acknowledgements', async () => {
  vi.useFakeTimers()
  const previewNode = { id: '7', type: 'Single' } as unknown as LGraphNode
  const previewGraph = { getNodeById: () => previewNode }
  previewNode.graph = previewGraph as unknown as LGraphNode['graph']
  vi.stubGlobal('app', { graphToPrompt: async () => ({ output: { '7': { class_type: 'Single', inputs: {} } } }) })
  const receipt: Receipt = { canvas_id: 1, node_id: '7', generation: 2, type: 'Single', kind: 'preview', trial: true,
    ports: [{ id: 'image', count: 1, sequence: false }], parameters: {}, parents: {} }
  let isCompleted = false
  const fetchJob = vi.fn(async (route: string) => {
    if (route === '/prompt') return Response.json({ prompt_id: 'preview' })
    if (route === '/jobs/preview') return Response.json({ id: 'preview', status: 'in_progress' })
    if (route === '/history/preview') return Response.json(isCompleted ? { preview: { outputs: {
      '7': { astrophoto_result: [receipt] }, astrophoto_preview_target: { generation: [2] },
    } } } : {})
    throw new Error('Unexpected preview request')
  })
  const api = Object.assign(new EventTarget(), { fetchApi: fetchJob })
  const host = { rootGraphOrUndefined: previewGraph, extensionManager: { workflow: {} }, api } as unknown as Host
  const nextPixels = deferred<ReturnType<typeof frameBytes>>()
  const readPreviewPixels = vi.fn<ReadImage>().mockReturnValue(nextPixels.promise)
  const previewSource = { direction: 'output' as const, port: 'image', slot: 0, sequence: false, label: 'Image' }
  const activePreview = previewSession({
    host, node: previewNode, scope: async () => 1, definitions: new Map([['Single', { inputs: [], controls: [], viewers: [] }]]),
    read: readPreviewPixels, zh: ref(false), automatic: ref(false), disabled: () => false,
    actions: { write: vi.fn(), reset: vi.fn() },
  }, { id: 'result', sources: [previewSource], default: 0, compareInputs: false })
  activePreview.state.sources = [previewSource]
  activePreview.state.expanded = true
  activePreview.state.image = { channels: 1, pixelBytes: new Uint8Array(64), width: 8, height: 8, original: [8, 8],
    generation: 1, formal: false, independent: false }
  const previousPicture = activePreview.state.image
  activePreview.changed(false)
  expect(activePreview.state.previewActivity?.phase).toBe('manual')
  activePreview.actions.refresh()
  await vi.advanceTimersByTimeAsync(0)
  expect(activePreview.state.previewActivity?.phase).toBe('queued')
  activePreview.actions.inspect(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(activePreview.state.previewActivity?.phase).toBe('computing')
  isCompleted = true
  api.dispatchEvent(new CustomEvent('status', { detail: {} }))
  await vi.advanceTimersByTimeAsync(0)
  expect(activePreview.state.previewActivity?.phase).toBe('loading')
  expect(activePreview.state.image).toBe(previousPicture)
  nextPixels.resolve(frameBytes(2))
  await vi.advanceTimersByTimeAsync(0)
  activePreview.actions.confirmPreviewPaint?.(previousPicture)
  expect(activePreview.state.previewActivity?.phase).toBe('painting')
  activePreview.actions.confirmPreviewPaint?.(activePreview.state.image!)
  expect(activePreview.state.previewActivity?.phase).toBe('updated')
  await vi.advanceTimersByTimeAsync(3000)
  expect(activePreview.state.previewActivity).toBeUndefined()
  activePreview.actions.inspect(false)
  const obsoletePixels = deferred<ReturnType<typeof frameBytes>>()
  readPreviewPixels.mockReturnValue(obsoletePixels.promise)
  activePreview.actions.refresh()
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(activePreview.state.previewActivity?.phase).toBe('loading')
  activePreview.changed(false)
  readPreviewPixels.mockResolvedValue(frameBytes(4))
  activePreview.actions.refresh()
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  activePreview.actions.confirmPreviewPaint?.(activePreview.state.image!)
  obsoletePixels.resolve(frameBytes(3))
  await vi.advanceTimersByTimeAsync(0)
  expect(activePreview.state.image?.pixelBytes[0]).toBe(4)
  expect(activePreview.state.previewActivity?.phase).toBe('updated')
  activePreview.close()
  expect(vi.getTimerCount()).toBe(0)
})

it('honors the declared display mode without changing other viewers', () => {
  expect(fixture(true, true).session.state.mode).toBe('none')
  expect(fixture().session.state.mode).toBe('normal')
})

it('keeps manual refresh available when automatic calculation is off', async () => {
  const { session, fetchApi } = fixture()
  const getPreviewPrompts = () => fetchApi.mock.calls.filter(([path]) => path === '/prompt')
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  const count = getPreviewPrompts().length
  session.changed(false)
  await vi.advanceTimersByTimeAsync(NODE_PREVIEW_DEBOUNCE_MS)
  expect(getPreviewPrompts()).toHaveLength(count)
  expect(session.state.stale).toBe(true)
  session.actions.refresh()
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(getPreviewPrompts()).toHaveLength(count + 1)
  expect(session.state.image?.generation).toBe(2)
  session.close()
})

it('starts an isolated edit immediately and debounces rapid follow-ups for 50ms', async () => {
  expect(NODE_PREVIEW_DEBOUNCE_MS).toBe(50)
  const { session, fetchApi, receipt } = fixture(true, false, true)
  let prompts = 0
  const calls: string[] = []
  fetchApi.mockImplementation(async (path: string) => {
    calls.push(path)
    if (path === '/prompt') return Response.json({ prompt_id: `job${++prompts}` })
    if (path.endsWith('/cancel')) return Response.json({ cancelled: true })
    const job = path.match(/^\/history\/(job\d+)$/)?.[1]
    if (job) {
      const generation = Number(job.slice(3)) + 1
      return Response.json({ [job]: { outputs: {
        '3': { astrophoto_result: [{ ...receipt, generation }] },
        astrophoto_preview_target: { generation: [generation] },
      } } })
    }
    return Response.json({})
  })
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(0)
  expect(prompts).toBe(1)

  session.changed(false)
  await vi.advanceTimersByTimeAsync(0)
  expect(prompts).toBe(2)
  expect(calls.indexOf('/jobs/job1/cancel')).toBeGreaterThan(-1)
  expect(calls.indexOf('/jobs/job1/cancel')).toBeLessThan(calls.lastIndexOf('/prompt'))

  session.changed(false)
  await vi.advanceTimersByTimeAsync(NODE_PREVIEW_DEBOUNCE_MS - 1)
  expect(prompts).toBe(2)
  await vi.advanceTimersByTimeAsync(1)
  expect(prompts).toBe(3)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(session.state.image?.generation).toBe(4)
  session.close()
})

it('keeps a delayed trial pending until its targeted cancellation completes', async () => {
  const { session, fetchApi, receipt } = fixture(true, false, true)
  const firstPrompt = deferred<Response>()
  const cancel = deferred<Response>()
  let prompts = 0
  let submissionSignal: AbortSignal | undefined
  fetchApi.mockImplementation((path: string, options?: RequestInit) => {
    if (path === '/prompt') {
      prompts += 1
      if (prompts === 1) {
        submissionSignal = options?.signal ?? undefined
        return firstPrompt.promise
      }
      return Promise.resolve(Response.json({ prompt_id: 'job2' }))
    }
    if (path === '/jobs/job1/cancel') return cancel.promise
    if (path === '/history/job2') return Promise.resolve(Response.json({ job2: { outputs: {
      '3': { astrophoto_result: [{ ...receipt, generation: 3 }] },
      astrophoto_preview_target: { generation: [3] },
    } } }))
    return Promise.resolve(Response.json({}))
  })

  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(0)
  expect(prompts).toBe(1)
  expect(submissionSignal).toBeInstanceOf(AbortSignal)

  session.changed(false)
  await vi.advanceTimersByTimeAsync(NODE_PREVIEW_DEBOUNCE_MS)
  expect(prompts).toBe(1)
  expect(submissionSignal?.aborted).toBe(false)
  expect(fetchApi.mock.calls.some(([path]) => path === '/jobs/job1/cancel')).toBe(false)

  firstPrompt.resolve(Response.json({ prompt_id: 'job1' }))
  await vi.advanceTimersByTimeAsync(0)
  expect(fetchApi).toHaveBeenCalledWith('/jobs/job1/cancel', { method: 'POST', signal: expect.any(AbortSignal) })
  expect(prompts).toBe(1)

  cancel.resolve(Response.json({ cancelled: true }))
  await vi.advanceTimersByTimeAsync(0)
  expect(prompts).toBe(2)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(session.state.image?.generation).toBe(3)
  session.close()
})

it('wakes a waiting preview on status, queries its history, and renders without the fallback timer', async () => {
  const { session, api, fetchApi, read, receipt } = fixture()
  let completed = false
  const historyPaths: string[] = []
  fetchApi.mockImplementation(async (path: string) => {
    if (path === '/prompt') return Response.json({ prompt_id: 'preview-job' })
    if (path.startsWith('/history/')) {
      historyPaths.push(path)
      return Response.json(completed ? { 'preview-job': { outputs: {
        '3': { astrophoto_result: [{ ...receipt, generation: 7 }] },
        astrophoto_preview_target: { generation: [7] },
      } } } : {})
    }
    return Response.json({})
  })

  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(0)
  expect(session.state.image).toBeUndefined()
  const queriedBeforeStatus = historyPaths.length

  completed = true
  api.dispatchEvent(new CustomEvent('status', { detail: { exec_info: { queue_remaining: 1 } } }))
  await vi.advanceTimersByTimeAsync(0)

  expect(historyPaths.length).toBeGreaterThan(queriedBeforeStatus)
  expect(historyPaths.every(path => path === '/history/preview-job')).toBe(true)
  expect(read).toHaveBeenCalledOnce()
  expect(session.state.image?.generation).toBe(7)
  expect(session.state.status).toBe('8×8')
  expect(session.state.busy).toBe(false)
  session.close()
})

it('ignores a late status event after closing and canceling a preview', async () => {
  const { session, api, fetchApi, read, receipt } = fixture()
  let completed = false
  const calls: Array<{ path: string; options?: RequestInit }> = []
  fetchApi.mockImplementation(async (path: string, requestOptions?: RequestInit) => {
    calls.push({ path, options: requestOptions })
    if (path === '/prompt') return Response.json({ prompt_id: 'preview-job' })
    if (path === '/jobs/preview-job/cancel') return Response.json({ cancelled: true })
    if (path === '/history/preview-job') {
      return Response.json(completed ? { 'preview-job': { outputs: {
        '3': { astrophoto_result: [{ ...receipt, generation: 8 }] },
        astrophoto_preview_target: { generation: [8] },
      } } } : {})
    }
    return Response.json({})
  })

  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(0)
  session.close()
  await vi.advanceTimersByTimeAsync(0)

  expect(calls.find(({ path }) => path === '/jobs/preview-job/cancel')?.options)
    .toMatchObject({ method: 'POST' })
  const historyBeforeStatus = calls.filter(({ path }) => path === '/history/preview-job').length

  completed = true
  api.dispatchEvent(new CustomEvent('status', { detail: { exec_info: { queue_remaining: 0 } } }))
  await vi.advanceTimersByTimeAsync(0)

  expect(calls.filter(({ path }) => path === '/history/preview-job')).toHaveLength(historyBeforeStatus)
  expect(read).not.toHaveBeenCalled()
  expect(session.state.image).toBeUndefined()
  expect(session.state.busy).toBe(false)
})

it('cancels an in-flight frame read and ignores the late frame', async () => {
  const { session, read } = fixture()
  let finish!: (response: Awaited<ReturnType<ReadImage>>) => void
  let firstSignal: AbortSignal | undefined
  read.mockImplementationOnce((_source, _baseline, _mode, _linked, signal) => {
    firstSignal = signal
    return new Promise<Awaited<ReturnType<ReadImage>>>(resolve => { finish = resolve })
  })
  read.mockResolvedValueOnce(frameBytes(2))

  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(firstSignal?.aborted).toBe(false)
  expect(read.mock.calls[0][0].port).toBe('folder.0')

  session.actions.frame(1)
  await vi.advanceTimersByTimeAsync(0)
  expect(firstSignal?.aborted).toBe(true)
  expect(read.mock.calls[1][0].port).toBe('folder.1')
  expect(session.state.image?.pixelBytes[0]).toBe(2)

  finish(frameBytes(1))
  await vi.advanceTimersByTimeAsync(0)
  expect(session.state.image?.pixelBytes[0]).toBe(2)
  expect(session.state.busy).toBe(false)
  session.close()
})

it('reads a new frame when stretch changes without changing the result generation', async () => {
  const { session, fetchApi, read } = fixture()
  read.mockImplementation(async (_source, _baseline, mode) => frameBytes(mode === 'strong' ? 2 : 1))

  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  const first = session.state.image
  expect(first?.generation).toBe(2)
  expect(first?.pixelBytes[0]).toBe(1)
  expect(session.state.status).toBe('8×8')
  const prompts = fetchApi.mock.calls.filter(([path]) => path === '/prompt').length

  session.actions.display('strong', false)
  await vi.advanceTimersByTimeAsync(0)

  expect(read).toHaveBeenCalledTimes(2)
  expect(read.mock.calls[0].slice(2, 4)).toEqual(['normal', true])
  expect(read.mock.calls[1].slice(2, 4)).toEqual(['strong', false])
  expect(session.state.image).not.toBe(first)
  expect(session.state.image?.generation).toBe(2)
  expect(session.state.image?.pixelBytes[0]).toBe(2)
  expect(session.state.status).toBe('8×8')
  expect(fetchApi.mock.calls.filter(([path]) => path === '/prompt')).toHaveLength(prompts)
  session.close()
})

it('invalidates an optional reference on connection and disconnection', () => {
  const { host, nodes, definitions, receipt, session } = fixture()
  definitions.set('Collect', { inputs: ['image', 'reference'], optionalInputs: ['reference'], viewers: [], controls: [] })
  const inputs: Record<string, unknown> = { image: ['1', 0] }
  const graph = { '1': { class_type: 'File', inputs: {} }, '2': { class_type: 'File', inputs: {} },
    '3': { class_type: 'Collect', inputs } }
  const valid = () => readGraph(host, definitions, graph, 1, ['3', 0]).has('3')
  const parents: Receipt['parents'] = { image: ['1', 1, 'file'] }
  remember(nodes.get('3')!, { ...receipt, parents })
  expect(valid()).toBe(true)
  inputs.reference = ['2', 0]
  expect(valid()).toBe(false)
  remember(nodes.get('3')!, { ...receipt, parents: { ...parents, reference: ['2', 1, 'file'] } })
  expect(valid()).toBe(true)
  delete inputs.reference
  expect(valid()).toBe(false)
  session.close()
})

it('refreshes after an added dynamic connection and does not compare reordered output to an unrelated input frame', async () => {
  const { session, fetchApi, read } = fixture()
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(fetchApi).toHaveBeenCalledWith('/prompt', expect.objectContaining({ method: 'POST' }))
  expect(session.state.image?.generation).toBe(2)
  expect(session.state.status).toBe('8×8')
  const current = session.state.image
  session.actions.inspect(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(read).toHaveBeenCalledTimes(2)
  expect(session.state.image).toBe(current)
  expect(session.state.before?.pixelBytes).not.toBe(current?.pixelBytes)
  expect(read.mock.calls.every(([, baseline]) => baseline === undefined)).toBe(true)
  expect(session.state.comparison).toBe(-1)
  session.actions.inspect(false)
  expect(session.state.before).toBeUndefined()
  expect(session.state.image).toBe(current)
  session.state.frame = 1
  session.actions.select(0)
  expect(session.state.frame).toBe(0)
  session.close()
})

it('only shows the matching trial region statistics and invalidates them on edit', async () => {
  const { session, definitions, receipt } = fixture()
  definitions.get('Collect')!.controls.push({ id: 'sample_regions', kind: 'regions', default: null })
  receipt.region_report = [{ index: 0, total: 25, valid: [17, 21, 19], levels: [1, 2, 3], dispersion: [1, 1, 1],
    residual_sigma: [0.4, 0.7, 5], accepted: [true, true, false], reason: 'model_rejection' }]
  receipt.sampling_size = [8, 8]
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(session.state.image?.reports).toEqual(receipt.region_report)
  session.changed(false)
  expect(session.state.image?.reports).toBeUndefined()
  expect(session.state.stale).toBe(true)
  session.close()
})

it.each([false, true])('refreshes the input without persisting detection mode %s', async detect => {
  const { session, definitions, receipt, fetchApi } = fixture()
  definitions.set('Collect', { inputs: ['files.file1', 'files.file2'], viewers: [],
    controls: [{ id: 'regions', kind: 'regions', default: null,
      regions: { autoFilter: 'filter', grid: null, defaultSize: [32, 32], overrides: {}, indicators: [] } }] })
  session.state.sources[0] = { ...input, port: 'files.file1', sequence: false }
  session.state.selected = 0
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(session.state.image?.generation).toBe(1)
  const region = { index: 0, total: 4, valid: [3], levels: [1], dispersion: [0],
    residual_sigma: [null], accepted: [true], reason: 'accepted' }
  const source = { ...receipt, node_id: '1', type: 'File', generation: 1, parents: {},
    ports: [{ id: 'file', count: 1, sequence: false }] }
  fetchApi.mockResolvedValueOnce(Response.json({ prompt_id: 'fit' }))
    .mockResolvedValueOnce(Response.json({ fit: { outputs: {
      '1': { astrophoto_result: [source] },
      '3': { astrophoto_result: [{ ...receipt, region_report: [region], sampling_size: [8, 8] }] },
      astrophoto_preview_target: { generation: [2] },
    } } }))
  if (detect) session.actions.detectRegions!()
  else session.actions.refresh()
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  const request = fetchApi.mock.calls.find(([path]) => path === '/prompt')!
  expect(JSON.parse(String(request[1]!.body)).prompt['3'].inputs.filter).toBe(detect ? true : undefined)
  expect(session.state.image?.detected).toBe(detect)
  expect(session.state.image?.generation).toBe(1)
  expect(session.state.image?.reports).toEqual([region])
  session.changed(false)
  expect(session.state.image?.reports).toBeUndefined()
  session.close()
})

it('uses a SER result reference without requesting FITS rendering', async () => {
  const { session, read } = fixture(false)
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(PREVIEW_FALLBACK_MS)
  expect(session.state.status).toContain('SER video')
  expect(read).not.toHaveBeenCalled()
  session.close()
})
