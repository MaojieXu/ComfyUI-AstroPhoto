import type { Transport } from '@/api/types'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import type { DeviceDetail, SetupDetail } from '@/features/equipment/model/types'
import { readyStatus, RuntimeEventApi } from './runtimeFixtures'

export const status = { ...readyStatus(), capabilities: { equipment: { available: true }, equipment_setups: { available: true } } }
const timestamps = { created_at_utc: '2026-12-18T09:00:00.000000Z', updated_at_utc: '2026-12-18T09:00:00.000000Z' }
export const camera: DeviceDetail = {
  ...timestamps, id: 1, row_version: 1, status: 'active',
  name: 'Main', product_name: 'ASI', equipment_type: 'camera', notes: null, specifications: {},
  type_change_allowed: true, usage_summary: [], has_capture_references: false,
}
export const setup: SetupDetail = {
  ...timestamps, id: 7, row_version: 1, status: 'active',
  name: 'SHO', notes: 'Night rig', has_capture_references: false,
  availability: { available: true, blockers: [], warnings: [] },
  summary: { camera: camera.name, primary_optics: null, accessories: [], filters: [], others: [] },
  components: [{ role: 'camera', position: 0, equipment: camera }],
}
export function pageOf(...items: unknown[]) {
  return { items, total: items.length, next_cursor: null }
}
export async function connect(transport: Transport) {
  const events = new RuntimeEventApi()
  const owner = useRuntimeStatus(async (route, init) => route.endsWith('/status')
    ? Response.json(status) : transport(route, init),
  ['/equipment', '/equipment-setups'].flatMap(base => [
    'GET ' + base, 'POST ' + base, 'GET ' + base + '/:id', 'PATCH ' + base + '/:id',
    'DELETE ' + base + '/:id', 'GET ' + base + '/:id/usage', 'GET ' + base + '/:id/deletion-impact',
  ]))
  const sync = useRuntimeSync(events, owner)
  await owner.refresh()
  return { owner, sync, events, target: owner.storageTarget() }
}
