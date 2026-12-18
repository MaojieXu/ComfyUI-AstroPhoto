import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import { ApiError, knownRejection } from '@/api/errors'
import { storageFailure } from '@/runtime/feedback'
import { equipmentFailure } from '../model/equipmentFeedback'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import { changedFields, createInput, editable, validate, type Draft, type FieldErrors } from '../model/equipmentChanges'
import type { DeviceKind } from '../model/equipmentFields'
import type { DeviceDetail, Owner, StorageTarget, Sync } from '../model/types'
import { equipmentService } from '../services/equipmentService'
import { readBack } from '../services/equipmentRequests'
import { useDeviceDetail } from './useDeviceDetail'

export function useEquipmentEditor(owner: Owner, sync: Sync, target: StorageTarget, kind: DeviceKind, original?: DeviceDetail) {
  const controller = new AbortController()
  const { signal } = controller
  onScopeDispose(() => controller.abort())
  const detail = original && useDeviceDetail(owner, sync, original.id, target, original)
  const current = () => detail?.state.value.phase === 'ready' ? detail.state.value.data : undefined
  const guard = original && useDraftGuard<Draft>({ id: original.id, version: original.row_version, target }, current)
  const baseline = editable(kind, original)
  const draft = ref({ ...baseline })
  const errors = ref<FieldErrors>({})
  const pending = ref<'save' | 'verify' | 'reload'>()
  const failure = shallowRef<unknown>()
  const notice = ref<string>()
  const unconfirmed = shallowRef<Draft>()
  const authorized = shallowRef(target)
  const active = computed(() => owner.availableStorageTarget('equipment'))
  const sameLibrary = computed(() => active.value?.instanceId === target.instanceId)
  const conflict = computed(() => !!original && (current()?.version !== original.row_version
    || (failure.value instanceof ApiError && failure.value.code === 'REVISION_CONFLICT')))
  const latest = computed(() => current()?.device ?? original)
  const canChange = computed(() => !original || !!current()?.device.type_change_allowed)
  const correctionBlocked = computed(() => !canChange.value && draft.value.equipment_type !== baseline.equipment_type)
  const canSave = computed(() => authorized.value === active.value && !conflict.value
    && !pending.value && !unconfirmed.value && !correctionBlocked.value)
  const readFailure = computed(() => detail?.state.value.phase === 'failed' ? detail.state.value.error : undefined)
  let manualName = !!original
  const input = computed(() => ({ ...draft.value, name: draft.value.name.trim(),
    product_name: draft.value.product_name.trim(), notes: draft.value.notes?.trim() || null }))
  const dirty = computed(() => Object.keys(changedFields(input.value, baseline)).length > 0)

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    if (pending.value || unconfirmed.value) return
    draft.value[key] = value
    delete errors.value[key]
    if (key === 'name') manualName = true
    if (key === 'product_name' && !manualName) {
      draft.value.name = draft.value.product_name
      delete errors.value.name
    }
  }

  function switchKind(next: DeviceKind) {
    if (!canChange.value && next !== baseline.equipment_type) return
    if (notice.value === 'typeLocked') notice.value = undefined
    update('equipment_type', next)
    if (next !== 'camera') update('cfa_pattern', null)
    else if (baseline.equipment_type === 'camera') update('cfa_pattern', baseline.cfa_pattern)
  }

  function reject(error: unknown) {
    failure.value = error
    if (!(error instanceof ApiError)) return
    if (error.code === 'INVALID_REQUEST' && typeof error.details?.field === 'string'
      && Object.hasOwn(baseline, error.details.field)) errors.value[error.details.field as keyof Draft] = 'invalidField'
    const issue = equipmentFailure(error)
    if (issue === 'duplicateName') errors.value.name = issue
    else if (issue !== 'draftConflict') notice.value = issue
    for (const [field, reason] of Object.entries(error.fields ?? {})) {
      const key = field === 'specifications' ? 'cfa_pattern' : field
      if (Object.hasOwn(baseline, key)) errors.value[key as keyof Draft] = reason === 'duplicate'
        ? 'duplicateName' : reason === 'required' ? 'fieldRequired' : 'invalidField'
    }
    if (issue === 'draftConflict' || issue === 'draftDeleted' || issue === 'typeLocked') detail?.refresh()
    if (issue === 'identityChanged' || issue === 'storeClosed') sync.checkIdentity()
  }

  async function save() {
    if (!canSave.value || !dirty.value) return
    const submitted = input.value
    errors.value = validate(submitted)
    notice.value = undefined
    failure.value = undefined
    if (Object.keys(errors.value).length) return
    pending.value = 'save'
    const bound = authorized.value
    const service = equipmentService(owner.client, bound)
    try {
      let result: DeviceDetail | undefined
      if (guard) {
        const ok = await guard.submit(submitted, async ({ id, version }, value) => {
          result = await service.update(id, version, changedFields(value, baseline), signal)
        })
        if (!ok) {
          const receipt = guard.receipt.value
          if (receipt.kind === 'unknown' || receipt.kind === 'rejected') throw receipt.error
          return
        }
      } else result = await service.create(createInput(submitted), signal)
      if (!signal.aborted && bound === owner.storageTarget()) return result
    } catch (error) {
      if (signal.aborted) return
      if (knownRejection(error)) reject(error)
      else {
        unconfirmed.value = submitted
        notice.value = storageFailure(error, 'unknown')
        failure.value = error
      }
    } finally {
      pending.value = undefined
    }
  }

  async function verify() {
    const submitted = unconfirmed.value
    if (!submitted || pending.value || !active.value || !sameLibrary.value) return
    pending.value = 'verify'
    const service = equipmentService(owner.client, active.value)
    try {
      const record = await readBack(service, original?.id, failure.value, submitted.name, signal)
      if (signal.aborted) return
      notice.value = !record ? 'noMatch'
        : (!original || record.row_version > original.row_version)
          && !Object.keys(changedFields(submitted, editable(record.equipment_type, record))).length
          ? 'draftMatch' : 'differentRecord'
    } catch (error) {
      if (!signal.aborted) notice.value = error instanceof ApiError && error.status === 404 ? 'absentUnconfirmed' : 'verifyFailed'
    } finally {
      pending.value = undefined
    }
  }

  async function reload() {
    if (!original || pending.value || !active.value || !sameLibrary.value || unconfirmed.value) return
    pending.value = 'reload'
    try {
      const bound = active.value
      const count = sync.changeCount('equipment')
      const fresh = await equipmentService(owner.client, bound).detail(original.id, signal)
      if (signal.aborted || active.value !== bound || count !== sync.changeCount('equipment')) return
      return fresh
    } catch {
      notice.value = 'reloadFailed'
    } finally {
      pending.value = undefined
    }
  }

  function resume() {
    if (active.value && sameLibrary.value && (!guard || guard.resume())) authorized.value = active.value
  }
  return { readFailure, retry: detail?.refresh, correctionBlocked, input, draft, dirty, pending, errors, failure, notice, conflict, unconfirmed, canSave, canChange, latest,
    current, active, sameLibrary, authorized, update, switchKind, save, verify, reload, resume }
}
