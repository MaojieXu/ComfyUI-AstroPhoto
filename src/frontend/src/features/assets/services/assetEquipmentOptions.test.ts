import { expect, it, vi } from 'vitest'
import type { ApiClient } from '@/api/client'
import { readAssetEquipmentOptions } from './assetEquipmentOptions'

it('loads inactive equipment beyond the first page with the same library binding', async () => {
  const target = { scope: 'storage', runtimeId: 'app', instanceId: 'db' } as const
  const signal = new AbortController().signal
  const json = vi.fn(async (path: string) => {
    if (!path.includes('type=camera')) return { items: [], total: 0, next_cursor: null }
    const last = path.includes('&after=next%2B')
    return { items: [{ id: last ? 201 : 1, name: 'Camera', product_name: 'Sensor', status: last ? 'inactive' : 'active' }],
      total: 2, next_cursor: last ? null : 'next+' }
  })
  const options = await readAssetEquipmentOptions({ json } as unknown as ApiClient, target, signal)
  expect(options.cameras.map(item => item.id)).toEqual([1, 201])
  expect(json).toHaveBeenCalledWith('/equipment?type=camera&status=all&limit=200&after=next%2B', { target, signal })
})
