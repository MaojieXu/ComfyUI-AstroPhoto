import { isRecord } from '@/api/errors'
import type { EquipmentOption } from '../services/assetEquipmentOptions'

function positive(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value > 0
}

export function deviceVersion(device: EquipmentOption) {
  if ('row_version' in device && positive(device.row_version))
    return { id: device.id, row_version: device.row_version }
}

export function parseAssetSetup(value: unknown, id: number) {
  if (!isRecord(value) || value.id !== id || !positive(value.row_version)
    || (value.status !== 'active' && value.status !== 'inactive') || !Array.isArray(value.components))
    throw new TypeError('Invalid asset equipment setup')
  const seen = new Set<number>()
  const members = value.components.map((component: unknown) => {
    if (!isRecord(component) || !isRecord(component.equipment)) throw new TypeError('Invalid setup member')
    const { id, equipment_type, name, product_name, row_version, status } = component.equipment
    if (!positive(id) || seen.has(id) || !positive(row_version) || typeof name !== 'string' || typeof product_name !== 'string'
      || (status !== 'active' && status !== 'inactive') || equipment_type !== component.role
      || (equipment_type !== 'camera' && equipment_type !== 'primary_optics' && equipment_type !== 'optical_accessory'
        && equipment_type !== 'filter' && equipment_type !== 'other'))
      throw new TypeError('Invalid setup equipment')
    seen.add(id)
    return { id, name, product_name, status, row_version, equipment_type } as const
  })
  if (members.filter(item => item.equipment_type === 'camera').length !== 1
    || members.filter(item => item.equipment_type === 'primary_optics').length > 1)
    throw new TypeError('Invalid setup optics')
  return { id, members, row_version: value.row_version, status: value.status }
}
