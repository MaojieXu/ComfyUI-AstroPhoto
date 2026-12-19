import type { NodeLibraryItem, TreeNode } from './types'

export function buildTree(
  nodes: NodeLibraryItem[],
  prefix: string,
  direction?: 'asc' | 'desc',
  categoryLabel: (key: string) => string = key => key,
) {
  const root: TreeNode = { key: prefix, type: 'folder', label: '', icon: '', children: [] }
  const folders = new Map<string, TreeNode>()
  for (const node of nodes) {
    let parent = root
    for (const category of node.categories) {
      const key = parent.key + '/' + category
      let folder = folders.get(key)
      if (!folder) {
        folder = { key, label: categoryLabel(category), type: 'folder', icon: 'icon-[lucide--folder]', children: [] }
        folders.set(key, folder)
        parent.children!.push(folder)
      }
      parent = folder
    }
    parent.children!.push({
      key: parent.key + '/' + node.id, type: 'node', label: node.label, icon: 'icon-[comfy--node]', data: node,
    })
  }
  if (direction) {
    for (const folder of [root, ...folders.values()]) {
      folder.children!.sort((a, b) => a.type === b.type ? a.label.localeCompare(b.label) * (direction === 'asc' ? 1 : -1) : a.type === 'folder' ? -1 : 1)
    }
  }
  return root
}

export function collectFolderKeys(node: TreeNode): string[] {
  if (!node.children) return []
  return [node.key, ...node.children.flatMap(collectFolderKeys)]
}
