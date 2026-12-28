import { ref, watch, type Ref } from 'vue'
import type { ImportInput, ImportPlanResponse, MediaType } from '@/api/media/mediaTypes'

export function useAssetImportDetails(
  mediaType: Ref<MediaType>,
  plan: Ref<ImportPlanResponse | undefined>,
  appendTarget?: ImportInput['append_to'],
) {
  const name = ref('')
  const itemNames = ref<Record<number, string>>({})
  const frameType = ref<string>()
  const role = ref('capture')
  const targetName = ref('')
  const capturedAt = ref('')
  const notes = ref('')
  const exposure = ref('')
  const gain = ref('')
  const offset = ref('')
  const iso = ref('')
  const temperature = ref('')
  const bin = ref('')
  const focalLength = ref('')
  const fNumber = ref('')
  const cameraId = ref<number>()
  const primaryOpticsId = ref<number>()
  const equipmentSetupId = ref<number>()
  const filterId = ref<number>()
  const isCalibrated = ref<boolean | null | undefined>()
  const isHistoricalCapture = ref(false)
  const shouldKeepDuplicates = ref(false)
  const numericFields = [
    ['exposure_s', exposure], ['gain', gain], ['offset', offset], ['iso', iso],
    ['temperature_c', temperature], ['bin', bin], ['focal_length_mm', focalLength], ['f_number', fNumber],
  ] as const
  let prefillLoaded = false
  let prefilled: ImportPlanResponse['initial_values']
  let prefilledLocalTime = ''
  const planEdited = ref(false)

  watch([
    name, frameType, role, targetName, capturedAt, notes, exposure, gain, offset, iso, temperature, bin,
    focalLength, fNumber, cameraId, primaryOpticsId, equipmentSetupId, filterId, isCalibrated, shouldKeepDuplicates, isHistoricalCapture,
  ], () => {
    if (plan.value) planEdited.value = true
  }, { flush: 'sync' })

  function buildImportInput(importSource: ImportInput['source'], shouldIncludeNames: boolean): ImportInput {
    const importInput: ImportInput = {
      media_type: mediaType.value,
      source: importSource,
      order: importSource.kind === 'plan' || importSource.kind === 'images' || importSource.kind === 'uploads' ? 'explicit' : 'natural',
      keep_duplicates: shouldKeepDuplicates.value,
    }
    if (appendTarget) return {
      ...importInput, append_to: appendTarget,
      ...(importSource.kind === 'plan' && typeof isCalibrated.value === 'boolean' ? { is_calibrated: isCalibrated.value } : {}),
    }
    if (isHistoricalCapture.value) importInput.historical = true
    if (shouldIncludeNames && mediaType.value === 'sequence' && importSource.kind === 'plan') {
      const sequenceUnits = [...new Map(plan.value?.items.map(importItem => [importItem.unit_index, importItem])).values()]
      if (sequenceUnits.length > 1) {
        importInput.sequence_names = sequenceUnits.map((sequenceUnit, unitPosition) => ({
          unit_index: sequenceUnit.unit_index,
          name: (unitPosition === 0 ? name.value : itemNames.value[sequenceUnit.unit_index])?.trim() || sequenceUnit.asset_name,
        }))
      } else if (name.value.trim()) importInput.name = name.value.trim()
    }
    if (shouldIncludeNames && mediaType.value !== 'sequence' && importSource.kind === 'plan') {
      const names = importSource.indices.flatMap(sourceIndex => {
        const text = itemNames.value[sourceIndex]?.trim()
        return text ? [{ source_index: sourceIndex, name: text }] : []
      })
      if (names.length) importInput.names = names
    }
    if (frameType.value) importInput.frame_type = frameType.value as ImportInput['frame_type']
    else if (prefilled?.frame_type !== undefined) importInput.frame_type = null
    if (notes.value.trim()) importInput.notes = notes.value.trim()
    else if (prefilled?.notes !== undefined) importInput.notes = null
    importInput.role = role.value as ImportInput['role']
    const captureFields: NonNullable<ImportInput['capture_fields']> = {}
    if (targetName.value.trim()) captureFields.target = targetName.value.trim()
    else if (prefilled?.capture_fields?.target !== undefined) captureFields.target = null
    const originalTime = prefilled?.capture_fields?.captured_at
    // A second-resolution local input loses fractional seconds and can be ambiguous at DST transitions.
    if (originalTime && capturedAt.value === prefilledLocalTime) captureFields.captured_at = originalTime
    else if (capturedAt.value) captureFields.captured_at = new Date(capturedAt.value).toISOString()
    else if (originalTime !== undefined) captureFields.captured_at = null
    for (const [key, captureField] of numericFields) {
      const raw = captureField.value
      if (raw.trim()) {
        const number = Number(raw)
        if (Number.isFinite(number)) captureFields[key] = number
      } else if (prefilled?.capture_fields?.[key] !== undefined) captureFields[key] = null
    }
    if (Object.keys(captureFields).length) importInput.capture_fields = captureFields
    if (!equipmentSetupId.value) {
      if (cameraId.value) importInput.camera_id = cameraId.value
      else if (prefilled?.camera_id !== undefined) importInput.camera_id = null
      if (primaryOpticsId.value) importInput.primary_optics_id = primaryOpticsId.value
      else if (prefilled?.primary_optics_id !== undefined) importInput.primary_optics_id = null
    }
    if (equipmentSetupId.value) importInput.equipment_setup_id = equipmentSetupId.value
    else if (prefilled?.equipment_setup_id !== undefined) importInput.equipment_setup_id = null
    if (filterId.value) importInput.filter_id = filterId.value
    else if (prefilled?.filter_id !== undefined) importInput.filter_id = null
    if (isCalibrated.value !== undefined) importInput.is_calibrated = isCalibrated.value
    else if (prefilled?.is_calibrated !== undefined) importInput.is_calibrated = null
    return importInput
  }

  function setItemName(sourceIndex: number, itemName: string | number | undefined) {
    itemNames.value[sourceIndex] = String(itemName ?? '')
    planEdited.value = true
  }

  function applyPrefill(importPlan: ImportPlanResponse) {
    if (prefillLoaded || appendTarget || importPlan.state === 'checking') return
    // The backend projects these values separately from the request it will commit.
    prefillLoaded = true
    loadFields(importPlan.initial_values)
  }

  function loadFields(initial: ImportPlanResponse['initial_values']) {
    prefilled = initial
    if (!initial) {
      role.value = 'unknown'
      return
    }
    if (initial.frame_type !== undefined) frameType.value = initial.frame_type ?? ''
    isHistoricalCapture.value = initial.historical === true
    role.value = initial.role ?? 'unknown'
    if (initial.notes !== undefined) notes.value = initial.notes ?? ''
    if (initial.capture_fields) {
      if (initial.capture_fields.target !== undefined) targetName.value = initial.capture_fields.target ?? ''
      if (initial.capture_fields.captured_at !== undefined) {
        const captured = initial.capture_fields.captured_at
        if (captured) {
          const date = new Date(captured)
          capturedAt.value = Number.isFinite(date.getTime())
            ? new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)
            : ''
        } else capturedAt.value = ''
        prefilledLocalTime = capturedAt.value
      }
      for (const [fieldName, captureField] of numericFields) {
        const fieldValue = initial.capture_fields[fieldName]
        if (fieldValue !== undefined) captureField.value = fieldValue === null ? '' : String(fieldValue)
      }
    }
    if (initial.camera_id !== undefined) cameraId.value = initial.camera_id ?? undefined
    if (initial.primary_optics_id !== undefined) primaryOpticsId.value = initial.primary_optics_id ?? undefined
    if (initial.equipment_setup_id !== undefined) equipmentSetupId.value = initial.equipment_setup_id ?? undefined
    if (initial.filter_id !== undefined) filterId.value = initial.filter_id ?? undefined
    if (initial.is_calibrated !== undefined) isCalibrated.value = initial.is_calibrated
  }

  return {
    buildImportInput, applyPrefill, loadFields, planEdited,
    fields: {
      name, frameType, role, targetName, capturedAt, notes, exposure, gain, offset, iso, temperature, bin,
      focalLength, fNumber, cameraId, primaryOpticsId, equipmentSetupId, filterId, isCalibrated,
      shouldKeepDuplicates, isHistoricalCapture, itemNames, setItemName,
    },
  }
}
