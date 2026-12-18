import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import { specifications, type DeviceKind } from './deviceSpecifications'
import type { Device, Train } from './types'

export const kinds = Object.keys(specifications) as DeviceKind[]
export const groups = ['combinations', ...kinds] as const
type Group = typeof groups[number]
const icons = {
  camera: 'icon-[lucide--camera]',
  primary_optics: 'icon-[lucide--box]',
  optical_accessory: 'icon-[lucide--puzzle]',
  filter: 'icon-[lucide--circle]',
  other: 'icon-[lucide--layers]',
} satisfies Record<DeviceKind, string>

export type EquipmentEntry = TreeEntry<{
  group: Group
  deviceId?: string
  train?: Train
  count?: number
}>

export function trainMembers(train: Train) {
  const members: { id: string; kind: DeviceKind; name: string }[] = []
  const { summary } = train
  if (train.camera_id) members.push({ id: train.camera_id, kind: 'camera', name: summary.camera! })
  if (train.primary_optics_id) members.push({ id: train.primary_optics_id, kind: 'primary_optics', name: summary.primary_optics! })
  if (train.accessory_id) members.push({ id: train.accessory_id, kind: 'optical_accessory', name: summary.accessories[0] })
  train.filter_ids.forEach((id, i) => members.push({ id, kind: 'filter', name: summary.filters[i] }))
  train.other_ids.forEach((id, i) => members.push({ id, kind: 'other', name: summary.others[i] }))
  return members
}

function deviceEntry(parent: string, id: string, name: string, kind: DeviceKind): EquipmentEntry {
  return { key: parent + '/' + id, label: name, type: 'node', icon: icons[kind], data: { group: kind, deviceId: id } }
}

function trainEntry(train: Train): EquipmentEntry {
  const key = 'combinations/' + train.id
  const children = trainMembers(train).map(member => deviceEntry(key, member.id, member.name, member.kind))
  return {
    key, label: train.name, type: 'folder', icon: 'icon-[lucide--folder]', children,
    data: { group: 'combinations', train, count: children.length },
  }
}

export function equipmentTree(
  devices: Device[], trains: Train[], filters: Record<string, boolean>,
  label: (key: string) => string, alphabetical: boolean, searching: boolean,
  deviceReady: boolean, trainReady: boolean,
): EquipmentEntry {
  const children: EquipmentEntry[] = []
  for (const group of groups) {
    if (!filters[group]) continue
    const ready = group === 'combinations' ? trainReady : deviceReady
    const rows = group === 'combinations' ? [...trains] : devices.filter(row => row.equipment_type === group)
    if (searching && !rows.length) continue
    if (alphabetical) rows.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }))
    children.push({
      key: group, type: 'folder', icon: 'icon-[lucide--folder]', label: label(group),
      data: { group, count: ready ? rows.length : undefined },
      children: rows.map(row => 'equipment_type' in row
        ? deviceEntry(group, row.id, row.name, row.equipment_type)
        : trainEntry(row)),
    })
  }
  return { key: 'equipment', label: label('devices'), type: 'folder', icon: '', children }
}
