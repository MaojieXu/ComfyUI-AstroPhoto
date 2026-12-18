import { computed, onScopeDispose, shallowReactive, type InjectionKey } from 'vue'
import { ApiError } from '@/api/errors'
import { storageFailure } from '@/runtime/feedback'
import { equipmentService } from '../services/equipmentService'
import { equipmentSetupService } from '../services/equipmentSetupService'
import type { Owner, Status, StorageTarget } from '../model/types'

interface ActionReceipt {
  target: StorageTarget
  id: number
  name: string
  version: number
  setup: boolean
  action: 'delete' | Status
  error?: unknown
  message?: string
  checking?: boolean
}

export const receiptsKey: InjectionKey<ReturnType<typeof useEquipmentReceipts>> = Symbol('equipmentReceipts')

// Outlive a disconnected or deleted detail, but never persist confirmation credentials.
export function useEquipmentReceipts(owner: Owner, reconcile: (setup: boolean, id: number, deleted: boolean) => void) {
  const records = shallowReactive(new Map<string, ActionReceipt>())
  const controller = new AbortController()
  onScopeDispose(() => controller.abort())
  function key(instance: string, setup: boolean, id: number) {
    return [instance, setup ? 'setup' : 'device', id].join('/')
  }
  const visible = computed(() => {
    const state = owner.state.value
    if (state.phase !== 'ready' || state.snapshot.storage.status !== 'ready') return []
    const instance = state.snapshot.storage.instance_id
    return [...records].filter(([, entry]) => entry.message && entry.target.instanceId === instance)
  })
  function begin(receipt: ActionReceipt) {
    const k = key(receipt.target.instanceId, receipt.setup, receipt.id)
    records.set(k, receipt)
    return k
  }
  function finish(k: string, failure?: { error: unknown }) {
    const last = records.get(k)
    if (last && failure) records.set(k, {
      ...last, error: failure.error, message: storageFailure(failure.error, 'unknown') ?? 'actionUnknown',
    })
    else records.delete(k)
  }
  function has(instance: string, setup: boolean, id: number) {
    return records.has(key(instance, setup, id))
  }
  async function verify(k: string) {
    const entry = records.get(k)
    const state = owner.state.value
    if (!entry?.message || entry.checking || state.phase !== 'ready'
      || state.snapshot.storage.instance_id !== entry.target.instanceId
      || !state.snapshot.capabilities[entry.setup ? 'equipment_setups' : 'equipment']?.available) return
    records.set(k, { ...entry, checking: true })
    let message = 'verifyFailed'
    try {
      const service = entry.setup ? equipmentSetupService : equipmentService
      const latest = await service(owner.client, owner.storageTarget()).detail(entry.id, controller.signal)
      message = latest.row_version > entry.version && latest.status === entry.action ? 'draftMatch' : 'differentRecord'
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) message = 'absentUnconfirmed'
    } finally {
      if (records.has(k)) records.set(k, { ...entry, message, checking: false })
      if (!controller.signal.aborted && message !== 'verifyFailed'
        && owner.state.value.snapshot?.storage.instance_id === entry.target.instanceId)
        reconcile(entry.setup, entry.id, false)
    }
  }
  return { visible, begin, finish, has, verify, reconcile }
}
