import { computed, onScopeDispose, reactive, ref, watch, type Ref } from 'vue'
import type { AssetDetail, Owner, Sync } from '../model/types'
import { assetService } from '../services/assetService'
import { deviceVersion } from '../schemas/assetSetupSchema'
import { useAssetEquipmentOptions } from './useAssetEquipmentOptions'

const associations = ['equipment_setup_id', 'camera_id', 'primary_optics_id', 'filter_id'] as const
type Selection = Pick<AssetDetail, typeof associations[number]>

export function useAssetEquipmentEdit(owner: Owner, sync: Sync, active: Ref<boolean>) {
  const opened = ref(false)
  const historical = ref(false)
  const original = ref<Selection>({ equipment_setup_id: null, camera_id: null, primary_optics_id: null, filter_id: null })
  const selection = ref({ ...original.value })
  const visible = computed(() => active.value && opened.value)
  const options = useAssetEquipmentOptions(owner, sync, visible)
  const devices = computed(() => options.equipment.value.phase === 'ready' ? options.equipment.value.data : undefined)
  const setups = computed(() => options.setups.value.phase === 'ready' ? options.setups.value.data : undefined)
  const setupId = computed(() => visible.value ? selection.value.equipment_setup_id : null)
  const details = sync.observe('equipment', (target, signal) => {
    const id = setupId.value
    if (!id) throw new Error('No setup selected')
    return assetService(owner.client, target).setup(id, signal)
  }, { capability: 'equipment_setups' })
  watch(setupId, id => {
    details.setVisible(false)
    if (id) details.setVisible(true)
  })
  onScopeDispose(details.dispose)
  const setup = computed(() => {
    const result = details.state.value
    return result.phase === 'ready' && result.data.id === setupId.value ? result.data : undefined
  })
  const filters = computed(() => selection.value.equipment_setup_id
    ? setup.value?.members.filter(member => member.equipment_type === 'filter') ?? []
    : devices.value?.filters ?? [])
  const delta = computed(() => {
    const result: Partial<Selection> = {}
    for (const field of associations) {
      // A selected setup supplies its camera and primary optics in the write transaction.
      if (selection.value.equipment_setup_id && (field === 'camera_id' || field === 'primary_optics_id')) continue
      if (selection.value[field] !== original.value[field]) result[field] = selection.value[field]
    }
    return result
  })
  const dirty = computed(() => Object.keys(delta.value).length > 0)
  const basis = computed(() => {
    if (!dirty.value) return {}
    const { equipment_setup_id, camera_id, primary_optics_id, filter_id } = selection.value
    const group = setup.value
    if (equipment_setup_id && !group) return { error: 'memberUnchecked' }
    if (filter_id && !filters.value.some(option => option.id === filter_id))
      return { error: group ? 'assetFilterOutsideSetup' : 'memberMissing' }
    const actual = group
      ? group.members.filter(member => member.equipment_type !== 'filter' || member.id === filter_id)
      : [
          camera_id === null ? null : devices.value?.cameras.find(item => item.id === camera_id),
          primary_optics_id === null ? null : devices.value?.optics.find(item => item.id === primary_optics_id),
          filter_id === null ? null : devices.value?.filters.find(item => item.id === filter_id),
        ]
    const versions = []
    for (const device of actual) {
      if (device === null) continue
      if (!device) return { error: 'memberMissing' }
      const version = deviceVersion(device)
      if (!version) return { error: 'memberUnchecked' }
      versions.push(version)
    }
    if (!historical.value && (group?.status === 'inactive' || actual.some(item => item?.status === 'inactive')))
      return { error: 'assetHistoricalEquipment' }
    return { value: { ...(group ? { setup_version: group.row_version } : {}), devices: versions } }
  })
  // A background refresh must not silently adopt a different set of device versions.
  const reviewed = ref<string>()
  const signature = computed(() => JSON.stringify(basis.value.value))
  watch(selection, () => { reviewed.value = undefined }, { deep: true, flush: 'sync' })
  watch(signature, value => { if (value && !reviewed.value) reviewed.value = value }, { flush: 'sync' })
  const changed = computed(() => !!reviewed.value && !!signature.value && reviewed.value !== signature.value)
  const blocked = computed(() => !!basis.value.error || changed.value)
  const patch = computed(() => dirty.value && !blocked.value
    ? { ...delta.value, equipment_basis: basis.value.value, ...(historical.value ? { historical: true } : {}) }
    : {})
  function reset({ equipment_setup_id = null, camera_id = null, primary_optics_id = null, filter_id = null }: Partial<Selection> = {}) {
    opened.value = false
    historical.value = false
    original.value = { equipment_setup_id, camera_id, primary_optics_id, filter_id }
    selection.value = { ...original.value }
    reviewed.value = undefined
  }
  return reactive({
    opened, historical, selection, devices, setups, filters, setup, patch, blocked, changed, dirty, reset,
    error: computed(() => basis.value.error),
    loading: computed(() => [options.equipment, options.setups, details.state].some(state => state.value.phase === 'loading')),
    detached: computed(() => !!original.value.equipment_setup_id && !selection.value.equipment_setup_id),
    review() { reviewed.value = signature.value },
    refresh() { options.retry(); details.refresh() },
  })
}
