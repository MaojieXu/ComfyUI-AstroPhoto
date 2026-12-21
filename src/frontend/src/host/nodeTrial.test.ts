import type { Definition } from '@/contracts/nodeEditor'
import { describe, expect, it, vi } from 'vitest'
import { nodeDefinition } from './widgets/bindings'
import { readImportTask, readReceipt, reference } from './nodeRender'
import { runTrial, trialPrompt } from './nodeTrial'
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
    await expect(runTrial({ fetchApi } as unknown as Host['api'], make(), new AbortController().signal))
      .rejects.toThrow('PREVIEW_FAILED')
    expect(fetchApi.mock.calls[1][0]).toBe('/history/job')
  })

  it('stops on a removed queue item but accepts a slow retry', async () => {
    vi.useFakeTimers()
    try {
      const fetchApi = vi.fn(async (path: string) => {
        if (path === '/prompt') return Response.json({ prompt_id: 'job' })
        if (path === '/jobs/job') return new Response(null, { status: 404 })
        return Response.json({})
      })
      const api = { fetchApi } as unknown as Host['api']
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
  const data = await runTrial({ fetchApi } as unknown as Host['api'], make(), new AbortController().signal)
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
