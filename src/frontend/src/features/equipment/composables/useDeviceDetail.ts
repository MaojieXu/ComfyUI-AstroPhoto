import { onActivated, onDeactivated, onScopeDispose } from 'vue'
import type { DeviceDetail, Owner, StorageTarget, Sync } from '../model/types'
import { equipmentService } from '../services/equipmentService'

export function useDeviceDetail(owner: Owner, sync: Sync, id: number, target: StorageTarget, initial?: DeviceDetail) {
  const observer = sync.observe('equipment', async (bound, signal) => {
    const saved = initial
    initial = undefined
    const device = saved && bound === target ? saved : await equipmentService(owner.client, bound).detail(id, signal)
    return { device, target: bound, id, version: device.row_version }
  }, { capability: 'equipment', instanceId: target.instanceId })
  observer.setVisible(true)
  onActivated(() => observer.setVisible(true))
  onDeactivated(() => observer.setVisible(false))
  onScopeDispose(observer.dispose)
  return observer
}
