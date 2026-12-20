import { describe, expect, it, vi } from 'vitest'
import { runTrial, trialPrompt } from './nodeTrial'
import type { Host } from './types'

const graph = {
  '1': { class_type: 'Source', inputs: { level: 3 } },
  '2': { class_type: 'Multiply', inputs: { image: ['1', 0], factor: 2 } },
  '3': { class_type: 'Import', inputs: { image: ['2', 0] } },
}
const make = () => trialPrompt(graph, '2', 0, 7, new Set(['Source', 'Multiply']))

describe('SDK trial submission', () => {
  it('targets only a temporary output and never mutates the formal graph', () => {
    const { prompt, partial_execution_targets: [target] } = make()
    expect(Object.keys(prompt)).toEqual(['1', '2', target])
    expect(prompt[target].inputs.image).toEqual(['2', 0])
    expect(prompt['1'].inputs).toEqual({ level: 3, astrophoto_preview: true, astrophoto_canvas_id: 7 })
    expect(graph['1'].inputs).toEqual({ level: 3 })
    expect(() => trialPrompt(graph, '3', 0, 7, new Set(['Source', 'Multiply']))).toThrow('UNSUPPORTED')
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
        const result = { png: ['AA=='], size: ['16×16'], generation: [5], kind: ['preview'] }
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
