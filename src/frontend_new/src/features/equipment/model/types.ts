import type { DeviceKind, Specification, units } from './deviceSpecifications'

export interface NamedRecord {
  id: string
  name: string
  notes: string | null
  row_version: number
}

export type DeviceInput = {
  name: string
  notes: string | null
  product_name: string
  sensor_color?: 'mono' | 'color' | null
} & Partial<Record<keyof typeof units, number | null>>
  & Partial<Record<Exclude<Specification, keyof typeof units | 'sensor_color'>, string | null>>

export type Device = NamedRecord & DeviceInput & { equipment_type: DeviceKind }
export type DeviceDetail = Device & { usage_summary: { train_id: string, name: string }[] }

export interface TrainInput {
  name: string
  notes: string | null
  camera_id: string | null
  primary_optics_id: string | null
  accessory_id: string | null
  filter_ids: string[]
  other_ids: string[]
}

export interface Train extends NamedRecord, TrainInput {
  summary: {
    camera: string | null
    primary_optics: string | null
    accessories: string[]
    filters: string[]
    others: string[]
  }
}

export interface TrainDetail extends Train {
  components: Device[]
  has_capture_references: boolean
}

export interface ListQuery {
  q?: string
  after?: string
  limit?: number
  sort?: 'name_asc' | 'name_desc' | 'created_desc' | 'updated_desc'
}

export interface Page<T> {
  items: T[]
  next: string | null
  total: number
}
