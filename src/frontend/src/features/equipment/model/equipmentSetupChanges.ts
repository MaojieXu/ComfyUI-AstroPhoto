import type { Device, SetupDetail, SetupInput } from './types'
import { kinds, type DeviceKind } from './equipmentFields'

export type SetupDraft = { name: string; notes: string; members: Device[] }
export const memberFields = {
  camera: 'camera_id', primary_optics: 'primary_optics_id', optical_accessory: 'optical_accessory_ids',
  filter: 'filter_ids', other: 'other_ids',
} as const
export function single(kind: DeviceKind) {
  return kind === 'camera' || kind === 'primary_optics'
}

export function setupDraft(source?: SetupDetail): SetupDraft {
  return { name: source?.name ?? '', notes: source?.notes ?? '',
    members: source?.components.map(item => item.equipment) ?? [] }
}

export function setupInput(draft: SetupDraft): Required<SetupInput> {
  const ids = (role: DeviceKind) => draft.members.filter(d => d.equipment_type === role).map(d => d.id)
  return {
    name: draft.name.trim(), notes: draft.notes.trim() || null, camera_id: ids('camera')[0] ?? 0,
    primary_optics_id: ids('primary_optics')[0] ?? null, optical_accessory_ids: ids('optical_accessory'),
    filter_ids: ids('filter'), other_ids: ids('other'),
  }
}

export function setupChanges(next: Required<SetupInput>, before: Required<SetupInput>) {
  const changes: Partial<SetupInput> = {}
  if (next.name !== before.name) changes.name = next.name
  if (next.notes !== before.notes) changes.notes = next.notes
  if (next.camera_id !== before.camera_id) changes.camera_id = next.camera_id
  if (next.primary_optics_id !== before.primary_optics_id) changes.primary_optics_id = next.primary_optics_id
  for (const key of ['optical_accessory_ids', 'filter_ids', 'other_ids'] as const) {
    const previous = before[key]
    const values = next[key]
    const same = key === 'optical_accessory_ids'
      ? values.every((id, i) => id === previous[i])
      : values.every(id => previous.includes(id))
    if (!same || values.length !== previous.length) changes[key] = values
  }
  return changes
}

export function coreChanged(changes: Partial<SetupInput>) {
  return 'camera_id' in changes || 'primary_optics_id' in changes || 'optical_accessory_ids' in changes
}

export function validateMembers(members: Device[], original?: SetupDetail) {
  const errors: Partial<Record<DeviceKind, string>> = {}
  const seen = new Set<number>()
  for (const kind of kinds) {
    const items = members.filter(member => member.equipment_type === kind)
    if (!items.length && kind === 'camera') errors.camera = 'fieldRequired'
    if (single(kind) && items.length > 1) errors[kind] = 'invalidField'
    for (const item of items) {
      if (seen.has(item.id)) errors[kind] = 'duplicateMember'
      seen.add(item.id)
      if (item.status === 'inactive' && !original?.components.some(c => c.role === kind && c.equipment.id === item.id))
        errors[kind] = 'inactiveMember'
    }
  }
  return errors
}
