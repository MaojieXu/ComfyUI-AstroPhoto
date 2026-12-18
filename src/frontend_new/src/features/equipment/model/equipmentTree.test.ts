import { expect, it } from 'vitest'
import { equipmentTree, groups } from './equipmentTree'
import type { Train } from './types'

const camera = { name: 'Camera 10', product_name: 'A', notes: null, id: 'a', equipment_type: 'camera' as const, row_version: 1 }
const train: Train = {
  name: 'SHO', id: 's', notes: null, row_version: 1,
  camera_id: null, primary_optics_id: null, accessory_id: null, filter_ids: [], other_ids: [],
  summary: { camera: null, primary_optics: null, accessories: [], filters: [], others: [] },
}
const filters = Object.fromEntries(groups.map(key => [key, true]))

it('keeps six ordered folders and sorts only their members', () => {
  const members = [camera, { ...camera, id: 'b', name: 'Camera 2' }]
  const root = equipmentTree(members, [train], filters, key => key, true, false, true, true)
  expect(root.children?.map(item => item.key)).toEqual(['combinations', 'camera', 'primary_optics', 'optical_accessory', 'filter', 'other'])
  expect(root.children?.[0].children?.[0].data?.deviceId).toBeUndefined()
  expect(root.children?.[1].children?.map(item => item.label)).toEqual(['Camera 2', 'Camera 10'])
  expect(root.children?.[1].data?.count).toBe(2)
  expect(members[0]).toBe(camera)
})

it('distinguishes an unavailable group count from an empty device category', () => {
  const root = equipmentTree([], [], filters, key => key, false, false, true, false)
  expect(root.children?.[0].data?.count).toBeUndefined()
  expect(root.children?.[1].data?.count).toBe(0)
})

it('keeps ordered references inside each group even when the device list is filtered out', () => {
  const setup = {
    ...train, camera_id: camera.id, primary_optics_id: 'p', accessory_id: 'x',
    filter_ids: ['h', 'b'], other_ids: ['z'],
    summary: { camera: camera.name, primary_optics: 'Scope', accessories: ['Reducer'], filters: ['Ha', 'Blue'], others: ['EAF'] },
  }
  const root = equipmentTree([], [setup, { ...setup, id: 'second' }], filters, key => key, true, true, true, true)
  const [first, second] = root.children![0].children!
  expect(first.type).toBe('folder')
  expect(first.data?.count).toBe(6)
  expect(first.children?.map(row => row.label)).toEqual([camera.name, 'Scope', 'Reducer', 'Ha', 'Blue', 'EAF'])
  expect(first.children?.map(row => row.data?.deviceId)).toEqual(['a', 'p', 'x', 'h', 'b', 'z'])
  expect(first.children![0].key).not.toBe(second.children![0].key)
})
