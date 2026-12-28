import { expect, it } from 'vitest'
import type { StorageLocationResponse } from '@/api/storage/storageTypes'
import { BYTES_PER_GIGABYTE, calculateAvailableStorageBytes } from '@/shared/storageCapacity'
import { groupStorageLocationsByVolume } from './storageCapacity'

it('counts a shared disk once and applies the larger free space minimum through its online folder', () => {
  const onlineLocation: StorageLocationResponse = {
    id: 2, name: 'Projects', path: 'C:/Projects', status: 'online', volume_id: 1, volume_version: 1, version: 1,
    total_bytes: 930 * BYTES_PER_GIGABYTE, free_bytes: 335 * BYTES_PER_GIGABYTE,
    reserved_bytes: 300 * BYTES_PER_GIGABYTE, cache_limit_bytes: 0,
  }
  const volumes = groupStorageLocationsByVolume([
    { ...onlineLocation, id: 1, path: 'C:/Old', status: 'offline', total_bytes: null, free_bytes: null },
    onlineLocation,
    { ...onlineLocation, id: 3, path: 'C:/Cache' },
  ])
  expect(volumes).toHaveLength(1)
  expect(volumes[0].locations).toHaveLength(3)
  const { capacityLocation } = volumes[0]
  expect(calculateAvailableStorageBytes(capacityLocation.free_bytes, 50 * BYTES_PER_GIGABYTE, capacityLocation.reserved_bytes)).toBe(35 * BYTES_PER_GIGABYTE)
  expect(calculateAvailableStorageBytes(capacityLocation.free_bytes, 50 * BYTES_PER_GIGABYTE, 0)).toBe(285 * BYTES_PER_GIGABYTE)
})
