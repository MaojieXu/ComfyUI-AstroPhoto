export interface TreeEntry<T = unknown> {
  key: string
  label: string
  type: 'folder' | 'node'
  icon: string
  data?: T
  children?: TreeEntry<T>[]
}
