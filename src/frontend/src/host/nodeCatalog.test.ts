import { expect, it, vi } from 'vitest'
import { catalogSource, nodeCatalog } from './nodeCatalog'
import type { Transport } from '@/api/types'

const entry = 'https://host/extensions/pack/main.js'

it.each(['caller', 'timeout'])('forwards %s cancellation to the host transport', async source => {
  const caller = new AbortController()
  const timer = new AbortController()
  const timeout = vi.spyOn(AbortSignal, 'timeout').mockReturnValue(timer.signal)
  try {
    const transport = vi.fn<Transport>(async (_, init) => {
      const signal = init.signal!
      return new Promise<Response>((_, reject) => signal.addEventListener('abort', () => reject(signal.reason)))
    })
    const pending = nodeCatalog(transport, entry)(caller.signal)
    expect(timeout).toHaveBeenCalledWith(15000)
    const controller = source === 'caller' ? caller : timer
    controller.abort()
    await expect(pending).rejects.toBe(controller.signal.reason)
  } finally {
    timeout.mockRestore()
  }
})

it('loads a fresh catalog on explicit retry after a failed read', async () => {
  const transport = vi.fn<Transport>()
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json({}))
  const load = nodeCatalog(transport, entry)
  await expect(load(new AbortController().signal)).rejects.toMatchObject({ status: 503 })
  expect(transport).toHaveBeenCalledOnce()
  expect(await load(new AbortController().signal)).toEqual([])
})

it('selects the installed extension and keeps catalog order, nested groups and aliases', async () => {
  const node = { python_module: 'custom_nodes.Renamed pack', category: 'AstroPhoto/Tools/Light' }
  const transport = vi.fn(async () => Response.json({
    B: { ...node, name: 'B', display_name: 'Beta', search_aliases: ['deep'] },
    A: { ...node, name: 'A' },
    X: { ...node, name: 'X', python_module: 'external' },
    E: { ...node, name: 'E', category: 'examples/Hidden' },
  }))
  const load = nodeCatalog(transport, 'https://host/prefix/extensions/Renamed%20pack/main.js?v=1')
  expect(await load(new AbortController().signal)).toEqual([
    { id: 'B', title: 'Beta', aliases: ['deep'], categories: ['Tools', 'Light'] },
    { id: 'A', title: 'A', aliases: [], categories: ['Tools', 'Light'] },
  ])
  expect(transport).toHaveBeenCalledWith('/object_info', expect.objectContaining({ cache: 'no-store' }))
})

it('projects only installed definitions without retaining mutable host fields', () => {
  const source = catalogSource(vi.fn(), entry)
  const def = { name: 'N', category: 'AstroPhoto/Core', python_module: 'custom_nodes.pack', search_aliases: ['first'] }
  source.publish([def, { ...def, name: 'Other', python_module: 'external' }, { ...def, category: 'examples/Hidden' }])
  def.search_aliases.push('late')
  expect(source.snapshot.value).toEqual([{ id: 'N', categories: ['Core'], title: 'N', aliases: ['first'] }])
  source.invalidate()
  expect(source.snapshot.value).toBeUndefined()
})
