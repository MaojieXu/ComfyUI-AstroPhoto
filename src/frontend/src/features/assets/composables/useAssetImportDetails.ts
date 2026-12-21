import { ref, watch, type Ref } from 'vue'
import type { ImportInput, ImportPlan, MediaType } from '@/api/media/mediaTypes'

export function useAssetImportDetails(
  mediaType: Ref<MediaType>,
  plan: Ref<ImportPlan | undefined>,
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
  const historical = ref(false)
  const keepDuplicates = ref(false)
  const numericFields = [
    ['exposure_s', exposure], ['gain', gain], ['offset', offset], ['iso', iso],
    ['temperature_c', temperature], ['bin', bin], ['focal_length_mm', focalLength], ['f_number', fNumber],
  ] as const
  let prefillLoaded = false
  let prefilled: ImportPlan['initial_values']
  let prefilledLocalTime = ''
  const planEdited = ref(false)

  watch([
    name, frameType, role, targetName, capturedAt, notes, exposure, gain, offset, iso, temperature, bin,
    focalLength, fNumber, cameraId, primaryOpticsId, equipmentSetupId, filterId, isCalibrated, keepDuplicates, historical,
  ], () => {
    if (plan.value) planEdited.value = true
  }, { flush: 'sync' })

  function input(source: ImportInput['source'], includeNames: boolean): ImportInput {
    const value: ImportInput = {
      media_type: mediaType.value,
      source,
      order: source.kind === 'plan' || source.kind === 'images' || source.kind === 'uploads' ? 'explicit' : 'natural',
      keep_duplicates: keepDuplicates.value,
    }
    if (appendTarget) return {
      ...value, append_to: appendTarget,
      ...(source.kind === 'plan' && typeof isCalibrated.value === 'boolean' ? { is_calibrated: isCalibrated.value } : {}),
    }
    if (historical.value) value.historical = true
    if (includeNames && mediaType.value === 'sequence' && name.value.trim()) value.name = name.value.trim()
    if (includeNames && mediaType.value !== 'sequence' && source.kind === 'plan') {
      const names = source.indices.flatMap(source_index => {
        const text = itemNames.value[source_index]?.trim()
        return text ? [{ source_index, name: text }] : []
      })
      if (names.length) value.names = names
    }
    if (frameType.value) value.frame_type = frameType.value as ImportInput['frame_type']
    else if (prefilled?.frame_type !== undefined) value.frame_type = null
    if (notes.value.trim()) value.notes = notes.value.trim()
    else if (prefilled?.notes !== undefined) value.notes = null
    value.role = role.value as ImportInput['role']
    const capture_fields: NonNullable<ImportInput['capture_fields']> = {}
    if (targetName.value.trim()) capture_fields.target = targetName.value.trim()
    else if (prefilled?.capture_fields?.target !== undefined) capture_fields.target = null
    const originalTime = prefilled?.capture_fields?.captured_at
    // A second-resolution local input loses fractional seconds and can be ambiguous at DST transitions.
    if (originalTime && capturedAt.value === prefilledLocalTime) capture_fields.captured_at = originalTime
    else if (capturedAt.value) capture_fields.captured_at = new Date(capturedAt.value).toISOString()
    else if (originalTime !== undefined) capture_fields.captured_at = null
    for (const [key, field] of numericFields) {
      const raw = field.value
      if (raw.trim()) {
        const number = Number(raw)
        if (Number.isFinite(number)) capture_fields[key] = number
      } else if (prefilled?.capture_fields?.[key] !== undefined) capture_fields[key] = null
    }
    if (Object.keys(capture_fields).length) value.capture_fields = capture_fields
    if (!equipmentSetupId.value) {
      if (cameraId.value) value.camera_id = cameraId.value
      else if (prefilled?.camera_id !== undefined) value.camera_id = null
      if (primaryOpticsId.value) value.primary_optics_id = primaryOpticsId.value
      else if (prefilled?.primary_optics_id !== undefined) value.primary_optics_id = null
    }
    if (equipmentSetupId.value) value.equipment_setup_id = equipmentSetupId.value
    else if (prefilled?.equipment_setup_id !== undefined) value.equipment_setup_id = null
    if (filterId.value) value.filter_id = filterId.value
    else if (prefilled?.filter_id !== undefined) value.filter_id = null
    if (isCalibrated.value !== undefined) value.is_calibrated = isCalibrated.value
    else if (prefilled?.is_calibrated !== undefined) value.is_calibrated = null
    return value
  }

  function setItemName(index: number, value: string | number | undefined) {
    itemNames.value[index] = String(value ?? '')
    planEdited.value = true
  }

  function applyPrefill(value: ImportPlan) {
    if (prefillLoaded || appendTarget || value.state === 'checking') return
    // The backend projects these values separately from the request it will commit.
    prefillLoaded = true
    loadFields(value.initial_values)
  }

  function loadFields(initial: ImportPlan['initial_values']) {
    prefilled = initial
    if (!initial) {
      role.value = 'unknown'
      return
    }
    if (initial.frame_type !== undefined) frameType.value = initial.frame_type ?? ''
    historical.value = initial.historical === true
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
      for (const [source, field] of numericFields) {
        const fieldValue = initial.capture_fields[source]
        if (fieldValue !== undefined) field.value = fieldValue === null ? '' : String(fieldValue)
      }
    }
    if (initial.camera_id !== undefined) cameraId.value = initial.camera_id ?? undefined
    if (initial.primary_optics_id !== undefined) primaryOpticsId.value = initial.primary_optics_id ?? undefined
    if (initial.equipment_setup_id !== undefined) equipmentSetupId.value = initial.equipment_setup_id ?? undefined
    if (initial.filter_id !== undefined) filterId.value = initial.filter_id ?? undefined
    if (initial.is_calibrated !== undefined) isCalibrated.value = initial.is_calibrated
  }

  return {
    input, applyPrefill, loadFields, planEdited,
    fields: {
      name, frameType, role, targetName, capturedAt, notes, exposure, gain, offset, iso, temperature, bin,
      focalLength, fNumber, cameraId, primaryOpticsId, equipmentSetupId, filterId, isCalibrated,
      keepDuplicates, historical, itemNames, setItemName,
    },
  }
}
