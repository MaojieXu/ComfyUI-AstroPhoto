import { computed, onDeactivated, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { knownRejection } from '@/api/errors'
import { equipmentFailure } from '../model/equipmentFeedback'
import type { useEquipmentReceipts } from './useEquipmentReceipts'
import type { Confirm } from '@/host/types'
import { equipmentService } from '../services/equipmentService'
import { equipmentSetupService } from '../services/equipmentSetupService'
import type { DeviceDetail, Owner, SetupDetail, StorageTarget, Usage } from '../model/types'

type Profile = DeviceDetail | SetupDetail
export interface ActionProps {
  owner: Owner
  record: Profile
  ready: boolean
  setupsAvailable: boolean
}

export function useEquipmentActions(props: ActionProps, confirm: Confirm, t: (key: string) => string,
  changed: (deleted: boolean) => void, receipts: ReturnType<typeof useEquipmentReceipts>) {
  const isSetup = 'components' in props.record
  const target = computed(() => props.ready
    ? props.owner.availableStorageTarget(isSetup ? 'equipment_setups' : 'equipment')
    : undefined)
  const busy = ref(false)
  const error = shallowRef<unknown>()
  const notice = ref('')
  const blockers = ref<string[]>([])
  const usage = shallowRef<Usage>()
  const uncertain = computed(() => !!target.value && receipts.has(target.value.instanceId, isSetup, props.record.id))
  let detached = false
  let generation = 0
  let reading: AbortController | undefined
  function invalidate() {
    generation++
    reading?.abort()
    if (usage.value) notice.value = 'staleData'
    usage.value = undefined
    blockers.value = []
  }
  watch([target, () => props.record], invalidate, { flush: 'sync' })
  onDeactivated(invalidate)
  onScopeDispose(() => { detached = true; invalidate() })

  function service(bound: StorageTarget) {
    return isSetup ? equipmentSetupService(props.owner.client, bound) : equipmentService(props.owner.client, bound)
  }
  async function showUsage(after?: string) {
    if (busy.value || !target.value) return
    const token = generation
    busy.value = true
    error.value = undefined
    notice.value = ''
    reading = new AbortController()
    try {
      const page = await service(target.value).usage(props.record.id, { after }, reading.signal)
      if (token !== generation) return
      usage.value = after && usage.value ? { ...page, items: [...usage.value.items, ...page.items] } : page
    } catch (cause) {
      if (token === generation) {
        error.value = cause
        notice.value = equipmentFailure(cause) ?? 'readFailed'
      }
    } finally {
      busy.value = false
    }
  }

  function impactText(record: Profile) {
    if (record.status === 'inactive') return t('confirmRestore')
    if ('components' in record || !record.usage_summary.length) return t('confirmRetire')
    const key = record.equipment_type === 'filter' ? 'retireFilter'
      : record.equipment_type === 'other' ? 'retireOther' : 'retireCore'
    return t(key) + ' ' + record.usage_summary.map(s => s.name).join(', ')
  }
  async function change(deleting: boolean) {
    const bound = target.value
    if (busy.value || uncertain.value || !bound) return
    const token = generation
    const record = props.record
    const { id, row_version: version } = record
    const api = service(bound)
    busy.value = true
    blockers.value = []
    notice.value = ''
    error.value = undefined
    let receipt: string | undefined
    const action = deleting ? 'delete' : record.status === 'active' ? 'inactive' : 'active'
    try {
      let confirmation = ''
      if (deleting) {
        reading = new AbortController()
        const impact = await api.impact(id, reading.signal)
        if (token !== generation) return
        if (impact.row_version !== version) {
          notice.value = 'draftConflict'
          changed(false)
          return
        }
        if (!impact.allowed) {
          blockers.value = impact.blockers
          return
        }
        confirmation = impact.confirmation
      }
      const text = deleting ? t(isSetup ? 'confirmDeleteSetup' : 'confirmDeleteDevice') : impactText(record)
      if (!await confirm(record.name, text)) return
      if (generation !== token || target.value !== bound || record !== props.record) {
        notice.value = 'confirmationExpired'
        return
      }
      receipt = receipts.begin({ target: bound, id, name: record.name, setup: isSetup, version, action })
      if (action === 'delete') await api.delete(id, version, confirmation)
      else await api.update(id, version, { status: action })
      receipts.finish(receipt)
      if (props.owner.state.value.snapshot?.storage.instance_id !== bound.instanceId) return
      if (detached) receipts.reconcile(isSetup, id, deleting)
      else changed(deleting)
    } catch (cause) {
      if (receipt) {
        const unknown = !knownRejection(cause)
        receipts.finish(receipt, unknown ? { error: cause } : undefined)
        if (unknown || detached) return
      } else if (generation !== token) return
      error.value = cause
      const issue = equipmentFailure(cause)
      notice.value = issue ?? (receipt ? 'saveFailed' : 'readFailed')
      if (issue === 'identityChanged' || issue === 'storeClosed') {
        if (!props.owner.offline.value) void props.owner.refresh().catch(() => undefined)
      } else if (issue === 'draftDeleted' || issue === 'draftConflict' || issue === 'usageChanged') {
        changed(issue === 'draftDeleted')
      }
    } finally {
      busy.value = false
    }
  }
  return { busy, error, notice, blockers, usage, uncertain, target, change, showUsage }
}
