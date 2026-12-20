import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import { ApiError, knownRejection } from '@/api/errors'
import { storageFailure } from '@/runtime/feedback'
import { equipmentFailure } from '../model/equipmentFeedback'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import { equipmentSetupService } from '../services/equipmentSetupService'
import { useEquipmentMembers } from './useEquipmentMembers'
import { coreChanged, memberFields, setupChanges, setupDraft, setupInput, single, validateMembers } from '../model/equipmentSetupChanges'
import { kinds, limits, type DeviceKind } from '../model/equipmentFields'
import { readBack } from '../services/equipmentRequests'
import type { Device, Owner, SetupDetail, SetupInput, StorageTarget, Sync } from '../model/types'

type Fields = Partial<Record<DeviceKind | 'name' | 'notes', string>>
export interface SetupEditorProps {
  owner: Owner
  sync: Sync
  readError?: unknown
  target: StorageTarget
  original?: SetupDetail
  copy: boolean
  latest?: SetupDetail
  ready: boolean
  devicesAvailable: boolean
}

export function useEquipmentSetupEditor(props: SetupEditorProps, refresh: () => void) {
  const { owner, target, original } = props
  const controller = new AbortController()
  const { signal } = controller
  onScopeDispose(() => controller.abort())
  const draft = ref(setupDraft(original))
  const members = useEquipmentMembers(props, draft)
  const copying = ref(props.copy)
  if (copying.value) draft.value.name = ''
  const baseline = setupInput(setupDraft(original))
  const input = computed(() => setupInput(draft.value))
  const changes = computed(() => setupChanges(input.value, baseline))
  const dirty = computed(() => copying.value
    ? !!input.value.name || Object.keys(changes.value).some(key => key !== 'name')
    : Object.keys(changes.value).length > 0)
  const busy = ref(false)
  const failure = shallowRef<unknown>()
  const message = ref('')
  const fields = ref<Fields>({})
  const unknown = shallowRef<Required<SetupInput>>()
  const currentTarget = computed(() => owner.availableStorageTarget('equipment_setups'))
  const revision = computed(() => {
    if (!props.ready || !props.latest || !currentTarget.value) return undefined
    return { target: currentTarget.value, id: props.latest.id, version: props.latest.row_version }
  })
  const guard = original && useDraftGuard<Required<SetupInput>>(
    { target, id: original.id, version: original.row_version }, () => revision.value,
  )
  const authorized = shallowRef(target)
  const sameLibrary = computed(() => currentTarget.value?.instanceId === target.instanceId)
  const connected = computed(() => currentTarget.value === authorized.value)
  const conflict = computed(() => !!original && !copying.value && (original.row_version !== revision.value?.version
    || (failure.value instanceof ApiError && failure.value.code === 'REVISION_CONFLICT')))
  const requiresCopy = computed(() => !copying.value && !!input.value.camera_id && (!!props.latest?.has_capture_references && coreChanged(changes.value)
    || (failure.value instanceof ApiError && failure.value.details?.reason === 'save_as_required')))
  const memberErrors = computed(() => validateMembers(draft.value.members, copying.value ? undefined : original))
  const locked = computed(() => busy.value || !!unknown.value || !connected.value)
  const blocked = computed(() => locked.value || conflict.value || requiresCopy.value
    || members.checking.value || members.issues.value.size > 0
    || !dirty.value || fields.value.camera === 'fieldRequired'
    || Object.values(memberErrors.value).some(reason => reason === 'inactiveMember')
    || ((!original || copying.value) && !props.devicesAvailable))

  function resume() {
    if (!currentTarget.value || !sameLibrary.value) return
    if (copying.value || !guard || guard.resume()) authorized.value = currentTarget.value
  }
  function copy() {
    if (busy.value || unknown.value || !props.devicesAvailable || !sameLibrary.value || !currentTarget.value) return
    authorized.value = currentTarget.value
    copying.value = true
    draft.value.name = ''
    message.value = ''
    fields.value = {}
    failure.value = undefined
  }
  function choose(device: Device) {
    const kind = device.equipment_type
    if (device.status !== 'active' || draft.value.members.some(member => member.id === device.id)) return
    if (single(kind)) draft.value.members = draft.value.members.filter(member => member.equipment_type !== kind)
    draft.value.members.push(device)
    if (message.value === 'inactiveMember') message.value = ''
    delete fields.value[kind]
  }
  function remove(device: Device) {
    draft.value.members = draft.value.members.filter(member => member.id !== device.id)
    if (message.value === 'inactiveMember') message.value = ''
    if (device.equipment_type === 'camera') fields.value.camera = 'fieldRequired'
    else delete fields.value[device.equipment_type]
  }
  function move(device: Device, delta: number) {
    const members = draft.value.members
    const ordered = members.filter(item => item.equipment_type === 'optical_accessory')
    const other = ordered[ordered.indexOf(device) + delta]
    if (!other) return
    const a = members.indexOf(device)
    const b = members.indexOf(other)
    members[a] = other
    members[b] = device
  }
  function reject(error: unknown) {
    if (!(error instanceof ApiError)) return
    const issue = equipmentFailure(error)
    if (issue === 'identityChanged' || issue === 'storeClosed') props.sync.checkIdentity()
    if (issue === 'draftDeleted' || issue === 'draftConflict') {
      refresh()
      return
    }
    if (issue === 'duplicateName') fields.value.name = 'duplicateSetup'
    for (const key of ['name', 'notes', ...kinds] as const) {
      const field = key === 'name' || key === 'notes' ? key : memberFields[key]
      if (error.fields?.[field] || error.details?.field === field) fields.value[key] = 'invalidField'
      if (error.fields?.[field] === 'missing_equipment' || error.fields?.[field] === 'invalid_value') members.retry()
    }
    if (issue === 'inactiveMember') {
      message.value = 'inactiveMember'
      if (original) refresh()
      members.retry()
    } else if (!Object.keys(fields.value).length) message.value = issue ?? 'saveFailed'
  }
  async function save() {
    if (blocked.value) return
    const submitted = input.value
    const errors: Fields = { ...memberErrors.value }
    if (!submitted.name) errors.name = 'fieldRequired'
    else if (Array.from(submitted.name).length > limits.name) errors.name = 'tooLong'
    if (Array.from(submitted.notes ?? '').length > limits.notes) errors.notes = 'tooLong'
    fields.value = errors
    if (Object.keys(errors).length) return
    busy.value = true
    failure.value = undefined
    message.value = ''
    try {
      const service = equipmentSetupService(owner.client, authorized.value)
      let saved: SetupDetail | undefined
      if (guard && !copying.value) {
        const ok = await guard.submit(submitted, async ({ id, version }, value) => {
          saved = await service.update(id, version, setupChanges(value, baseline), signal)
        })
        if (!ok) {
          const receipt = guard.receipt.value
          if (receipt.kind === 'unknown' || receipt.kind === 'rejected') throw receipt.error
          return
        }
      } else saved = await service.create(submitted, signal)
      if (!signal.aborted && currentTarget.value === authorized.value) return saved
    } catch (error) {
      if (signal.aborted) return
      failure.value = error
      if (knownRejection(error)) reject(error)
      else {
        unknown.value = submitted
        message.value = storageFailure(error, 'unknown') ?? 'draftUnknown'
      }
    } finally {
      busy.value = false
    }
  }
  async function verify() {
    const submitted = unknown.value
    if (!submitted || busy.value || !sameLibrary.value || !currentTarget.value) return
    busy.value = true
    const service = equipmentSetupService(owner.client, currentTarget.value)
    try {
      const editing = original && !copying.value
      const record = await readBack(service, editing ? original.id : undefined, failure.value, submitted.name, signal)
      if (signal.aborted) return
      message.value = !record ? 'setupNoMatch'
        : (!editing || record.row_version > original.row_version)
          && !Object.keys(setupChanges(submitted, setupInput(setupDraft(record)))).length ? 'draftMatch' : 'differentRecord'
    } catch (error) {
      message.value = error instanceof ApiError && error.status === 404 ? 'absentUnconfirmed' : 'verifyFailed'
    } finally {
      busy.value = false
    }
  }
  return { issues: members.issues, retryMembers: members.retry, draft, dirty, busy, copying, locked, blocked, memberErrors, fields, failure, message,
    connected, sameLibrary, currentTarget, authorized, requiresCopy, conflict, unknown,
    copy, choose, remove, move, save, verify, resume }
}
