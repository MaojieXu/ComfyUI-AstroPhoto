import { computed, onScopeDispose, watch, type Ref } from 'vue'
import { ApiError } from '@/api/errors'
import { equipmentService } from '../services/equipmentService'
import type { SetupDraft } from '../model/equipmentSetupChanges'
import type { Device, Owner, SetupDetail, StorageTarget, Sync } from '../model/types'

interface Source {
  owner: Owner
  sync: Sync
  target: StorageTarget
  latest?: SetupDetail
}

export function useEquipmentMembers(props: Source, draft: Ref<SetupDraft>) {
  const { owner, sync, target } = props
  // Persisted members already have one authoritative read in the setup detail.
  // Only unsaved selections need their own lookup on an invalidation or reconnect.
  const observer = sync.observe('equipment', async (bound, signal) => {
    const linked = new Set(props.latest?.components.map(item => item.equipment.id))
    const service = equipmentService(owner.client, bound)
    const selected = draft.value.members.filter(item => !linked.has(item.id))
    return Promise.all(selected.map(async item => {
      try {
        const device = await service.detail(item.id, signal)
        return device.equipment_type === item.equipment_type
          ? { item, device } : { item, issue: 'memberRoleChanged' }
      } catch (error) {
        return { item, issue: error instanceof ApiError && error.status === 404 ? 'memberMissing' : 'memberUnchecked' }
      }
    }))
  }, { capability: 'equipment', instanceId: target.instanceId })
  function update(updates: Device[]) {
    const byId = new Map(updates.map(device => [device.id, device]))
    draft.value.members = draft.value.members.map(member => {
      const current = byId.get(member.id)
      return current && current.equipment_type === member.equipment_type && current.row_version >= member.row_version
        ? current : member
    })
  }
  watch(() => props.latest, (fresh, previous) => {
    if (!fresh || owner.state.value.snapshot?.storage.instance_id !== target.instanceId) return
    update(fresh.components.map(item => item.equipment))
    // If a remote edit removed a link, the local draft still owns that selection.
    if (previous && draft.value.members.some(member =>
      previous.components.some(item => item.equipment.id === member.id)
      && !fresh.components.some(item => item.equipment.id === member.id))) observer.refresh()
  })
  watch(observer.state, state => {
    if (state.phase === 'ready') update(state.data.flatMap(row => row.device ? [row.device] : []))
  })
  const issues = computed(() => {
    const state = observer.state.value
    const result = new Map<number, string>()
    if (state.phase !== 'ready') return result
    for (const row of state.data)
      if (row.issue && draft.value.members.includes(row.item)) result.set(row.item.id, row.issue)
    return result
  })
  const checking = computed(() => observer.state.value.phase === 'loading' && draft.value.members.length > 0)
  observer.setVisible(true)
  onScopeDispose(observer.dispose)
  return { issues, checking, retry: observer.refresh }
}
