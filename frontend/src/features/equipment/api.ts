import { ApiError, isRecord, requestJson, requestParsedJson } from '../../api/client';

export const kinds = ['camera', 'primary_optics', 'optical_accessory', 'filter', 'other'] as const;
export type Kind = typeof kinds[number];
export const specificationFields = ['sensor_model', 'pixel_size_um', 'sensor_width_mm', 'sensor_height_mm',
  'resolution_width_px', 'resolution_height_px', 'sensor_color', 'aperture_mm', 'focal_length_mm',
  'accessory_type', 'magnification', 'back_focus_mm', 'filter_type', 'center_wavelength_nm', 'bandwidth_nm', 'filter_size'] as const;
export type DeviceSpecifications = {
  sensor_model?: string | null; pixel_size_um?: number | null; sensor_width_mm?: number | null;
  sensor_height_mm?: number | null; resolution_width_px?: number | null; resolution_height_px?: number | null;
  sensor_color?: 'color' | 'mono' | null; aperture_mm?: number | null; focal_length_mm?: number | null;
  accessory_type?: string | null; magnification?: number | null; back_focus_mm?: number | null;
  filter_type?: string | null; center_wavelength_nm?: number | null; bandwidth_nm?: number | null;
  filter_size?: string | null;
};
export type DeviceInput = { name: string; product_name: string; notes: string | null } & DeviceSpecifications;
export type Device = DeviceInput & {
  id: string; equipment_type: Kind; row_version: number; archived_at_utc: string | null;
  usage_summary?: { train_id: string; name: string }[];
};
export type DeviceDetail = Device & { usage_summary: NonNullable<Device['usage_summary']> };
export type Draft = {
  name: string; notes: string | null; camera_id: string | null; primary_optics_id: string | null;
  accessory_id: string | null; filter_ids: string[]; other_ids: string[];
};
export type Train = Draft & {
  id: string; row_version: number; status: 'draft' | 'published' | 'archived' | 'deleted';
  summary: { camera: string | null; primary_optics: string | null; accessories: string[]; filters: string[]; others: string[] };
  components?: Device[];
};

type Page<T> = { items: T[]; next: string | null; total?: number };
const base = '/astrophoto/v1';
const nullable = (value: unknown) => value === null || typeof value === 'string';
const id = (value: unknown) => typeof value === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(value);
const version = (value: unknown) => typeof value === 'number' && value > 0 && Number.isSafeInteger(value);
const ids = (value: unknown) => Array.isArray(value) && value.every(id);
const strings = (value: unknown) => Array.isArray(value) && value.every(entry => typeof entry === 'string');
const kindValue = (value: unknown): value is Kind => kinds.includes(value as Kind);
function assertDevice(value: unknown): Device {
  if (!isRecord(value) || !id(value.id) || !kindValue(value.equipment_type) || typeof value.name !== 'string' ||
    !version(value.row_version) || !nullable(value.archived_at_utc) || !nullable(value.notes) ||
    typeof value.product_name !== 'string') throw new ApiError('schema');
  if (value.usage_summary !== undefined && (!Array.isArray(value.usage_summary) || !value.usage_summary.every(
    usage => isRecord(usage) && id(usage.train_id) && typeof usage.name === 'string')))
    throw new ApiError('schema');
  return value as unknown as Device;
}
function train(value: unknown): Train {
  if (!isRecord(value) || !id(value.id) || typeof value.name !== 'string' || !nullable(value.notes) ||
    !version(value.row_version) || !['draft', 'published', 'archived', 'deleted'].includes(String(value.status)) ||
    !['camera_id', 'primary_optics_id', 'accessory_id'].every(key => value[key] === null || id(value[key])) ||
    !ids(value.filter_ids) || !ids(value.other_ids) || !isRecord(value.summary) || !nullable(value.summary.camera) ||
    !nullable(value.summary.primary_optics) || !strings(value.summary.accessories) || !strings(value.summary.filters) ||
    !strings(value.summary.others)) throw new ApiError('schema');
  if (value.components !== undefined) {
    if (!Array.isArray(value.components)) throw new ApiError('schema');
    value.components.forEach(assertDevice);
  }
  return value as unknown as Train;
}

type Options = Partial<Record<'q' | 'type' | 'status' | 'archived' | 'after' | 'limit', string>>;
function query(options: Options) { return new URLSearchParams(Object.entries(options).filter(([, value]) => value)).toString(); }
function page<T>(value: unknown, parse: (entry: unknown) => T): Page<T> {
  if (!isRecord(value) || !Array.isArray(value.items) || !(value.next === null || id(value.next))) throw new ApiError('schema');
  if (value.total !== undefined && (!Number.isSafeInteger(value.total) || Number(value.total) < 0)) throw new ApiError('schema');
  return { items: value.items.map(parse), next: value.next as string | null, total: value.total as number | undefined };
}
const devicePath = (key: string) => `${base}/equipment/${encodeURIComponent(key)}`;
const trainPath = (key: string) => `${base}/optical-trains/${encodeURIComponent(key)}`;
export async function fetchEquipmentList(options: Options, signal: AbortSignal) {
  return requestParsedJson(`${base}/equipment?${query(options)}`, 'GET', value => page(value, assertDevice), { signal });
}
export async function fetchEquipment(key: string, signal: AbortSignal): Promise<DeviceDetail> {
  return requestParsedJson(devicePath(key), 'GET', value => {
    const result = assertDevice(value);
    if (result.usage_summary === undefined || result.id !== key) throw new ApiError('schema');
    return result as DeviceDetail;
  }, { signal });
}
function changedFields<T extends DeviceInput | Draft>(input: T, original: T): Partial<T> {
  const patch: Partial<T> = {};
  for (const key of Object.keys(input) as (keyof T)[]) {
    const value = input[key];
    const before = original[key];
    const equal = Array.isArray(value) && Array.isArray(before)
      ? value.length === before.length && value.every((item, index) => item === before[index])
      : value === before;
    if (!equal) patch[key] = value;
  }
  return patch;
}

export async function saveEquipment(kind: Kind, input: DeviceInput, device: Device | null, signal: AbortSignal) {
  const patch = device ? changedFields(input, device) : input;
  if (device && Object.keys(patch).length === 0) return device;
  return requestParsedJson(device ? devicePath(device.id) : `${base}/equipment`, device ? 'PATCH' : 'POST',
    assertDevice, { body: device ? patch : { ...input, equipment_type: kind }, signal });
}
export async function setEquipmentArchived(device: Device, signal: AbortSignal) {
  return requestParsedJson(devicePath(device.id) + (device.archived_at_utc ? '/restore' : '/archive'),
    'POST', assertDevice, { body: {}, signal });
}
export type DeletionImpact = { token: string; references: Record<string, { name?: string }[]> };
export async function equipmentDeletionImpact(path: string, signal?: AbortSignal): Promise<DeletionImpact> {
  return requestParsedJson(path + '/deletion-impact', 'GET', value => {
    if (!isRecord(value) || typeof value.token !== 'string' || !isRecord(value.references) ||
      !Object.values(value.references).every(Array.isArray)) throw new ApiError('schema');
    return value as DeletionImpact;
  }, { signal });
}
export async function deleteEquipment(device: Device, signal: AbortSignal, token: string) {
  await requestJson(devicePath(device.id), 'DELETE', { token }, signal);
}
export async function fetchOpticalTrains(options: Options, signal: AbortSignal) {
  return requestParsedJson(`${base}/optical-trains?${query(options)}`, 'GET', value => page(value, train), { signal });
}
export async function fetchTrain(key: string, signal: AbortSignal) {
  return requestParsedJson(trainPath(key), 'GET', train, { signal });
}
export async function deleteTrain(current: Train, signal: AbortSignal, token: string) {
  await requestJson(trainPath(current.id), 'DELETE', { token }, signal);
}
export async function createTrain(draft: Draft, signal: AbortSignal) {
  return requestParsedJson(`${base}/optical-trains`, 'POST', train, { body: draft, signal });
}
export async function saveTrainDraft(key: string, draft: Draft, original: Draft, signal: AbortSignal) {
  const patch = changedFields(draft, original);
  if (Object.keys(patch).length === 0) return;
  return requestParsedJson(trainPath(key), 'PATCH', train, { body: patch, signal });
}
export async function setTrainArchived(current: Train, signal: AbortSignal) {
  return requestParsedJson(trainPath(current.id) + (current.status === 'archived' ? '/restore' : '/archive'), 'POST',
    train, { body: {}, signal });
}
export async function fetchSelectable(signal: AbortSignal) {
  const result: Device[] = [];
  let after = '';
  do {
    const page = await fetchEquipmentList({ archived: 'all', after, limit: '100' }, signal);
    result.push(...page.items);
    if (page.next && page.next <= after) throw new ApiError('schema');
    after = page.next ?? '';
  } while (after);
  return result;
}

