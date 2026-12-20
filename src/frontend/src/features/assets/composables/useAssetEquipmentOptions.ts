import { computed, onScopeDispose, watch, type Ref } from 'vue'
import type { ReadState } from '@/runtime/composables/useRuntimeSync'
import type { Owner, Sync } from '../model/types'
import { readAssetEquipmentOptions, readAssetSetupOptions, type EquipmentOptions, type SetupOption } from '../services/assetEquipmentOptions'

export function useAssetEquipmentOptions(owner: Owner, sync: Sync, visible: Ref<boolean>) {
  const equipmentObserver = sync.observe<EquipmentOptions>('equipment', (target, signal) =>
    readAssetEquipmentOptions(owner.client, target, signal), { capability: 'equipment' })
  const setupsObserver = sync.observe<SetupOption[]>('equipment', (target, signal) =>
    readAssetSetupOptions(owner.client, target, signal), { capability: 'equipment_setups' })
  watch(visible, value => {
    equipmentObserver.setVisible(value)
    setupsObserver.setVisible(value)
  }, { immediate: true })
  onScopeDispose(equipmentObserver.dispose)
  onScopeDispose(setupsObserver.dispose)
  return {
    equipment: computed<ReadState<EquipmentOptions>>(() => equipmentObserver.state.value),
    setups: computed<ReadState<SetupOption[]>>(() => setupsObserver.state.value),
    retry: () => { equipmentObserver.refresh(); setupsObserver.refresh() },
  }
}
