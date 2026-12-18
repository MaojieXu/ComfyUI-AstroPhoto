import type { CatalogNode } from '@/host/nodeCatalog'
import type { TreeEntry } from '@/shared/components/comfyui/treeTypes'

export interface NodeLibraryItem extends CatalogNode {
  label: string
  bookmark?: string
}

export type TreeNode = TreeEntry<NodeLibraryItem>
