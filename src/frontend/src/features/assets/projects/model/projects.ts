export interface ProjectFilters {
  created_from?: string
  created_before?: string
  updated_from?: string
  updated_before?: string
  has_assets?: boolean
}

export interface ProjectQuery extends ProjectFilters {
  q: string
  sort: 'created' | 'updated' | 'name' | 'asset_count'
  direction: 'asc' | 'desc'
}

export interface Project {
  id: number
  name: string
  notes: string | null
  created_at_utc: string
  updated_at_utc: string
  row_version: number
  asset_count: number
}

export interface Folder {
  id: number
  parent_id: number | null
  name: string
  asset_count: number
}

export interface ProjectDetail extends Project {
  root_folder_id: number
  folders: Folder[]
}

export interface FolderGroup {
  key: string
  label: string
  count: number
  filters: { project_id: number; project_folder_id: number }
  children: FolderGroup[]
}

export function projectTree(project: ProjectDetail, rootLabel: string) {
  const groups = new Map<number, FolderGroup>()
  const roots: FolderGroup[] = []
  for (const folder of project.folders) {
    groups.set(folder.id, {
      key: 'folder/' + folder.id,
      label: folder.parent_id === null ? rootLabel : folder.name,
      count: folder.asset_count,
      filters: { project_id: project.id, project_folder_id: folder.id },
      children: [],
    })
  }
  for (const folder of project.folders) {
    const group = groups.get(folder.id)!
    if (folder.parent_id === null) roots.push(group)
    else groups.get(folder.parent_id)!.children.push(group)
  }
  return { roots, groups }
}

export function subtreeImpact(group: FolderGroup) {
  const remaining = [group]
  let folders = 0
  let positions = 0
  while (remaining.length) {
    const item = remaining.pop()!
    folders++
    positions += item.count
    for (const child of item.children) remaining.push(child)
  }
  return { folders, positions }
}
