import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import type { ApiClient } from '@/api/client'
import { ApiError, knownRejection } from '@/api/errors'
import { specifications, units, type DeviceKind } from '../model/deviceSpecifications'
import { changedFields } from '../model/equipmentChanges'
import { equipmentService } from '../services/equipmentService'
import type { DeviceDetail, DeviceInput } from '../model/types'

export type FieldErrors = Partial<Record<keyof DeviceInput, string>>

function basics(input?: DeviceInput): DeviceInput {
  return { product_name: input?.product_name ?? '', name: input?.name ?? '', notes: input?.notes ?? null }
}

// Copy only editable fields. Detail responses also contain IDs, usage and revisions.
function editable(kind: DeviceKind, input?: DeviceInput): DeviceInput {
  const result = basics(input)
  if (input) {
    for (const key of specifications[kind]) {
      if (input[key] !== undefined) Object.assign(result, { [key]: input[key] })
    }
  }
  return result
}

function validate(kind: DeviceKind, input: DeviceInput) {
  const errors: FieldErrors = {}
  for (const key of ['product_name', 'name'] as const) {
    if (!input[key]) errors[key] = 'fieldRequired'
  }
  for (const key of specifications[kind]) {
    const value = input[key]
    if (typeof value === 'string' && value.length > 120) errors[key] = 'tooLong'
    if (typeof value !== 'number') continue
    if (!Number.isFinite(value) || value <= 0) errors[key] = 'positive'
    else if (units[key as keyof typeof units] === 'px' && !Number.isSafeInteger(value)) errors[key] = 'integer'
  }
  if (input.name.length > 120) errors.name = 'tooLong'
  if (input.product_name.length > 120) errors.product_name = 'tooLong'
  if ((input.notes?.length ?? 0) > 4000) errors.notes = 'notesTooLong'
  return errors
}

export function useEquipmentEditor(client: ApiClient, initialKind: DeviceKind, original?: DeviceDetail) {
  const devices = equipmentService(client)
  const controller = new AbortController()
  const { signal } = controller
  onScopeDispose(() => controller.abort())
  const baseline = shallowRef(original)
  const kind = ref(initialKind)
  const draft = ref(editable(initialKind, original))
  let manualName = !!original
  const errors = ref<FieldErrors>({})
  const failure = shallowRef<unknown>()
  const conflict = ref(false)
  const pending = ref<'save' | 'reload' | 'verify' | null>(null)
  const unconfirmed = shallowRef<DeviceInput>()
  const notice = ref<'noMatch' | 'differentRecord' | 'verifyFailed'>()
  const input = computed(() => {
    const value = editable(kind.value, draft.value)
    value.name = value.name.trim()
    value.product_name = value.product_name.trim()
    value.notes = value.notes?.trim() || null
    return value
  })
  const dirty = computed(() => Object.keys(changedFields<DeviceInput>(
    input.value, baseline.value ?? basics(),
  )).length > 0)

  function update<K extends keyof DeviceInput>(key: K, value: DeviceInput[K]) {
    if (pending.value || unconfirmed.value) return
    Object.assign(draft.value, { [key]: value })
    delete errors.value[key]
    if (key === 'name') manualName = true
    if (key === 'product_name' && !manualName) {
      draft.value.name = draft.value.product_name
      delete errors.value.name
    }
  }

  function switchKind(next: DeviceKind) {
    if (baseline.value || pending.value || unconfirmed.value) return
    draft.value = basics(draft.value)
    kind.value = next
    errors.value = { name: errors.value.name, product_name: errors.value.product_name, notes: errors.value.notes }
  }

  async function save() {
    if (pending.value || conflict.value || unconfirmed.value || !dirty.value) return
    notice.value = undefined
    const submitted = input.value
    errors.value = validate(kind.value, submitted)
    failure.value = undefined
    if (Object.keys(errors.value).length) return
    pending.value = 'save'
    try {
      const device = baseline.value
        ? await devices.update(baseline.value, submitted, signal)
        : await devices.create(kind.value, submitted, signal)
      if (!signal.aborted) return device
    } catch (error) {
      if (signal.aborted) return
      if (error instanceof ApiError && !knownRejection(error)) {
        unconfirmed.value = submitted
      } else if (error instanceof ApiError) {
        conflict.value = error.code === 'REVISION_CONFLICT'
        for (const [field, reason] of Object.entries(error.fields ?? {})) {
          if (['name', 'product_name', 'notes', ...specifications[kind.value]].includes(field)) {
            errors.value[field as keyof DeviceInput] = reason === 'duplicate' ? 'duplicateName'
              : reason === 'required' ? 'fieldRequired' : 'invalidField'
          }
        }
      }
      if (!Object.keys(errors.value).length) failure.value = error
    } finally {
      pending.value = null
    }
  }

  async function verify() {
    const submitted = unconfirmed.value
    if (!submitted || pending.value) return
    pending.value = 'verify'
    try {
      const original = baseline.value
      const current = original
        ? await devices.detail(original.id, signal)
        : await devices.findByName(submitted.name, signal)
      if (signal.aborted) return
      // A matching name alone does not identify a successful create.
      const matches = current && current.equipment_type === kind.value
        && (!original || (current.id === original.id && current.row_version > original.row_version))
        && current.name === submitted.name && current.product_name === submitted.product_name
        && current.notes === submitted.notes
        && specifications[kind.value].every(key => (current[key] ?? null) === (submitted[key] ?? null))
      if (matches) return current
      unconfirmed.value = undefined
      failure.value = undefined
      notice.value = current ? 'differentRecord' : 'noMatch'
      conflict.value = !!original && current?.row_version !== original.row_version
    } catch (error) {
      if (!signal.aborted) {
        failure.value = error
        notice.value = 'verifyFailed'
      }
    } finally {
      pending.value = null
    }
  }

  async function reload() {
    if (!baseline.value || pending.value) return
    notice.value = undefined
    pending.value = 'reload'
    try {
      const fresh = await devices.detail(baseline.value.id, signal)
      if (signal.aborted) return
      baseline.value = fresh
      draft.value = editable(fresh.equipment_type, fresh)
      conflict.value = false
      errors.value = {}
      failure.value = undefined
      return fresh
    } catch (error) {
      if (!signal.aborted) failure.value = error
    } finally {
      pending.value = null
    }
  }

  return {
    kind, draft, dirty, errors, failure, pending, conflict, unconfirmed, notice,
    update, switchKind, save, verify, reload,
  }
}
