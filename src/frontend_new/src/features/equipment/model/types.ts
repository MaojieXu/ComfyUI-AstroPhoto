import type { RequestTarget } from '@/api/types'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import type { DeviceKind, Pattern } from './equipmentFields'

export type StorageTarget = Extract<RequestTarget, { scope: 'storage' }>
export type Owner = ReturnType<typeof useRuntimeStatus>
export type Sync = ReturnType<typeof useRuntimeSync>
export type Status = 'active' | 'inactive'

interface Base {
  id: number
  name: string
  status: Status
  row_version: number
}

export interface Detail {
  notes: string | null
  created_at_utc: string
  updated_at_utc: string
  has_capture_references: boolean
}

export interface Device extends Base {
  equipment_type: DeviceKind
  product_name: string
}
export interface DeviceDetail extends Device, Detail {
  specifications: { cfa_pattern?: Pattern }
  type_change_allowed: boolean
  usage_summary: { id: number; name: string }[]
}
export interface DeviceInput {
  equipment_type: DeviceKind
  product_name: string
  name: string
  notes?: string | null
  specifications?: { cfa_pattern?: Pattern | null }
}

interface Reason { code: string; equipment_id: number | null }
export interface EquipmentSetup extends Base {
  summary: {
    camera: string
    primary_optics: string | null
    accessories: string[]
    filters: string[]
    others: string[]
  }
  availability: { available: boolean; blockers: Reason[]; warnings: Reason[] }
}
export interface SetupDetail extends EquipmentSetup, Detail {
  components: { role: DeviceKind; position: number; equipment: Device }[]
}
export interface SetupInput {
  name: string
  camera_id: number
  notes?: string | null
  primary_optics_id?: number | null
  optical_accessory_ids?: number[]
  filter_ids?: number[]
  other_ids?: number[]
}
export interface ListQuery {
  q?: string
  exact_name?: string
  after?: string
  limit?: number
  sort?: 'created' | 'name'
  direction?: 'asc' | 'desc'
  status?: Status | 'all'
}
export interface Page<T> {
  items: T[]
  next_cursor: string | null
  total: number
}
export interface Usage {
  counts: Record<string, number>
  items: { relation: string; id: number; name: string }[]
  next_cursor: string | null
}
export type Impact = { id: number; row_version: number; counts: Record<string, number>; blockers: string[] }
  & ({ allowed: true; confirmation: string } | { allowed: false })
