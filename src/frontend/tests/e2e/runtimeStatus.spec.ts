import { describe, expect, it } from 'vitest'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { comfyTransport } from '@/host/comfyApi'

function targetFrom(env: NodeJS.ProcessEnv) {
  const origin = env.ASTROPHOTO_E2E_ORIGIN
  const runtimeId = env.ASTROPHOTO_E2E_RUNTIME_ID
  const instanceId = env.ASTROPHOTO_E2E_INSTANCE_ID
  const status = env.ASTROPHOTO_E2E_STATUS
  const port = Number(origin?.match(/^http:\/\/127\.0\.0\.1:([1-9]\d{0,4})$/)?.[1])
  if (!origin || !Number.isInteger(port) || port > 65535 || [8188, 8189, 8765, 8766, 18289].includes(port))
    throw new Error('ASTROPHOTO_E2E_ORIGIN must specify a dedicated loopback HTTP origin')
  if (!runtimeId?.trim() || !instanceId?.trim())
    throw new Error('Independent runtime and instance IDs are required')
  if (status !== 'ready' && status !== 'degraded')
    throw new Error('ASTROPHOTO_E2E_STATUS must explicitly specify ready or degraded')
  return { origin, runtimeId, instanceId, status }
}

describe('offline target validation', () => {
  const valid = {
    ASTROPHOTO_E2E_ORIGIN: 'http://127.0.0.1:19001',
    ASTROPHOTO_E2E_RUNTIME_ID: 'runtime-a',
    ASTROPHOTO_E2E_INSTANCE_ID: 'library-a',
    ASTROPHOTO_E2E_STATUS: 'ready',
  }

  it('requires every handoff parameter before starting a request', () => {
    expect(targetFrom(valid).origin).toBe(valid.ASTROPHOTO_E2E_ORIGIN)
    for (const key of Object.keys(valid))
      expect(() => targetFrom({ ...valid, [key]: undefined })).toThrow()
  })

  it.each([
    'http://127.0.0.1:8188', 'http://127.0.0.1:8189', 'http://127.0.0.1:8765',
    'http://127.0.0.1:8766', 'http://127.0.0.1:18289', 'http://127.0.0.1:65536',
    'http://localhost:19001', 'http://127.0.0.1:19001/path', 'http://127.0.0.1:19001@other',
  ])('rejects unsafe target %s', origin => {
    expect(() => targetFrom({ ...valid, ASTROPHOTO_E2E_ORIGIN: origin })).toThrow(/ORIGIN/)
  })
})

it('reads the isolated ComfyUI status through the new frontend client', async () => {
  const expected = targetFrom(process.env)
  const calls: Request[] = []
  const owner = useRuntimeStatus(comfyTransport({
    async fetchApi(route, init) {
      // Mirror ComfyUI's API prefix without loading its browser application.
      if (route !== '/astrophoto/v1/status' || init?.method !== 'GET' || calls.length)
        throw new Error('Unexpected host request')
      const request = new Request(expected.origin + '/api' + route, init)
      calls.push(request)
      const response = await fetch(request)
      expect(response.status).toBe(200)
      return response
    },
  }))
  try {
    const snapshot = await owner.refresh()
    expect(calls).toHaveLength(1)
    const [request] = calls
    expect(request.url).toBe(expected.origin + '/api/astrophoto/v1/status')
    expect(request.body).toBeNull()
    expect(request.redirect).toBe('error')
    expect(request.cache).toBe('no-store')
    expect(request.headers.get('X-AstroPhoto-Local')).toBe('1')
    expect(request.headers.has('X-AstroPhoto-Runtime-ID')).toBe(false)
    expect(request.headers.has('X-AstroPhoto-Instance-ID')).toBe(false)
    expect(snapshot.status).toBe(expected.status)
    expect(snapshot.runtime_id).toBe(expected.runtimeId)
    expect(snapshot.storage).toMatchObject({ status: 'ready', instance_id: expected.instanceId })
    expect(snapshot.mcp.status).toBe('stopped')
    expect(snapshot.capabilities).toStrictEqual({})
    expect(owner.state.value).toEqual({ phase: 'ready', snapshot })
    expect(owner.storageTarget()).toEqual({
      scope: 'storage', runtimeId: expected.runtimeId, instanceId: expected.instanceId,
    })
  } finally {
    owner.dispose()
  }
})
