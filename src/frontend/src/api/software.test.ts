import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  available, detectSoftware, loadSoftware, managedNodeTypes, parseSoftware, parseSoftwareChanged, pickSoftwareProgram,
  saveSoftwareProgram, software, validateSoftware,
} from './software'
import { createApiClient } from './client'
import type { Transport } from './types'

const createLabel = (en: string, zh = en) => ({ en, zh })
const runtime = { scope: 'runtime' as const, runtimeId: 'runtime-1' }
const storage = { scope: 'storage' as const, runtimeId: 'runtime-1', instanceId: 'storage-1' }
const path = 'C:\\Program Files\\Siril\\bin\\siril-cli.exe'

function external(overrides: Record<string, unknown> = {}) {
  return {
    status: 'ready', version: '1.4.2', path, source: 'manual',
    download_url: 'https://siril.org/download/', ...overrides,
  }
}

function item(overrides: Record<string, unknown> = {}) {
  return {
    id: 'siril', enabled: true, available: true, name: createLabel('Siril'), description: createLabel('Astronomy processing'),
    external: external(), node_ids: ['SirilAutoStretch', 'SirilAutoStretchBatch'],
    groups: [{ name: createLabel('Stretch'), count: 1, titles: [createLabel('Auto Stretch'), createLabel('Batch Auto Stretch')] }],
    ...overrides,
  }
}

function catalog(revision = 0, bundle = item()) {
  return { revision, items: [bundle] }
}

function owner(transport: Transport) {
  return {
    softwareClient: createApiClient(transport, { check: () => undefined, rejected: () => undefined }),
    getRuntimeTarget: () => runtime,
    getStorageTarget: () => storage,
  }
}

afterEach(() => {
  software.value = undefined
  managedNodeTypes.clear()
  vi.useRealTimers()
})

describe('software contract', () => {
  it('parses external state, titles, and effective availability', () => {
    const parsed = parseSoftware({ revision: 3, items: [
      item(),
      item({
        id: 'builtin', enabled: false, available: false, external: null,
        node_ids: ['Builtin'], groups: [{ name: createLabel('Tools'), count: 1, titles: [createLabel('Builtin')] }],
      }),
    ] })
    expect(parsed.packages[0]).toMatchObject({
      id: 'siril', enabled: true, available: true,
      external: { programStatus: 'ready', version: '1.4.2', path, pathSource: 'manual', downloadUrl: 'https://siril.org/download/' },
      count: 1,
    })
    expect(parsed.packages[0].groups[0].titles).toEqual([createLabel('Auto Stretch'), createLabel('Batch Auto Stretch')])
    expect(parsed.packages[1]).toMatchObject({ external: null, available: false, count: 1 })
  })

  it.each([
    ['missing availability', item({ available: undefined })],
    ['invalid external status', item({ external: external({ status: 'unknown' }) })],
    ['missing group titles', item({ groups: [{ name: createLabel('Tools'), count: 1 }] })],
    ['invalid path type', item({ external: external({ path: 7 }) })],
  ])('rejects %s', (_, rawItem) => {
    expect(() => parseSoftware(catalog(0, rawItem))).toThrow()
  })

  it('parses software change notifications', () => {
    expect(parseSoftwareChanged({ runtime_id: 'runtime-1', program_changed: true }))
      .toEqual({ runtimeId: 'runtime-1', programChanged: true })
    expect(() => parseSoftwareChanged({ runtime_id: ' ', program_changed: true })).toThrow()
    expect(() => parseSoftwareChanged({ runtime_id: 'runtime-1', program_changed: null })).toThrow()
  })

  it('filters managed nodes by available rather than the configuration switch', () => {
    managedNodeTypes.add('A')
    expect(available('A')).toBe(false)
    expect(available('Native')).toBe(true)
    software.value = parseSoftware({ revision: 1, items: [
      item({ id: 'hidden', enabled: true, available: false, external: null, node_ids: ['A'], groups: [] }),
      item({ id: 'enabled', enabled: false, available: true, external: null, node_ids: ['B'], groups: [] }),
    ] })
    expect(available('A')).toBe(false)
    expect(available('B')).toBe(true)
    expect(available('Native')).toBe(true)
  })
})

describe('software requests', () => {
  it('requires the exact runtime edits on readback after a lost program receipt', async () => {
    const idleSetting = {
      id: 'idle_seconds', title: createLabel('Idle'), description: createLabel('Wait time'), control: 'select',
      choices: [30, 60], unit: 'seconds', min: null, max: null, default: 60, value: 60, advanced: false,
    }
    software.value = parseSoftware(catalog(0, item({ settings: [idleSetting] })))
    const current = owner(async route => {
      if (route.endsWith('/program')) throw new Error('connection lost')
      return Response.json(catalog(1, item({ settings: [idleSetting] })))
    })
    const requestedSettings = { idle_seconds: 30 }
    await expect(saveSoftwareProgram(current, 'siril', undefined, 0, undefined, requestedSettings))
      .rejects.toMatchObject({ code: 'WRITE_UNCONFIRMED' })
    idleSetting.value = 30
    await expect(saveSoftwareProgram(current, 'siril', undefined, 0, undefined, requestedSettings))
      .resolves.toMatchObject({ revision: 1 })
  })

  it('loads, detects, validates, saves, and picks through the agreed targets', async () => {
    const calls: { route: string; method: string; body?: unknown; headers: Headers }[] = []
    const sendSoftwareRequest: Transport = async (route, init) => {
      const body = typeof init.body === 'string' ? JSON.parse(init.body) as unknown : undefined
      const headers = new Headers(init.headers)
      calls.push({ route, method: init.method ?? 'GET', body, headers })
      if (route === '/astrophoto/v1/software') return Response.json(catalog())
      if (route.endsWith('/detect')) return Response.json(external({ source: 'automatic' }))
      if (route.endsWith('/validate')) return Response.json(external({ path: (body as { path: string }).path }))
      if (route.endsWith('/program')) {
        return Response.json(catalog(1, item({ external: external({ path: (body as { path: string }).path }) })))
      }
      if (route === '/astrophoto/v1/nodes/pick-source')
        return Response.json({ status: 'selected', path: 'D:\\Astro\\siril-cli.exe' })
      return new Response(null, { status: 404 })
    }
    const current = owner(sendSoftwareRequest)

    await loadSoftware(current)
    expect(software.value?.revision).toBe(0)
    expect((await detectSoftware(current, 'siril')).pathSource).toBe('automatic')
    expect((await validateSoftware(current, 'siril', path)).path).toBe(path)
    expect((await saveSoftwareProgram(current, 'siril', path, 0)).revision).toBe(1)
    expect(await pickSoftwareProgram(current, 'zh')).toBe('D:\\Astro\\siril-cli.exe')
    expect(software.value?.revision).toBe(1)

    expect(calls.map(({ method, route }) => method + ' ' + route)).toEqual([
      'GET /astrophoto/v1/software',
      'POST /astrophoto/v1/software/siril/detect',
      'POST /astrophoto/v1/software/siril/validate',
      'PUT /astrophoto/v1/software/siril/program',
      'POST /astrophoto/v1/nodes/pick-source',
    ])
    expect(calls[1].body).toEqual({})
    expect(calls[2].body).toEqual({ path })
    expect(calls[3].body).toEqual({ path, expected_revision: 0 })
    expect(calls[4].body).toEqual({ language: 'zh', kind: 'program' })
    for (const call of calls.slice(0, 4)) {
      expect(call.headers.get('X-AstroPhoto-Runtime-ID')).toBe('runtime-1')
      expect(call.headers.has('X-AstroPhoto-Instance-ID')).toBe(false)
    }
    expect(calls[4].headers.get('X-AstroPhoto-Instance-ID')).toBe('storage-1')
  })

  it('keeps the typed path on picker cancellation and reports an unavailable picker', async () => {
    const cancel = owner(async () => Response.json({ status: 'cancelled', path: null }))
    expect(await pickSoftwareProgram(cancel, 'en')).toBeUndefined()
    const unavailable = owner(async () => Response.json({ status: 'unavailable', path: null }))
    await expect(pickSoftwareProgram(unavailable, 'en')).rejects.toThrow('Picker unavailable')
  })

  it('waits past the default request deadline and reconciles a timed-out save', async () => {
    vi.useFakeTimers()
    const newPath = 'D:\\Astro\\siril-cli.exe'
    let loads = 0
    const sendDelayedRequest: Transport = (route, init) => {
      if (route.endsWith('/program')) return new Promise<Response>((_, reject) => {
        const abort = () => reject(new DOMException('Aborted', 'AbortError'))
        if (init.signal?.aborted) abort()
        else init.signal?.addEventListener('abort', abort, { once: true })
      })
      if (route === '/astrophoto/v1/software') {
        loads++
        return Promise.resolve(Response.json(loads === 1
          ? catalog()
          : catalog(1, item({ external: external({ path: newPath }) }))))
      }
      return Promise.resolve(new Response(null, { status: 404 }))
    }
    const current = owner(sendDelayedRequest)
    await loadSoftware(current)
    const saving = saveSoftwareProgram(current, 'siril', newPath, 0)
    let settled = false
    void saving.then(() => { settled = true }, () => { settled = true })
    await vi.advanceTimersByTimeAsync(10_000)
    expect(settled).toBe(false)
    await vi.advanceTimersByTimeAsync(120_000)
    await expect(saving).resolves.toMatchObject({ revision: 1 })
    expect(software.value?.revision).toBe(1)
    expect(software.value?.packages[0].external?.path).toBe(newPath)
    expect(loads).toBe(2)
  })

  it('reports an unconfirmed write when readback fails', async () => {
    let loads = 0
    const sendOfflineRequest: Transport = async route => {
      if (route.endsWith('/program')) throw new Error('connection lost')
      if (route === '/astrophoto/v1/software') {
        loads++
        if (loads === 1) return Response.json(catalog())
        throw new Error('offline')
      }
      return new Response(null, { status: 404 })
    }
    const current = owner(sendOfflineRequest)
    await loadSoftware(current)
    await expect(saveSoftwareProgram(current, 'siril', path, 0))
      .rejects.toMatchObject({ kind: 'network', code: 'WRITE_UNCONFIRMED' })
    expect(software.value?.revision).toBe(0)
  })

  it('does not treat a repeated matching catalog as proof of a save', async () => {
    let loads = 0
    const sendRepeatedCatalog: Transport = async route => {
      if (route.endsWith('/program')) throw new Error('connection lost')
      if (route === '/astrophoto/v1/software') {
        loads++
        return Response.json(catalog(loads === 1 ? 0 : 1))
      }
      return new Response(null, { status: 404 })
    }
    const current = owner(sendRepeatedCatalog)
    await loadSoftware(current)
    await expect(saveSoftwareProgram(current, 'siril', path, 0))
      .rejects.toMatchObject({ code: 'WRITE_UNCONFIRMED' })
    expect(software.value?.revision).toBe(0)
  })

  it('accepts revalidation of the same path without a preference revision bump', async () => {
    const current = owner(async () => Response.json(catalog(1)))
    software.value = parseSoftware(catalog(1, item({ external: external({ status: 'invalid', version: null }) })))
    const result = await saveSoftwareProgram(current, 'siril', path, 1)
    expect(result.packages[0].external?.programStatus).toBe('ready')
    expect(software.value).toBe(result)
  })

  it('rejects a save response superseded by a same-revision catalog refresh', async () => {
    const refreshed = catalog(1, item({ external: external({ version: '1.5.0' }) }))
    const sendSupersededResponse: Transport = async (route) => {
      if (route.endsWith('/program')) {
        software.value = parseSoftware(refreshed)
        return Response.json(catalog(1, item({ external: external({ version: '1.4.2' }) })))
      }
      return new Response(null, { status: 404 })
    }
    const current = owner(sendSupersededResponse)
    software.value = parseSoftware(catalog())
    await expect(saveSoftwareProgram(current, 'siril', path, 0))
      .rejects.toMatchObject({ kind: 'http', status: 409, code: 'REVISION_CONFLICT' })
    expect(software.value?.packages[0].external?.version).toBe('1.5.0')
  })
})
