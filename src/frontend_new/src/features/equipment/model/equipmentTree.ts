import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import { kinds } from './equipmentFields'
import type { Device, EquipmentSetup, Page, SetupDetail } from './types'

export const groups = ['combinations', ...kinds] as const
export type Group = typeof groups[number]
const icons = {
  camera: 'icon-[lucide--camera]',
  primary_optics: 'icon-[lucide--box]',
  optical_accessory: 'icon-[lucide--puzzle]',
  filter: 'icon-[lucide--circle]',
  other: 'icon-[lucide--layers]',
} as const

export type EquipmentEntry = TreeEntry<{
  group: Group
  profile?: Device | EquipmentSetup
  parentSetupId?: number
  deviceId?: number
  setupId?: number
  count?: number
  more?: boolean
  retrySetup?: number
}>

export interface Section {
  group: Group
  page?: Page<Device | EquipmentSetup>
  loading: boolean
  error?: unknown
}

function deviceEntry(parent: string, device: Device, parentSetupId?: number): EquipmentEntry {
  const { id, name, equipment_type } = device
  return { key: parent + '/' + id, label: name, type: 'node', icon: icons[equipment_type],
    data: { group: equipment_type, deviceId: id, profile: device, parentSetupId } }
}

export function equipmentTree(
  sections: Section[], label: (key: string) => string,
  members: (id: number) => SetupDetail | 'failed' | undefined,
): EquipmentEntry {
  function setupEntry(setup: EquipmentSetup): EquipmentEntry {
    const key = 'combinations/' + setup.id
    const detail = members(setup.id)
    const { primary_optics, accessories, filters, others } = setup.summary
    const count = 1 + Number(primary_optics !== null) + accessories.length + filters.length + others.length
    const failed = detail === 'failed'
    // A setup always has a camera. Keep its disclosure arrow while the ID-bearing detail is deferred.
    const children: EquipmentEntry[] = detail && !failed
      ? detail.components.map(member => deviceEntry(key, member.equipment, setup.id))
      : [{ key: key + '/pending', type: 'node', icon: '', label: label(failed ? 'retry' : 'loading'),
          data: { group: 'combinations', retrySetup: failed ? setup.id : undefined } }]
    return { key, label: setup.name, type: 'folder', icon: 'icon-[lucide--folder]', children,
      data: { group: 'combinations', setupId: setup.id, profile: setup, count } }
  }

  const children = sections.map(({ group, page, loading }): EquipmentEntry => {
    const rows = page?.items.map(item => 'equipment_type' in item ? deviceEntry(group, item) : setupEntry(item)) ?? []
    if (page?.next_cursor) rows.push({ key: group + '/more', label: label(loading ? 'loading' : 'loadMore'),
      type: 'node', icon: '', data: { group, more: true } })
    return { key: group, type: 'folder', icon: 'icon-[lucide--folder]', label: label(group),
      data: { group, count: page?.total }, children: rows }
  })
  return { key: 'equipment', label: label('devices'), type: 'folder', icon: '', children }
}
