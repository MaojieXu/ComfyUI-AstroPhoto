import { computed, shallowRef } from 'vue'
import { ApiError, isRecord, knownRejection } from './errors'
import type { ApiClient } from './client'
import type { RequestTarget } from './types'

export type SoftwareOwner = { softwareClient: ApiClient; getRuntimeTarget(): RequestTarget }
export type SoftwarePickerOwner = SoftwareOwner & { getStorageTarget(capability: string): RequestTarget | undefined }
export type SoftwareLabel = { en: string; zh: string }
export type SoftwareExternalStatus = 'ready' | 'not_found' | 'invalid' | 'unsupported'
export type SoftwareExternalSource = 'automatic' | 'manual'
export type SoftwareExternal = {
  programStatus: SoftwareExternalStatus
  version: string | null
  path: string | null
  pathSource: SoftwareExternalSource
  downloadUrl: string
  productManagement?: 'licenses' | 'plugins' | 'models'
}
export type SoftwareGroup = { name: SoftwareLabel; count: number; titles: SoftwareLabel[] }
export type SoftwareSettingValue = boolean | number
export type SoftwareSetting = {
  id: string
  controlKind: 'toggle' | 'select' | 'integer'
  title: SoftwareLabel
  description: SoftwareLabel
  value: SoftwareSettingValue
  default: SoftwareSettingValue
  choices: number[]
  min: number | null
  max: number | null
  unit: 'seconds' | null
  isAdvanced: boolean
}
export type SoftwareItem = {
  id: string
  enabled: boolean
  available: boolean
  name: SoftwareLabel
  description: SoftwareLabel
  external: SoftwareExternal | null
  runtimeSettings: SoftwareSetting[]
  nodeIds: string[]
  groups: SoftwareGroup[]
  count: number
}
export type SoftwareList = { revision: number; packages: SoftwareItem[] }
export type SoftwareChanged = { runtimeId: string; programChanged: boolean }

const externalStatuses: readonly SoftwareExternalStatus[] = ['ready', 'not_found', 'invalid', 'unsupported']
const externalSources: readonly SoftwareExternalSource[] = ['automatic', 'manual']
const softwareSaveTimeoutMs = 130_000

function oneOf<T extends string>(values: readonly T[], value: unknown): value is T {
  return typeof value === 'string' && (values as readonly string[]).includes(value)
}

function label(value: unknown): SoftwareLabel {
  if (!isRecord(value) || typeof value.en !== 'string' || typeof value.zh !== 'string')
    throw new Error('Invalid software label')
  return { en: value.en, zh: value.zh }
}

function external(value: unknown): SoftwareExternal {
  if (!isRecord(value) || !oneOf(externalStatuses, value.status)
    || !(value.version === null || typeof value.version === 'string')
    || !(value.path === null || typeof value.path === 'string')
    || !oneOf(externalSources, value.source)
    || typeof value.download_url !== 'string')
    throw new Error('Invalid software external program')
  return {
    programStatus: value.status,
    version: value.version,
    path: value.path,
    pathSource: value.source,
    downloadUrl: value.download_url,
    productManagement: oneOf(['licenses', 'plugins', 'models'] as const, value.product_management)
      ? value.product_management : undefined,
  }
}

function isSettingInteger(candidate: unknown): candidate is number {
  return typeof candidate === 'number' && Number.isSafeInteger(candidate)
}

export function isSoftwareSettingValue(
  setting: Pick<SoftwareSetting, 'controlKind' | 'choices' | 'min' | 'max'>, candidate: unknown,
): candidate is SoftwareSettingValue {
  if (setting.controlKind === 'toggle') return typeof candidate === 'boolean'
  return isSettingInteger(candidate) && (setting.controlKind !== 'select' || setting.choices.includes(candidate))
    && (setting.min === null || candidate >= setting.min) && (setting.max === null || candidate <= setting.max)
}

function parseProgramSettings(declarations: unknown = []): SoftwareSetting[] {
  if (!Array.isArray(declarations)) throw new Error('Invalid program settings')
  const identifiers = new Set<string>()
  return declarations.map((setting: unknown) => {
    if (!isRecord(setting) || typeof setting.id !== 'string' || !/^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$/.test(setting.id)
      || identifiers.has(setting.id) || !oneOf(['toggle', 'integer', 'select'] as const, setting.control)
      || typeof setting.advanced !== 'boolean' || !(setting.unit === null || setting.unit === 'seconds')
      || !(setting.min === null || isSettingInteger(setting.min)) || !(setting.max === null || isSettingInteger(setting.max))
      || !Array.isArray(setting.choices) || !setting.choices.every(isSettingInteger)
      || new Set(setting.choices).size !== setting.choices.length
      || (setting.control === 'select') !== (setting.choices.length > 0)
      || (setting.control !== 'integer' && (setting.min !== null || setting.max !== null))
      || (setting.control === 'toggle' && setting.unit !== null))
      throw new Error('Invalid program control')
    identifiers.add(setting.id)
    const constraints = { controlKind: setting.control, choices: setting.choices, min: setting.min, max: setting.max }
    if (!isSoftwareSettingValue(constraints, setting.value) || !isSoftwareSettingValue(constraints, setting.default))
      throw new Error('Invalid program setting value')
    return {
      ...constraints, id: setting.id, title: label(setting.title), description: label(setting.description),
      value: setting.value, default: setting.default, unit: setting.unit, isAdvanced: setting.advanced,
    }
  })
}

export function parseSoftware(data: unknown): SoftwareList {
  if (!isRecord(data) || !Number.isInteger(data.revision) || (data.revision as number) < 0 || !Array.isArray(data.items))
    throw new Error('Invalid software catalog')
  const items = data.items.map((item: unknown) => {
    if (!isRecord(item) || typeof item.id !== 'string' || typeof item.enabled !== 'boolean'
      || typeof item.available !== 'boolean'
      || !Array.isArray(item.node_ids) || !item.node_ids.every((id: unknown): id is string => typeof id === 'string')
      || !Array.isArray(item.groups)) throw new Error('Invalid software')
    const groups = item.groups.map((group: unknown) => {
      const count = isRecord(group) ? group.count : undefined
      if (!isRecord(group) || typeof count !== 'number' || !Number.isInteger(count) || count < 0
        || !Array.isArray(group.titles)) throw new Error('Invalid software group')
      return { name: label(group.name), count, titles: group.titles.map(label) }
    })
    return { id: item.id, enabled: item.enabled, available: item.available,
      name: label(item.name), description: label(item.description), external: item.external === null ? null : external(item.external),
      runtimeSettings: parseProgramSettings(item.settings),
      nodeIds: item.node_ids, groups, count: groups.reduce((sum, group) => sum + group.count, 0) }
  })
  return { revision: data.revision as number, packages: items }
}

export function parseSoftwareChanged(data: unknown): SoftwareChanged {
  if (!isRecord(data) || typeof data.runtime_id !== 'string' || !data.runtime_id.trim()
    || typeof data.program_changed !== 'boolean')
    throw new TypeError('Invalid software change')
  return { runtimeId: data.runtime_id, programChanged: data.program_changed }
}

export const software = shallowRef<SoftwareList>()
export const managedNodeTypes = new Set<string>()
const unavailable = computed(() => new Set(software.value?.packages.flatMap(item => item.available ? [] : item.nodeIds)))
function isNodeAvailable(nodeType: string) {
  return software.value ? !unavailable.value.has(nodeType) : !managedNodeTypes.has(nodeType)
}
export { isNodeAvailable as available }

export async function loadSoftware(owner: SoftwareOwner, change?: { id: string; enabled: boolean }, signal?: AbortSignal) {
  const target = owner.getRuntimeTarget()
  const response = change
    ? await owner.softwareClient.json('/software/' + encodeURIComponent(change.id) + '/enabled', {
      method: 'PUT', target, signal, body: { enabled: change.enabled, expected_revision: software.value?.revision }, parse: parseSoftware,
    })
    : await owner.softwareClient.json('/software', { target, signal, cache: 'no-store', parse: parseSoftware })
  if (target === owner.getRuntimeTarget() && (!software.value || response.revision >= software.value.revision))
    software.value = response
  return response
}

export async function detectSoftware(owner: SoftwareOwner, id: string, signal?: AbortSignal) {
  const target = owner.getRuntimeTarget()
  return owner.softwareClient.json('/software/' + encodeURIComponent(id) + '/detect', {
    method: 'POST', target, signal, body: {}, parse: external,
  })
}

export async function validateSoftware(owner: SoftwareOwner, id: string, path: string, signal?: AbortSignal) {
  const target = owner.getRuntimeTarget()
  return owner.softwareClient.json('/software/' + encodeURIComponent(id) + '/validate', {
    method: 'POST', target, signal, body: { path }, parse: external,
  })
}

export async function saveSoftwareProgram(
  owner: SoftwareOwner, id: string, path: string | null | undefined, expectedRevision: number, signal?: AbortSignal,
  settingChangesById?: Record<string, SoftwareSettingValue>,
) {
  const target = owner.getRuntimeTarget()
  const before = software.value
  let response: SoftwareList
  try {
    response = await owner.softwareClient.json('/software/' + encodeURIComponent(id) + '/program', {
      method: 'PUT', target, signal, timeoutMs: softwareSaveTimeoutMs,
      body: { path, settings: settingChangesById, expected_revision: expectedRevision }, parse: parseSoftware,
    })
  } catch (failure) {
    if (signal?.aborted || knownRejection(failure)) throw failure
    const unknown = new ApiError({ kind: failure instanceof ApiError ? failure.kind : 'network',
      code: 'WRITE_UNCONFIRMED', cause: failure })
    try {
      if (owner.getRuntimeTarget() !== target) throw unknown
      response = await owner.softwareClient.json('/software', { target, signal, cache: 'no-store', parse: parseSoftware })
      if (owner.getRuntimeTarget() !== target) throw unknown
    } catch {
      throw unknown
    }
    signal?.throwIfAborted()
    const previous = programOf(before, id)
    const observed = programOf(response, id)
    const changes = Object.entries(settingChangesById ?? {})
    const savedSettings = response.packages.find(bundle => bundle.id === id)?.runtimeSettings
    const priorSettings = before?.packages.find(bundle => bundle.id === id)?.runtimeSettings
    if (path !== undefined && !matchesProgram(observed, path)) throw unknown
    if (changes.length) {
      if (response.revision <= expectedRevision
        || !changes.every(([key, requested]) => savedSettings?.some(setting => setting.id === key && setting.value === requested))
        || (sameProgramInfo(previous, observed)
          && changes.every(([key, requested]) => priorSettings?.some(setting => setting.id === key && setting.value === requested))))
        throw unknown
    } else if (before ? sameProgramInfo(previous, observed) : response.revision <= expectedRevision) throw unknown
  }
  if (owner.getRuntimeTarget() !== target) throw new ApiError({ kind: 'network', code: 'WRITE_UNCONFIRMED' })
  const current = software.value
  // Revalidating a replaced executable may change its status without changing the saved path or revision.
  if (current && (current.revision > response.revision || (current !== before && current.revision === response.revision
    && !sameProgramInfo(programOf(current, id), programOf(response, id)))))
    throw new ApiError({ kind: 'http', code: 'REVISION_CONFLICT', status: 409 })
  software.value = response
  return response
}

function programOf(catalog: SoftwareList | undefined, id: string) {
  return catalog?.packages.find(item => item.id === id)?.external
}

function matchesProgram(item: SoftwareExternal | null | undefined, path: string | null) {
  if (!item || item.programStatus !== 'ready') return false
  return path === null ? item.pathSource === 'automatic' : item.pathSource === 'manual' && item.path === path
}

function sameProgramInfo(before: SoftwareExternal | null | undefined, after: SoftwareExternal | null | undefined) {
  if (before === after) return true
  if (!before || !after) return false
  return before.programStatus === after.programStatus && before.version === after.version && before.path === after.path
    && before.pathSource === after.pathSource && before.downloadUrl === after.downloadUrl
    && before.productManagement === after.productManagement
}

export async function pickSoftwareProgram(owner: SoftwarePickerOwner, language: 'zh' | 'en', signal?: AbortSignal) {
  const target = owner.getStorageTarget('canvas_cache')
  if (!target) throw new Error('Picker unavailable')
  const response = await owner.softwareClient.json('/nodes/pick-source', {
    method: 'POST', target, signal, timeoutMs: null, body: { language, kind: 'program' },
  })
  if (!isRecord(response) || typeof response.status !== 'string')
    throw new TypeError('Invalid picker response')
  if (response.status === 'selected' && typeof response.path === 'string' && response.path)
    return response.path
  if (response.status === 'cancelled') return undefined
  throw new Error('Picker unavailable')
}
