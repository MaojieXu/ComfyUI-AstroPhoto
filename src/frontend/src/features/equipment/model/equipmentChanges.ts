import { limits, type DeviceKind, type Pattern } from './equipmentFields'
import type { DeviceDetail, DeviceInput } from './types'

export interface Draft {
  name: string
  product_name: string
  notes: string | null
  equipment_type: DeviceKind
  cfa_pattern: Pattern | null
}
export type FieldErrors = Partial<Record<keyof Draft, string>>

export function editable(kind: DeviceKind, device?: DeviceDetail): Draft {
  return { name: device?.name ?? '', product_name: device?.product_name ?? '', notes: device?.notes ?? null,
    equipment_type: kind, cfa_pattern: device?.specifications.cfa_pattern ?? null }
}

export function validate(value: Draft) {
  const errors: FieldErrors = {}
  for (const key of ['name', 'product_name', 'notes'] as const) {
    const text = value[key] ?? ''
    if (key !== 'notes' && !text) errors[key] = 'fieldRequired'
    else if (Array.from(text).length > limits[key]) errors[key] = 'tooLong'
    else if (key !== 'notes' && /[\r\n]/.test(text)) errors[key] = 'invalidField'
  }
  return errors
}

export function createInput(draft: Draft): DeviceInput {
  const { name, product_name, equipment_type, notes, cfa_pattern } = draft
  return { name, product_name, equipment_type, notes,
    ...(equipment_type === 'camera' && cfa_pattern ? { specifications: { cfa_pattern } } : {}) }
}

export function changedFields(value: Draft, original: Draft) {
  const changes: Partial<DeviceInput> = {}
  if (value.equipment_type !== original.equipment_type) changes.equipment_type = value.equipment_type
  if (value.name !== original.name) changes.name = value.name
  if (value.product_name !== original.product_name) changes.product_name = value.product_name
  if (value.notes !== original.notes) changes.notes = value.notes
  if (value.equipment_type === 'camera' && value.cfa_pattern !== original.cfa_pattern)
    changes.specifications = { cfa_pattern: value.cfa_pattern }
  return changes
}
