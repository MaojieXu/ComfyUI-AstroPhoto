import { afterEach, expect, it, vi } from 'vitest'
import type { Definition } from '@/contracts/nodeEditor'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Host } from '../types'
import type { Receipt } from '../nodeRender'
import { remember } from '../nodePreviewSession'
import { nodePreviewBridge } from './preview'

afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals() })

it('asks the host to refresh even when the frontend still holds a reclaimed receipt', async () => {
  vi.useFakeTimers()
  const node = { id: '1', type: 'Batch' } as LGraphNode
  const graph = { getNodeById: (id: string) => id === node.id ? node : undefined }
  const receipt: Receipt = {
    canvas_id: 2, node_id: '1', generation: 3, kind: 'preview', trial: true, type: 'Batch',
    ports: [{ id: 'result', count: 3, sequence: true }], parameters: {}, parents: {},
  }
  remember(node, receipt)
  const next = { ...receipt, generation: 4 }
  const fetchApi = vi.fn(async (path: string) => Response.json(path === '/prompt' ? { prompt_id: 'trial' } : {
    trial: { outputs: { '1': { astrophoto_result: [next] }, astrophoto_preview_target: { generation: [4] } } },
  }))
  const api = Object.assign(new EventTarget(), { fetchApi })
  const host = {
    api, rootGraphOrUndefined: graph, extensionManager: { workflow: {} },
  } as unknown as Host
  vi.stubGlobal('window', { app: { graphToPrompt: async () => ({ output: { '1': { class_type: 'Batch', inputs: {} } } }) } })
  const definition: Definition = {
    controls: [], inputs: [], viewers: [{ id: '0', default: 0,
      sources: [{ direction: 'output', port: 'result', slot: 0, sequence: true }] }],
  }
  const display = vi.fn()
  const run = nodePreviewBridge(host, new Map([['Batch', definition]]), async () => 2, display)
  const target = { node_id: 1, port: 'result', frame: 2 }
  expect(await run('get_preview', target)).toMatchObject({
    data: { sources: [{ generation: 3, port: 'result.2' }] },
  })
  const previewRequest = await run('refresh_preview', target)
  expect(previewRequest).toMatchObject({ data: { status: 'running', request_id: 1 } })
  expect(await run('refresh_preview', target)).toMatchObject({ data: { status: 'running' } })
  await expect(run('get_preview', target)).rejects.toThrow('PREVIEW_RUNNING')
  await expect(run('get_preview', { ...target, request_id: 999 })).rejects.toThrow('PREVIEW_STALE')
  expect(fetchApi).toHaveBeenCalledExactlyOnceWith('/prompt', expect.objectContaining({ method: 'POST' }))
  api.dispatchEvent(new CustomEvent('status', { detail: { exec_info: { queue_remaining: 1 } } }))
  await vi.advanceTimersByTimeAsync(0)
  expect(fetchApi).toHaveBeenLastCalledWith('/history/trial', expect.anything())
  expect(display).toHaveBeenCalledWith('1')
  await expect(run('crop_preview', { ...target, expected_generation: 3 })).rejects.toThrow('PREVIEW_STALE')
  expect(await run('crop_preview', { ...target, expected_generation: 4 })).toMatchObject({
    data: { sources: [{ generation: 4, port: 'result.2' }] },
  })
  expect(await run('get_preview', { ...target, request_id: 1 })).toMatchObject({
    data: { sources: [{ generation: 4, port: 'result.2' }] },
  })
  fetchApi.mockRejectedValueOnce(new Error('offline'))
  expect(await run('refresh_preview', target)).toMatchObject({ data: { status: 'running' } })
  await vi.advanceTimersByTimeAsync(0)
  await expect(run('get_preview', target)).rejects.toThrow('PREVIEW_FAILED')
  remember(node, { ...receipt, generation: 5 })
  expect(await run('get_preview', target)).toMatchObject({ data: { sources: [{ generation: 5 }] } })
})
