import type { ApiClient } from '@/api/client'
import { isRecord } from '@/api/errors'
import type { RequestTarget } from '@/api/types'
import type { Folder, Project, ProjectDetail, ProjectQuery } from '../model/projects'

type Storage = Extract<RequestTarget, { scope: 'storage' }>
type Fields = { name: string; notes: string | null }
export type AddSource = { asset_ids: number[] }

function count(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function id(value: unknown): value is number {
  return count(value) && value > 0
}

function summary(value: unknown): Project {
  if (!isRecord(value) || !id(value.id) || !id(value.row_version) || !count(value.asset_count)
    || typeof value.name !== 'string' || !value.name.trim()
    || !(value.notes === null || typeof value.notes === 'string')
    || typeof value.created_at_utc !== 'string' || !Number.isFinite(Date.parse(value.created_at_utc))
    || typeof value.updated_at_utc !== 'string' || !Number.isFinite(Date.parse(value.updated_at_utc)))
    throw new TypeError('Invalid project')
  const { name, notes, created_at_utc, updated_at_utc, row_version, asset_count } = value
  return { id: value.id, name, notes, created_at_utc, updated_at_utc, row_version, asset_count }
}

function page(value: unknown) {
  if (!isRecord(value) || !Array.isArray(value.items) || !count(value.total)
    || !(value.next_cursor === null || (typeof value.next_cursor === 'string' && value.next_cursor.trim())))
    throw new TypeError('Invalid project page')
  return { items: value.items.map(summary), total: value.total, next_cursor: value.next_cursor }
}

function detail(value: unknown, expectedId?: number): ProjectDetail {
  const project = summary(value)
  if (!isRecord(value) || !id(value.root_folder_id) || !Array.isArray(value.folders)
    || (expectedId !== undefined && project.id !== expectedId)) throw new TypeError('Invalid project detail')
  const root = value.root_folder_id
  const parents = new Map<number, number | null>()
  const folders = value.folders.map((item: unknown): Folder => {
    if (!isRecord(item) || !id(item.id) || parents.has(item.id)
      || !(item.parent_id === null || id(item.parent_id)) || (item.parent_id === null) !== (item.id === root)
      || typeof item.name !== 'string' || !item.name.trim() || !count(item.asset_count))
      throw new TypeError('Invalid project folder')
    parents.set(item.id, item.parent_id)
    return { id: item.id, parent_id: item.parent_id, name: item.name, asset_count: item.asset_count }
  })
  // A disconnected subtree would understate the deletion impact.
  if (!parents.has(root)) throw new TypeError('Missing project root')
  const reachable = new Set([root])
  for (const folder of folders) {
    let key = folder.id
    const path = new Set<number>()
    while (!reachable.has(key)) {
      const parent = parents.get(key)
      if (!parent || path.has(key)) throw new TypeError('Invalid folder ancestry')
      path.add(key)
      key = parent
    }
    for (const member of path) reachable.add(member)
  }
  return { ...project, root_folder_id: root, folders }
}

function changed(folderId?: number) {
  return (value: unknown) => {
    if (!isRecord(value) || !id(value.folder_id) || (folderId !== undefined && value.folder_id !== folderId)
      || !id(value.row_version))
      throw new TypeError('Invalid folder receipt')
    return value
  }
}

function removal(folderId: number) {
  return (value: unknown) => {
    const result = changed(folderId)(value)
    if (!count(result.removed_count)) throw new TypeError('Invalid removal receipt')
    return { removed: result.removed_count }
  }
}

const path = (projectId: number) => '/projects/' + projectId
const folders = (project: Project) => path(project.id) + '/folders'
const version = (project: Project) => ({ expected_version: project.row_version })

export function projectService(client: ApiClient, target: Storage) {
  return {
    list(query: ProjectQuery, signal: AbortSignal, after?: string) {
      const params = new URLSearchParams()
      for (const [key, value] of Object.entries(query)) {
        if (value !== undefined && value !== '') params.set(key, String(value))
      }
      if (after) params.set('after', after)
      return client.json('/projects' + (params.size ? '?' + params : ''), { target, signal, parse: page })
    },
    get(projectId: number, signal: AbortSignal) {
      return client.json(path(projectId), { target, signal, parse: value => detail(value, projectId) })
    },
    create(body: Fields) {
      return client.json('/projects', { target, method: 'POST', body, parse: value => detail(value) })
    },
    update(project: Project, fields: Fields) {
      return client.json(path(project.id), {
        target, method: 'PATCH', body: { ...version(project), ...fields }, parse: value => detail(value, project.id),
      })
    },
    deleteProject(project: Project) {
      return client.json(path(project.id), {
        target, method: 'DELETE', body: { ...version(project), confirmed: true },
        parse(value) {
          if (!isRecord(value) || value.id !== project.id || !count(value.removed_count))
            throw new TypeError('Invalid project deletion')
          return value.removed_count
        },
      })
    },
    createFolder(project: Project, parent_id: number, name: string) {
      return client.json(folders(project), {
        target, method: 'POST', body: { ...version(project), parent_id, name }, parse: changed(),
      })
    },
    renameFolder(project: Project, folderId: number, name: string) {
      return client.json(folders(project) + '/' + folderId, {
        target, method: 'PATCH', body: { ...version(project), name }, parse: changed(folderId),
      })
    },
    deleteFolder(project: Project, folderId: number) {
      return client.json(folders(project) + '/' + folderId, {
        target, method: 'DELETE', body: { ...version(project), confirmed: true }, parse: removal(folderId),
      })
    },
    add(project: Project, folderId: number, source: AddSource) {
      return client.json(folders(project) + '/' + folderId + '/assets', {
        target, method: 'POST', body: { ...version(project), ...source },
        parse(value) {
          if (!isRecord(value) || !id(value.row_version) || !count(value.added_count) || !count(value.skipped_count))
            throw new TypeError('Invalid reference receipt')
          return { added: value.added_count, skipped: value.skipped_count }
        },
      })
    },
    remove(project: Project, folderId: number, assetId: number) {
      return client.json(folders(project) + '/' + folderId + '/assets/' + assetId, {
        target, method: 'DELETE', body: version(project), parse: removal(folderId),
      })
    },
  }
}
