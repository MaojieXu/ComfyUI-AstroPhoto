import { afterEach, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Definition, NamedSource } from '@/contracts/nodeEditor'
import { previewSession, remember } from './nodePreviewSession'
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
  const fetchApi = vi.fn(async (path: string) => Response.json(path === '/prompt' ? { prompt_id: 'job' } : {
    job: { outputs: { '3': { astrophoto_result: [receipt] }, astrophoto_preview_target: { generation: [2] } } },
  }))
  const host = { rootGraphOrUndefined: graph, extensionManager: { workflow: {} }, api: { fetchApi } } as unknown as Host
  const read = vi.fn<ReadImage>(async () => ({
    blob: new Blob(['pixels'], { type: 'image/png' }),
    headers: new Headers({ 'X-AstroPhoto-Width': '4', 'X-AstroPhoto-Height': '4',
      'X-AstroPhoto-Original-Width': '8', 'X-AstroPhoto-Original-Height': '8' }),
  }))
  const session = previewSession({ host, scope: async () => 1, node: nodes.get('3')!, definitions, read, zh: ref(false),
    automatic: ref(false), disabled: () => false, actions: { auto: vi.fn(), write: vi.fn(), reset: vi.fn() } },
  { id: '0', default: 1, sources: [input, output], compareInputs: false })
  session.state.sources = [input, output]
  return { session, fetchApi, read }
}

it('refreshes after an added dynamic connection and does not compare reordered output to an unrelated input frame', async () => {
  const { session, fetchApi, read } = fixture()
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(200)
  expect(fetchApi).toHaveBeenCalledWith('/prompt', expect.objectContaining({ method: 'POST' }))
  expect(session.state.image?.generation).toBe(2)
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

it('uses a SER result reference without requesting FITS rendering', async () => {
  const { session, read } = fixture(false)
  session.actions.expand(true)
  await vi.advanceTimersByTimeAsync(200)
  expect(session.state.status).toContain('SER video')
  expect(read).not.toHaveBeenCalled()
  session.close()
})
