import { afterEach, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Definition, NamedSource } from '@/contracts/nodeEditor'
import { previewSession, readGraph, remember } from './nodePreviewSession'
import type { Host } from './types'
import type { ReadImage, Receipt } from './nodeRender'

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

const input: NamedSource = { direction: 'input', port: 'files', slot: 0, sequence: true, label: 'Input' }
const output: NamedSource = { direction: 'output', port: 'folder', slot: 0, sequence: true, label: 'Output' }

function fixture(previewable = true) {
  vi.useFakeTimers()
  const nodes = new Map<string, LGraphNode>()
  const graph = { getNodeById: (id: string) => nodes.get(id) }
  const definition = { inputs: ['files'], dynamicInputs: ['files'], viewers: [], controls: [] }
  const definitions = new Map<string, Definition>([['Collect', definition], ['File', { ...definition, inputs: [] }]])
  for (const id of ['1', '2', '3']) nodes.set(id, { id, type: id === '3' ? 'Collect' : 'File', graph } as unknown as LGraphNode)
  const parents: Receipt['parents'] = { 'files.file1': ['1', 1, 'file'] }
  const receipt: Receipt = { canvas_id: 1, node_id: '3', generation: 2, type: 'Collect', kind: 'preview', trial: true,
    ports: [{ id: 'folder', count: 2, sequence: true, previewable }], parameters: {},
    parents: { ...parents, 'files.file2': ['2', 1, 'file'] } }
  remember(nodes.get('3')!, { ...receipt, generation: 1, parents })
  for (const id of ['1', '2']) remember(nodes.get(id)!, { ...receipt, generation: 1, node_id: id, type: 'File',
    parents: {}, ports: [{ id: 'file', count: 1, sequence: false }] })
  vi.stubGlobal('app', { graphToPrompt: async () => ({ output: {
    '1': { class_type: 'File', inputs: {} }, '2': { class_type: 'File', inputs: {} },
    '3': { class_type: 'Collect', inputs: { 'files.file1': ['1', 0], 'files.file2': ['2', 0] } },
  } }) })
  const fetchApi = vi.fn(async (path: string, _options?: RequestInit) => Response.json(path === '/prompt' ? { prompt_id: 'job' } : {
    job: { outputs: { '3': { astrophoto_result: [receipt] }, astrophoto_preview_target: { generation: [2] } } },
  }))
  const host = { rootGraphOrUndefined: graph, extensionManager: { workflow: {} }, api: { fetchApi } } as unknown as Host
  const read = vi.fn<ReadImage>(async () => ({
    blob: new Blob(['pixels'], { type: 'image/png' }),
    headers: new Headers({ 'X-AstroPhoto-Width': '4', 'X-AstroPhoto-Height': '4',
      'X-AstroPhoto-Original-Width': '8', 'X-AstroPhoto-Original-Height': '8' }),
  }))
  const session = previewSession({ host, scope: async () => 1, node: nodes.get('3')!, definitions, read, zh: ref(false),
    automatic: ref(false), disabled: () => false, actions: { write: vi.fn(), reset: vi.fn() } },
  { id: '0', default: 1, sources: [input, output], compareInputs: false })
  session.state.sources = [input, output]
  return { session, fetchApi, read, definitions, receipt, host, nodes }

}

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
  await vi.advanceTimersByTimeAsync(200)
  expect(fetchApi).toHaveBeenCalledWith('/prompt', expect.objectContaining({ method: 'POST' }))
  expect(session.state.image?.generation).toBe(2)
  expect(session.state.status).toBe('4×4')
  session.actions.inspect(true)
  await vi.advanceTimersByTimeAsync(200)
  expect(read).toHaveBeenCalledTimes(3)
  expect(read.mock.calls.every(([, baseline]) => baseline === undefined)).toBe(true)
  expect(session.state.comparison).toBe(-1)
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
  await vi.advanceTimersByTimeAsync(200)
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
  await vi.advanceTimersByTimeAsync(200)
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
  await vi.advanceTimersByTimeAsync(200)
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
  await vi.advanceTimersByTimeAsync(200)
  expect(session.state.status).toContain('SER video')
  expect(read).not.toHaveBeenCalled()
  session.close()
})
