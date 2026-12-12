import { ApiError, getJson, isRecord, requestJson } from '../../../api/client';
import { allCatalogRows } from '../api';

const projectsPath = '/astrophoto/v1/catalog/projects';
const projectPath = (id: string) => projectsPath + '/' + encodeURIComponent(id);
const nodePath = (projectId: string, nodeId: string) => projectPath(projectId) + '/nodes/' + encodeURIComponent(nodeId);

export type Project = { id: string; name: string; revision: number; notes?: string | null; target?: string | null };
export type ProjectNode = Project & { parent_id: string | null } & (
  { kind: 'folder'; resource_id: null } |
  { kind: 'subframe_collection'; resource_id: string; resource_name: string; asset_type: 'subframe_collection' } |
  { kind: 'video'; resource_id: string; resource_name: string; asset_type: 'video' } |
  { kind: 'image_result'; resource_id: string; resource_name: string; asset_type: 'image_result' | 'master_frame' }
);
export type ProjectData = { project: Project; items: ProjectNode[] };

function parseProjectData(value: unknown, id: string): ProjectData {
  if (!isRecord(value) || !isRecord(value.project) || value.project.id !== id ||
      typeof value.project.name !== 'string' || !value.project.name ||
      typeof value.project.revision !== 'number' || !Number.isSafeInteger(value.project.revision) || value.project.revision < 1 || !Array.isArray(value.items)) throw new ApiError('schema');
  const ids = new Set<string>();
  for (const item of value.items) {
    if (!isRecord(item) || typeof item.id !== 'string' || !item.id || ids.has(item.id) ||
        typeof item.name !== 'string' || !item.name || typeof item.revision !== 'number' || !Number.isSafeInteger(item.revision) || item.revision < 1 ||
        !(item.parent_id === null || typeof item.parent_id === 'string' && !!item.parent_id)) throw new ApiError('schema');
    ids.add(item.id);
    if (item.kind === 'folder') {
      if (item.resource_id !== null) throw new ApiError('schema');
    } else if (typeof item.kind !== 'string' || !['subframe_collection', 'video', 'image_result'].includes(item.kind) ||
        typeof item.resource_id !== 'string' || !item.resource_id || typeof item.resource_name !== 'string' || !item.resource_name ||
        (item.kind === 'image_result' ? typeof item.asset_type !== 'string' || !['image_result', 'master_frame'].includes(item.asset_type) : item.asset_type !== item.kind)) {
      throw new ApiError('schema');
    }
  }
  return value as ProjectData;
}

export function listProjects(signal: AbortSignal) {
  return allCatalogRows<Project>(projectsPath, signal,
    row => typeof row.revision === 'number' && Number.isSafeInteger(row.revision) && row.revision >= 1);
}

export async function readProject(id: string, signal: AbortSignal) {
  return parseProjectData(await getJson(projectPath(id), signal), id);
}

export async function createProject(name: string) {
  return await requestJson(projectsPath, 'POST', { name }) as Project;
}

export async function createProjectFolder(id: string, path: string) {
  const result = await requestJson(projectPath(id) + '/folders', 'POST', { paths: [path] }) as { items: ProjectNode[] };
  if (!result.items.length) throw new ApiError('REVISION_CONFLICT');
}

export function updateProject(id: string, patch: { name: string; revision: number; notes?: string | null }) {
  return requestJson(projectPath(id), 'PATCH', patch);
}

export function updateProjectNode(projectId: string, nodeId: string,
  patch: { name: string; revision: number } | { parent_id: string | null; revision: number }) {
  return requestJson(nodePath(projectId, nodeId), 'PATCH', patch);
}

export function addProjectAssets(projectId: string, parentPath: string, assets: { kind: string; resource_id: string }[]) {
  return requestJson(projectPath(projectId) + '/references', 'POST', { parent_path: parentPath, assets });
}

export async function projectRemovalImpact(projectId: string, path: string) {
  const value = await getJson(projectPath(projectId) + '?' + new URLSearchParams({ path, view: 'impact' }));
  if (!isRecord(value) || typeof value.impact_token !== 'string' || !Number.isSafeInteger(value.affected_folders) ||
      !Number.isSafeInteger(value.affected_references)) throw new ApiError('schema');
  return value as { impact_token: string; affected_folders: number; affected_references: number };
}

export function deleteProjectItem(projectId: string, nodeId?: string, impactToken?: string) {
  return requestJson(nodeId === undefined ? projectPath(projectId) : nodePath(projectId, nodeId), 'DELETE',
    impactToken ? { expected_impact: impactToken } : {});
}
