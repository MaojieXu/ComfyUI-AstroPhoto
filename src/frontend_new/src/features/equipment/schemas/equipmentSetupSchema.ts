import { isRecord } from '@/api/errors'
import { kinds } from '../model/equipmentFields'
import type { EquipmentSetup, SetupDetail } from '../model/types'
import { base, detail, isId, parseDevice } from './equipmentSchema'

function names(data: unknown) {
  return Array.isArray(data) && data.every(name => typeof name === 'string')
}

function reasons(data: unknown): data is unknown[] {
  return Array.isArray(data) && data.every(item => isRecord(item) && typeof item.code === 'string'
    && (item.equipment_id === null || isId(item.equipment_id)))
}

function isSetup(data: unknown): data is EquipmentSetup {
  if (!base(data) || !isRecord(data.summary) || !isRecord(data.availability)) return false
  const { camera, primary_optics, accessories, filters, others } = data.summary
  const { available, blockers, warnings } = data.availability
  return typeof camera === 'string' && (primary_optics === null || typeof primary_optics === 'string')
    && names(accessories) && names(filters) && names(others)
    && reasons(blockers) && reasons(warnings) && available === (blockers.length === 0)
}

export function parseSetup(data: unknown) {
  if (!isSetup(data)) throw new TypeError('Invalid equipment setup')
  return data
}

export function parseSetupDetail(data: unknown): SetupDetail {
  if (!isRecord(data) || !detail(data) || !isSetup(data) || !Array.isArray(data.components))
    throw new TypeError('Invalid setup detail')
  const seen = new Set<number>()
  const components = data.components.map(item => {
    if (!isRecord(item)) throw new TypeError('Invalid member')
    const equipment = parseDevice(item.equipment)
    if (seen.has(equipment.id) || item.role !== equipment.equipment_type || typeof item.position !== 'number')
      throw new TypeError('Invalid member role or identity')
    seen.add(equipment.id)
    return { role: equipment.equipment_type, position: item.position, equipment }
  })
  const { camera, primary_optics, accessories, filters, others } = data.summary
  const groups = [[camera], primary_optics === null ? [] : [primary_optics], accessories, filters, others]
  let index = 0
  groups.forEach((group, i) => group.forEach((name, position) => {
    const member = components[index++]
    if (member?.role !== kinds[i] || member.position !== position || member.equipment.name !== name)
      throw new TypeError('Inconsistent setup summary')
  }))
  if (index !== components.length) throw new TypeError('Unexpected member')
  return { ...data, components }
}
