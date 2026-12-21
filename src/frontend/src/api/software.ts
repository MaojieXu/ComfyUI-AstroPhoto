import { computed, shallowRef } from 'vue'
import { ApiError, isRecord, knownRejection } from './errors'
import type { ApiClient } from './client'
import type { RequestTarget } from './types'

export type SoftwareOwner = { client: ApiClient; runtimeTarget(): RequestTarget }
export type SoftwarePickerOwner = SoftwareOwner & { availableStorageTarget(capability: string): RequestTarget | undefined }
export type SoftwareLabel = { en: string; zh: string }
export type SoftwareExternalStatus = 'ready' | 'not_found' | 'invalid' | 'unsupported'
export type SoftwareExternalSource = 'automatic' | 'manual'
export type SoftwareExternal = {
  status: SoftwareExternalStatus
  version: string | null
  path: string | null
  source: SoftwareExternalSource
  downloadUrl: string
}
export type SoftwareGroup = { name: SoftwareLabel; count: number; titles: SoftwareLabel[] }
export type SoftwareItem = {
  id: string
  enabled: boolean
  available: boolean
  name: SoftwareLabel
  description: SoftwareLabel
  external: SoftwareExternal | null
  nodeIds: string[]
  groups: SoftwareGroup[]
  count: number
}
export type SoftwareList = { revision: number; items: SoftwareItem[] }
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
    status: value.status,
    version: value.version,
    path: value.path,
    source: value.source,
    downloadUrl: value.download_url,
  }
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
      nodeIds: item.node_ids, groups, count: groups.reduce((sum, group) => sum + group.count, 0) }
  })
  return { revision: data.revision as number, items }
}

export function parseSoftwareChanged(data: unknown): SoftwareChanged {
  if (!isRecord(data) || typeof data.runtime_id !== 'string' || !data.runtime_id.trim()
    || typeof data.program_changed !== 'boolean')
    throw new TypeError('Invalid software change')
  return { runtimeId: data.runtime_id, programChanged: data.program_changed }
}

export const software = shallowRef<SoftwareList>()
export const managedNodeTypes = new Set<string>()
const unavailable = computed(() => new Set(software.value?.items.flatMap(item => item.available ? [] : item.nodeIds)))
export const available = (type: string) => software.value ? !unavailable.value.has(type) : !managedNodeTypes.has(type)

export async function loadSoftware(owner: SoftwareOwner, change?: { id: string; enabled: boolean }, signal?: AbortSignal) {
  const target = owner.runtimeTarget()
  const response = change
    ? await owner.client.json('/software/' + encodeURIComponent(change.id) + '/enabled', {
      method: 'PUT', target, signal, body: { enabled: change.enabled, expected_revision: software.value?.revision }, parse: parseSoftware,
    })
    : await owner.client.json('/software', { target, signal, cache: 'no-store', parse: parseSoftware })
  if (target === owner.runtimeTarget() && (!software.value || response.revision >= software.value.revision))
    software.value = response
  return response
}

export async function detectSoftware(owner: SoftwareOwner, id: string, signal?: AbortSignal) {
  const target = owner.runtimeTarget()
  return owner.client.json('/software/' + encodeURIComponent(id) + '/detect', {
    method: 'POST', target, signal, body: {}, parse: external,
  })
}

export async function validateSoftware(owner: SoftwareOwner, id: string, path: string, signal?: AbortSignal) {
  const target = owner.runtimeTarget()
  return owner.client.json('/software/' + encodeURIComponent(id) + '/validate', {
    method: 'POST', target, signal, body: { path }, parse: external,
  })
}

export async function saveSoftwareProgram(
  owner: SoftwareOwner, id: string, path: string | null, expectedRevision: number, signal?: AbortSignal,
) {
  const target = owner.runtimeTarget()
  const before = software.value
  let response: SoftwareList
  try {
    response = await owner.client.json('/software/' + encodeURIComponent(id) + '/program', {
      method: 'PUT', target, signal, timeoutMs: softwareSaveTimeoutMs,
      body: { path, expected_revision: expectedRevision }, parse: parseSoftware,
    })
  } catch (failure) {
    if (signal?.aborted || knownRejection(failure)) throw failure
    const unknown = new ApiError({ kind: failure instanceof ApiError ? failure.kind : 'network',
      code: 'WRITE_UNCONFIRMED', cause: failure })
    try {
      if (owner.runtimeTarget() !== target) throw unknown
      response = await owner.client.json('/software', { target, signal, cache: 'no-store', parse: parseSoftware })
      if (owner.runtimeTarget() !== target) throw unknown
    } catch {
      throw unknown
    }
    signal?.throwIfAborted()
    const previous = programOf(before, id)
    const observed = programOf(response, id)
    // An unrelated revision bump cannot confirm a repeated save of the same path.
    if (!matchesProgram(observed, path) || (before ? sameProgramInfo(previous, observed) : response.revision <= expectedRevision))
      throw unknown
  }
  if (owner.runtimeTarget() !== target) throw new ApiError({ kind: 'network', code: 'WRITE_UNCONFIRMED' })
  const current = software.value
  // Revalidating a replaced executable may change its status without changing the saved path or revision.
  if (current && (current.revision > response.revision || (current !== before && current.revision === response.revision
    && !sameProgramInfo(programOf(current, id), programOf(response, id)))))
    throw new ApiError({ kind: 'http', code: 'REVISION_CONFLICT', status: 409 })
  software.value = response
  return response
}

function programOf(catalog: SoftwareList | undefined, id: string) {
  return catalog?.items.find(item => item.id === id)?.external
}

function matchesProgram(item: SoftwareExternal | null | undefined, path: string | null) {
  if (!item || item.status !== 'ready') return false
  return path === null ? item.source === 'automatic' : item.source === 'manual' && item.path === path
}

function sameProgramInfo(before: SoftwareExternal | null | undefined, after: SoftwareExternal | null | undefined) {
  if (before === after) return true
  if (!before || !after) return false
  return before.status === after.status && before.version === after.version && before.path === after.path
    && before.source === after.source && before.downloadUrl === after.downloadUrl
}

export async function pickSoftwareProgram(owner: SoftwarePickerOwner, language: 'zh' | 'en', signal?: AbortSignal) {
  const target = owner.availableStorageTarget('canvas_cache')
  if (!target) throw new Error('Picker unavailable')
  const response = await owner.client.json('/nodes/pick-source', {
    method: 'POST', target, signal, timeoutMs: null, body: { language, kind: 'program' },
  })
  if (!isRecord(response) || typeof response.status !== 'string')
    throw new TypeError('Invalid picker response')
  if (response.status === 'selected' && typeof response.path === 'string' && response.path)
    return response.path
  if (response.status === 'cancelled') return undefined
  throw new Error('Picker unavailable')
}
