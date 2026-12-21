import { computed, shallowRef } from 'vue'
import { isRecord } from './errors'
import type { ApiClient } from './client'
import type { RequestTarget } from './types'

type Owner = { client: ApiClient; runtimeTarget(): RequestTarget }
type Label = { en: string; zh: string }

function label(value: unknown): Label {
  if (!isRecord(value) || typeof value.en !== 'string' || typeof value.zh !== 'string')
    throw new Error('Invalid software label')
  return { en: value.en, zh: value.zh }
}

export function parseSoftware(data: unknown) {
  if (!isRecord(data) || typeof data.revision !== 'number' || !Array.isArray(data.items))
    throw new Error('Invalid software catalog')
  const items = data.items.map((item: unknown) => {
    if (!isRecord(item) || typeof item.id !== 'string' || typeof item.enabled !== 'boolean'
      || !Array.isArray(item.node_ids) || !item.node_ids.every((id: unknown): id is string => typeof id === 'string')
      || !Array.isArray(item.groups)) throw new Error('Invalid software')
    const groups = item.groups.map((group: unknown) => {
      if (!isRecord(group) || typeof group.count !== 'number') throw new Error('Invalid software group')
      return { name: label(group.name), count: group.count }
    })
    return { id: item.id, enabled: item.enabled, name: label(item.name), description: label(item.description),
      nodeIds: item.node_ids, groups, count: groups.reduce((sum, group) => sum + group.count, 0) }
  })
  return { revision: data.revision, items }
}

export const software = shallowRef<ReturnType<typeof parseSoftware>>()
export const managedNodeTypes = new Set<string>()
const disabled = computed(() => new Set(software.value?.items.flatMap(item => item.enabled ? [] : item.nodeIds)))
export const available = (type: string) => software.value ? !disabled.value.has(type) : !managedNodeTypes.has(type)

export async function loadSoftware(owner: Owner, change?: { id: string; enabled: boolean }) {
  const target = owner.runtimeTarget()
  const response = change
    ? await owner.client.json('/software/' + encodeURIComponent(change.id) + '/enabled', {
      method: 'PUT', target, body: { enabled: change.enabled, expected_revision: software.value?.revision }, parse: parseSoftware,
    })
    : await owner.client.json('/software', { target, cache: 'no-store', parse: parseSoftware })
  if (target === owner.runtimeTarget() && (!software.value || response.revision >= software.value.revision))
    software.value = response
}
