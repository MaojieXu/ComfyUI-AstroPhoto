import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'
import type { Sample } from './resources'

export type PreviewEntry = TreeEntry<{ assetId?: string, count?: number }>
const icons = {
  sequence: 'icon-[lucide--images]',
  image: 'icon-[lucide--image]',
  video: 'icon-[lucide--film]',
}

export function folder(key: string, label: string, children: PreviewEntry[], count?: number): PreviewEntry {
  return { key, label, children, icon: 'icon-[lucide--folder]', type: 'folder', data: { count } }
}

export function reference(parent: string, resource: Sample, members = false): PreviewEntry {
  const key = parent + '/' + resource.id
  const entry: PreviewEntry = {
    key, label: resource.name, icon: icons[resource.media], type: 'node',
    data: { assetId: resource.id, count: resource.frames },
  }
  if (members && resource.frames) {
    entry.children = Array.from({ length: resource.frames }, (_, i) => ({
      key: key + '/' + i,
      label: resource.name.replaceAll(' ', '_') + '_' + String(i + 1).padStart(3, '0') + '.fit',
      icon: icons.image, type: 'node',
    }))
  }
  return entry
}

export function byName(items: PreviewEntry[], order: string, locale: string, direction: 'asc' | 'desc') {
  if (order !== 'name') return items
  return [...items].sort((a, b) => a.label.localeCompare(b.label, locale, { numeric: true }) * (direction === 'asc' ? 1 : -1))
}

// Preserve ancestors of matching entries without expanding every member of a matching sequence.
export function searchTree(items: PreviewEntry[], query: string) {
  const term = query.trim().toLowerCase()
  const expanded: string[] = []
  function visit(rows: PreviewEntry[]): PreviewEntry[] {
    return rows.flatMap(row => {
      if (row.label.toLowerCase().includes(term)) return [row]
      const children = visit(row.children ?? [])
      if (!children.length) return []
      expanded.push(row.key)
      return [{ ...row, children }]
    })
  }
  return { children: term ? visit(items) : items, expanded }
}
