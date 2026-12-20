import { shallowRef, triggerRef, type InjectionKey } from 'vue'
import type { Transport } from '@/api/types'
import { httpError, isRecord } from '@/api/errors'

export interface CatalogNode {
  id: string
  title: string
  categories: string[]
  aliases: string[]
}

export type LoadNodes = (signal: AbortSignal) => Promise<CatalogNode[]>
export const catalogKey: InjectionKey<ReturnType<typeof catalogSource>> = Symbol('catalog')

function moduleFor(entry: string) {
  const pack = new URL(entry).pathname.match(/\/extensions\/([^/]+)\/main\.js$/)?.[1]
  return pack && 'custom_nodes.' + decodeURIComponent(pack)
}

// One extension-scoped snapshot, never a reference to the host's full definitions.
export function catalogSource(load: LoadNodes, entry = import.meta.url) {
  const snapshot = shallowRef<CatalogNode[]>()
  const moduleName = moduleFor(entry)
  function publish(definitions: readonly unknown[]) {
    if (!moduleName) return
    const nodes: CatalogNode[] = []
    for (const def of definitions) {
      if (isRecord(def) && typeof def.name === 'string') appendNode(nodes, def.name, def, moduleName)
    }
    snapshot.value = nodes
  }
  function invalidate() {
    if (snapshot.value === undefined) triggerRef(snapshot)
    else snapshot.value = undefined
  }
  return { snapshot, load, publish, invalidate }
}

export function parseNodes(data: unknown, moduleName: string) {
  if (!isRecord(data)) throw new TypeError('Invalid ComfyUI node catalog')
  const nodes: CatalogNode[] = []
  for (const [id, def] of Object.entries(data)) appendNode(nodes, id, def, moduleName)
  return nodes
}

function appendNode(nodes: CatalogNode[], id: string, def: unknown, moduleName: string) {
  if (!isRecord(def) || def.python_module !== moduleName || def.name !== id) return
  const categories = typeof def.category === 'string' ? def.category.split('/').filter(Boolean) : []
  if (categories[0] === 'examples') return
  if (categories[0] === 'AstroPhoto') categories.shift()
  nodes.push({
    id, categories,
    title: typeof def.display_name === 'string' && def.display_name.trim() ? def.display_name : id,
    aliases: Array.isArray(def.search_aliases) ? def.search_aliases.filter(alias => typeof alias === 'string') : [],
  })
}

export function nodeCatalog(transport: Transport, entry = import.meta.url): LoadNodes {
  return async signal => {
    const moduleName = moduleFor(entry)
    if (!moduleName) throw new Error('Unknown extension directory')
    const response = await transport('/object_info', {
      cache: 'no-store', signal: AbortSignal.any([signal, AbortSignal.timeout(15000)]),
    })
    if (!response.ok) throw await httpError(response)
    return parseNodes(await response.json(), moduleName)
  }
}
