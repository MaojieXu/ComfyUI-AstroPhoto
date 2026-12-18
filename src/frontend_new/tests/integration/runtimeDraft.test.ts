import { computed } from 'vue'
import { expect, it, vi } from 'vitest'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { deferred, readyStatus, RuntimeEventApi } from '../support/runtimeFixtures'

const path = '/test/probe'
const initial = { value: 'before', row_version: 1 }

async function setup() {
  const api = new RuntimeEventApi()
  const libraries = { A: { ...initial }, B: { ...initial } }
  let library: keyof typeof libraries = 'A'
  let runtime = 'one'
  const requests: RequestInit[] = []
  const read = vi.fn(async () => Response.json(libraries[library]))
  const patch = vi.fn(async (value: string) => {
    libraries[library] = { value, row_version: 2 }
    return Response.json(libraries[library])
  })
  const owner = useRuntimeStatus(async (route, init) => {
    if (route.endsWith('/status')) return Response.json({
      ...readyStatus(), runtime_id: runtime, storage: { status: 'ready', instance_id: library },
    })
    requests.push(init)
    if (init.method === 'GET') return read()
    return patch(JSON.parse(String(init.body)).value)
  }, ['GET ' + path, 'PATCH ' + path])
  const sync = useRuntimeSync(api, owner)
  await owner.refresh()
  const detail = sync.observe('equipment', (target, signal) =>
    owner.client.json(path, { signal, target, parse: value => value as typeof initial }),
  { instanceId: 'A' })
  const ready = () => vi.waitFor(() => expect(detail.state.value.phase).toBe('ready'))
  detail.setVisible(true)
  await ready()

  const draft = { value: 'after' }
  const revision = computed(() => {
    const result = detail.state.value
    if (result.phase !== 'ready') return
    return { id: 'probe', version: result.data.row_version, target: owner.storageTarget() }
  })
  const guard = useDraftGuard<typeof draft>(
    { id: 'probe', version: 1, target: owner.storageTarget() },
    () => revision.value,
  )
  const save = () => guard.submit(draft, ({ target, version }, submitted) =>
    owner.client.json(path, { target, method: 'PATCH', body: { ...submitted, expected_version: version } }))
  const compare = () => guard.compareReadback(submitted =>
    detail.state.value.phase === 'ready' && detail.state.value.data.value === submitted.value)
  async function reconnect(next: keyof typeof libraries, nextRuntime: string) {
    api.dispatchEvent(new Event('reconnecting'))
    library = next
    runtime = nextRuntime
    api.dispatchEvent(new Event('reconnected'))
    await vi.waitFor(() => expect(owner.state.value.phase).toBe('ready'))
    if (next === 'A') await ready()
  }
  return { sync, guard, save, compare, draft, reconnect, patch, read, requests, detail, ready, libraries, api }
}

it.each(['one', 'restart'])('requires a fresh decision after same-library reconnect to %s', async runtime => {
  const { guard, reconnect, save, patch, requests, sync } = await setup()
  const answer = deferred<boolean>()
  const leaving = guard.canLeave(true, () => answer.promise)
  await reconnect('A', runtime)
  answer.resolve(true)
  expect(await leaving).toBe(false)
  expect(await save()).toBe(false)
  expect(patch).not.toHaveBeenCalled()
  expect(guard.resume()).toBe(true)
  expect(await save()).toBe(true)
  const write = requests.find(request => request.method === 'PATCH')
  const headers = new Headers(write?.headers)
  expect(headers.get('X-AstroPhoto-Runtime-ID')).toBe(runtime)
  expect(headers.get('X-AstroPhoto-Instance-ID')).toBe('A')
  expect(JSON.parse(String(write?.body))).toEqual({ value: 'after', expected_version: 1 })
  expect(patch).toHaveBeenCalledOnce()
  sync.dispose()
})

it('isolates identical records across libraries and requires explicit restoration on return', async () => {
  const { draft, guard, save, reconnect, requests, libraries, sync } = await setup()
  await reconnect('B', 'two')
  expect(guard.resume()).toBe(false)
  expect(await save()).toBe(false)
  expect(requests).toHaveLength(1)
  expect(libraries).toEqual({ A: initial, B: initial })
  await reconnect('A', 'three')
  expect(await save()).toBe(false)
  expect(draft.value).toBe('after')
  expect(libraries).toEqual({ A: initial, B: initial })
  expect(guard.resume()).toBe(true)
  expect(await save()).toBe(true)
  expect(libraries).toEqual({ A: { value: 'after', row_version: 2 }, B: initial })
  sync.dispose()
})

it('does not adopt an external version or overwrite local edits after reactivation', async () => {
  const { guard, save, draft, detail, libraries, ready, api, patch, sync } = await setup()
  detail.setVisible(false)
  libraries.A = { value: 'external', row_version: 2 }
  api.change({ runtime_id: 'one', instance_id: 'A', scope: 'equipment' })
  detail.setVisible(true)
  expect(await save()).toBe(false)
  await ready()
  expect(guard.resume()).toBe(false)
  expect(await save()).toBe(false)
  expect(patch).not.toHaveBeenCalled()
  expect(draft.value).toBe('after')
  sync.dispose()
})

it.each(['{"error":{"code":"WRITE_UNCONFIRMED"}}', '{"error":', '{}', '{"error":{"code":"UNRECOGNIZED"}}'])(
  'requires verification after an uncertain 409: %s', async body => {
    const { guard, save, draft, patch, sync } = await setup()
    try {
      patch.mockResolvedValueOnce(new Response(body, { status: 409 }))
      expect(await save()).toBe(false)
      expect(guard.receipt.value).toMatchObject({ kind: 'unknown', submitted: draft })
      expect(await save()).toBe(false)
      expect(patch).toHaveBeenCalledOnce()
    } finally {
      sync.dispose()
    }
  },
)

it.each([true, false])('does not replay a lost receipt (committed: %s)', async committed => {
  const { guard, save, compare, ready, draft, reconnect, libraries, patch, read, detail, sync } = await setup()
  patch.mockImplementationOnce(async value => {
    if (committed) libraries.A = { value, row_version: 2 }
    throw new Error('lost response')
  })
  expect(await save()).toBe(false)
  expect(guard.receipt.value.kind).toBe('unknown')
  expect(compare()).toBe('unverified')
  expect(guard.resume()).toBe(false)
  read.mockRejectedValueOnce(new Error('read failed'))
  detail.refresh()
  await vi.waitFor(() => expect(detail.state.value.phase).toBe('failed'))
  expect(compare()).toBe('unverified')
  expect(draft.value).toBe('after')
  await reconnect('B', 'two')
  expect(compare()).toBe('unverified')
  await reconnect('A', 'three')
  await ready()
  expect(compare()).toBe(committed ? 'matches' : 'different')
  expect(guard.receipt.value.kind).toBe('unknown')
  expect(await save()).toBe(false)
  expect(patch).toHaveBeenCalledOnce()
  expect(libraries).toEqual({ A: committed ? { value: 'after', row_version: 2 } : initial, B: initial })
  sync.dispose()
})

it('never attributes a coincidental matching value to a write invalidated in flight', async () => {
  const { save, compare, guard, patch, libraries, reconnect, sync } = await setup()
  const late = deferred<Response>()
  patch.mockReturnValueOnce(late.promise)
  const pending = save()
  expect(patch).toHaveBeenCalledOnce()
  await reconnect('B', 'two')
  late.resolve(Response.json({ value: 'after', row_version: 2 }))
  expect(await pending).toBe(false)
  expect(compare()).toBe('unverified')
  libraries.A = { value: 'after', row_version: 2 }
  await reconnect('A', 'three')
  expect(compare()).toBe('matches')
  expect(guard.receipt.value.kind).toBe('unknown')
  expect(await save()).toBe(false)
  expect(patch).toHaveBeenCalledOnce()
  expect(libraries.B).toEqual(initial)
  sync.dispose()
})
