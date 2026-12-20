import { computed, ref, shallowRef, toRaw, type Ref } from 'vue'
import { useDraftGuard } from '@/runtime/composables/useDraftGuard'
import { ApiError } from '@/api/errors'
import type { AssetDetail, Owner, StorageTarget, Sync } from '../model/types'
import { extraFields } from '../model/captureFields'
import { assetService } from '../services/assetService'
import type { useAssetDetail } from './useAssetDetail'
import { useAssetEquipmentEdit } from './useAssetEquipmentEdit'

export function useAssetEdit(
  owner: Owner, sync: Sync, active: Ref<boolean>, selectedInstance: Ref<string | undefined>,
  { selectedId, detail, acceptDetail }: ReturnType<typeof useAssetDetail>,
) {
  const editing = ref(false)
  const equipment = useAssetEquipmentEdit(owner, sync, computed(() => active.value && editing.value))
  const saving = ref(false)
  const saveError = ref<unknown>()
  const draft = ref<Record<string, unknown>>({})
  const canEdit = computed(() => !!owner.availableStorageTarget('asset_edit'))

  type Draft = Record<string, unknown>
  const editBasis = shallowRef<{
    id: number
    version: number
    target: StorageTarget
    fields: Draft
    guard: ReturnType<typeof useDraftGuard<Draft>>
  }>()
  const needsResume = computed(() => {
    const target = owner.availableStorageTarget('asset_edit')
    return editing.value && !!target && !!editBasis.value && editBasis.value.target !== target
  })
  const editIssue = computed(() => {
    const basis = editBasis.value
    if (!editing.value || !basis) return undefined
    const receipt = basis.guard.receipt.value
    if (receipt.kind === 'unknown') return 'draftUnknown'
    if (receipt.kind === 'rejected' && receipt.error instanceof ApiError && receipt.error.code === 'REVISION_CONFLICT') return 'draftConflict'
    if (needsResume.value) return detail.value.phase === 'ready' && detail.value.data.row_version !== basis.version
      ? 'draftConflict' : 'draftRestart'
    return undefined
  })
  const canSave = computed(() => editing.value && canEdit.value && !saving.value && !editIssue.value && !equipment.blocked
    && detail.value.phase === 'ready' && detail.value.data.id === selectedId.value)
  function resumeEdit() {
    const basis = editBasis.value
    const target = owner.availableStorageTarget('asset_edit')
    if (!basis || !target || editIssue.value !== 'draftRestart' || !basis.guard.resume()) return false
    editBasis.value = { ...basis, target }
    return true
  }

  function setField(key: string, value: unknown) {
    if (editing.value && !saving.value) draft.value[key] = value
  }

  const latest = shallowRef<AssetDetail>()
  const dirty = computed(() => equipment.dirty || Object.entries(draft.value).some(([key, value]) =>
    value !== editBasis.value?.fields[key]))
  async function compareLatest() {
    const basis = editBasis.value
    const target = owner.availableStorageTarget('assets')
    if (!basis || saving.value || target?.instanceId !== basis.target.instanceId) return
    saving.value = true
    latest.value = undefined
    try {
      const fresh = await assetService(owner.client, target).detail(basis.id)
      if (editBasis.value !== basis || owner.availableStorageTarget('assets') !== target || fresh.id !== basis.id) return
      acceptDetail(fresh)
      latest.value = fresh
      saveError.value = undefined
    } catch (cause) {
      if (editBasis.value === basis) saveError.value = cause
    } finally {
      saving.value = false
    }
  }

  function continueEditing() {
    const basis = editBasis.value
    const fresh = latest.value
    if (!basis || !fresh || saving.value || detail.value.phase !== 'ready' || fresh.id !== selectedId.value
      || detail.value.data.row_version !== fresh.row_version || owner.availableStorageTarget('asset_edit')?.instanceId !== basis.target.instanceId) return
    const changed = Object.entries(draft.value).filter(([key, value]) => value !== basis.fields[key])
    const selection = equipment.dirty ? { ...equipment.selection } : undefined
    const historical = equipment.historical
    edit(true)
    if (editBasis.value === basis) return
    for (const [key, value] of changed) draft.value[key] = value
    if (selection) {
      equipment.selection = selection
      equipment.historical = historical
    }
  }

  function clearEdit() {
    latest.value = undefined
    editing.value = false
    editBasis.value = undefined
    draft.value = {}
    equipment.reset()
    saveError.value = undefined
  }

  function edit(reconciling = false) {
    const bound = owner.availableStorageTarget('asset_edit')
    if (!bound || bound.instanceId !== selectedInstance.value || (!reconciling && needsResume.value) || detail.value.phase !== 'ready'
      || saving.value || selectedId.value !== detail.value.data.id) return
    const current = detail.value.data
    latest.value = undefined
    equipment.reset(current)
    draft.value = {
      name: current.name,
      notes: current.notes ?? '',
      frame_type: current.frame_type ?? '',
      role: current.role,
      is_calibrated: current.is_calibrated === null ? 'undeclared' : current.is_calibrated ? 'calibrated' : 'uncalibrated',
      ...current.capture_fields,
    }
    const revision = { id: current.id, version: current.row_version, target: bound }
    const guard = useDraftGuard<Draft>(revision, () => {
      const target = owner.availableStorageTarget('asset_edit')
      if (!target || detail.value.phase !== 'ready' || selectedId.value !== detail.value.data.id) return
      // Keep same-session edits pinned to their opening version. Reconnects must verify the fresh read before resuming.
      const version = target === editBasis.value?.target ? revision.version : detail.value.data.row_version
      return { target, id: detail.value.data.id, version }
    })
    editBasis.value = { ...revision, fields: { ...draft.value }, guard }
    editing.value = true
    saveError.value = undefined
  }

  async function save() {
    const basis = editBasis.value
    if (!canSave.value || !basis || selectedId.value !== basis.id || owner.availableStorageTarget('asset_edit') !== basis.target
      || basis.target.instanceId !== selectedInstance.value) return
    const captured: Record<string, unknown> = {}
    const numericFields = ['exposure_s', ...extraFields.map(([key]) => key)]
    for (const key of ['target', 'captured_at', ...numericFields]) {
      const value = draft.value[key]
      if (value === undefined || value === basis.fields[key]) continue
      if (value === '') captured[key] = null
      else if (numericFields.includes(key)) captured[key] = Number(value)
      else captured[key] = value
    }
    const rawState = draft.value.is_calibrated
    const changes: Record<string, unknown> = {
      ...toRaw(equipment.patch),
      name: draft.value.name,
      notes: draft.value.notes || null,
      frame_type: draft.value.frame_type || null,
      role: draft.value.role,
      is_calibrated: rawState === 'undeclared' ? null : rawState === 'calibrated',
      capture_fields: captured,
    }
    for (const key of ['name', 'notes', 'frame_type', 'role', 'is_calibrated']) if (draft.value[key] === basis.fields[key]) delete changes[key]
    if (!Object.keys(captured).length) delete changes.capture_fields
    if (!Object.keys(changes).length) return clearEdit()
    saving.value = true
    saveError.value = undefined
    try {
      let updated: AssetDetail | undefined
      const ok = await basis.guard.submit(changes, async ({ target, id, version }, submitted) => {
        updated = await assetService(owner.client, target).update(id, version, submitted)
      })
      if (editBasis.value !== basis || selectedId.value !== basis.id) return
      if (!ok || !updated) {
        const receipt = basis.guard.receipt.value
        if (receipt.kind === 'rejected' || receipt.kind === 'unknown') saveError.value = receipt.error
        return
      }
      if (owner.availableStorageTarget('asset_edit') !== basis.target) return
      acceptDetail(updated)
      clearEdit()
      sync.invalidateScope('library')
      if (changes.equipment_basis) sync.invalidateScope('equipment')
    } catch (error) {
      if (editBasis.value === basis) saveError.value = error
    } finally {
      saving.value = false
    }
  }

  return { editing, latest, dirty, compareLatest, continueEditing, saving, saveError, canEdit, canSave, editIssue, edit, draft, setField, equipment, save, clearEdit, resumeEdit }
}
