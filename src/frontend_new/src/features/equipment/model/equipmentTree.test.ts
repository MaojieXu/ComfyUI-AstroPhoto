import { expect, it } from 'vitest'
import { camera, setup } from '../../../../tests/support/equipmentFixtures'
import { equipmentTree, groups } from './equipmentTree'

it('preserves six groups, server ordering, totals and unknown counts', () => {
  const sections = groups.map(group => ({ group, loading: false, page: group === 'camera'
    ? { items: [camera, { ...camera, id: 2, name: 'A' }], total: 12, next_cursor: 'after' }
    : group === 'combinations' ? undefined : { items: [], total: 0, next_cursor: null } }))
  const root = equipmentTree(sections, key => key, () => undefined)
  expect(root.children?.map(row => row.key)).toEqual(groups)
  expect(root.children?.map(row => row.data?.count)).toEqual([undefined, 12, 0, 0, 0, 0])
  expect(root.children?.[1].children?.map(row => row.label)).toEqual(['Main', 'A', 'loadMore'])
})

it('uses the member ID from detail and keeps duplicate appearances distinct', () => {
  const page = { items: [setup, { ...setup, id: 9 }], next_cursor: null, total: 2 }
  const tree = equipmentTree([{ group: 'combinations', page, loading: false }], key => key, () => setup)
  const rows = tree.children![0].children!
  expect(rows.map(row => row.children![0].data?.deviceId)).toEqual([camera.id, camera.id])
  expect(rows[0].children![0].key).not.toBe(rows[1].children![0].key)
})
