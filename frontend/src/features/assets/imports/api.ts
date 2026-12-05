import { app } from '../../../host/comfy';
import { ApiError, getJson, httpError, isRecord, requestJson } from '../../../api/client';
import type { CalibrationComparison } from '../api';

export type ImportPreview = {
  calibration?: CalibrationComparison[];
  file_count: number; failed: number; size_bytes: number; preview_id: string;
  workspace_id?: string | null;
  skipped?: number; errors?: { entry: number; code: string }[];
};

const base = '/astrophoto/v1/library/direct-imports';
export type DirectPreview = ImportPreview & { workspaces: { workspace_id: string; lane: string; file_count: number; size_bytes: number }[] };
export type ImportTicket = { preview_id: string; idempotency_key: string };
export type DirectEntry = {
  id: string; index: number; name: string; size_bytes: number; last_modified_ms?: number;
  workspace_id: string; lane: string; status: 'pending' | 'failed' | 'copied'; error: string | null;
};
export type DirectJob = {
  id: string; phase: 'paused' | 'importing' | 'completed' | 'cancelled'; group_id: string | null; entries: DirectEntry[];
  binding_error: { code: string; master_ids: string[] } | null;
  project_reference?: string;
  project_error?: { code: string };
};
const count = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) >= 0;
const path = (id: string) => base + '/' + encodeURIComponent(id);

export async function previewDirectImport(fields: Record<string, unknown>, signal: AbortSignal): Promise<DirectPreview> {
  const data = await requestJson(base + '/preview', 'POST', fields, signal, 60000);
  if (!isRecord(data) || typeof data.preview_id !== 'string' || !count(data.file_count) || !count(data.failed) ||
      !count(data.size_bytes) || !Array.isArray(data.workspaces) || !data.workspaces.every(row =>
        isRecord(row) && typeof row.workspace_id === 'string' && typeof row.lane === 'string' && count(row.file_count) && count(row.size_bytes)))
    throw new ApiError('schema');
  return data as DirectPreview;
}

function job(data: unknown, expectedId: string): DirectJob {
  if (!isRecord(data) || data.id !== expectedId || typeof data.phase !== 'string' ||
      !['paused', 'importing', 'completed', 'cancelled'].includes(data.phase) ||
      !(data.group_id === null || typeof data.group_id === 'string') ||
      !(data.binding_error === null || (isRecord(data.binding_error) && typeof data.binding_error.code === 'string' &&
        Array.isArray(data.binding_error.master_ids) && data.binding_error.master_ids.every(id => typeof id === 'string'))) ||
      !(data.project_reference === undefined || typeof data.project_reference === 'string') ||
      !(data.project_error === undefined || isRecord(data.project_error) && typeof data.project_error.code === 'string') ||
      !Array.isArray(data.entries) || !data.entries.every(entry => isRecord(entry) &&
        typeof entry.id === 'string' && count(entry.index) && typeof entry.name === 'string' && count(entry.size_bytes) &&
        typeof entry.workspace_id === 'string' && typeof entry.lane === 'string' &&
        (entry.last_modified_ms === undefined || Number.isSafeInteger(entry.last_modified_ms)) &&
        typeof entry.status === 'string' && ['copied', 'failed', 'pending'].includes(entry.status) &&
        (entry.status === 'failed' ? typeof entry.error === 'string' : entry.error === null)) ||
      new Set(data.entries.map(entry => entry.id)).size !== data.entries.length ||
      new Set(data.entries.map(entry => entry.index)).size !== data.entries.length)
    throw new ApiError('schema');
  return data as DirectJob;
}
export async function startDirectImport(ticket: ImportTicket, signal: AbortSignal) {
  return job(await requestJson(base, 'POST', ticket, signal, 60000), ticket.preview_id);
}
export async function readDirectImport(id: string, signal: AbortSignal) {
  return job(await getJson(path(id), signal, 'no-store'), id);
}
export async function cancelDirectImport(id: string, signal: AbortSignal) {
  return job(await requestJson(path(id), 'DELETE', undefined, signal, null), id);
}
export async function writeDirectFile(id: string, entry: DirectEntry, file: File, workspace: string, signal: AbortSignal) {
  const query = workspace === entry.workspace_id ? '' : '?workspace_id=' + encodeURIComponent(workspace);
  const dest = path(id) + '/files/' + encodeURIComponent(entry.id) + query;
  let response: Response;
  try {
    response = await app.api.fetchApi(dest, { method: 'PUT', body: file, signal,
      headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/octet-stream' } });
  } catch (reason) {
    if (signal.aborted) throw reason;
    throw new ApiError('network');
  }
  if (!response.ok) {
    const error = await httpError(response);
    if (signal.aborted) throw new DOMException('Aborted', 'AbortError');
    throw error;
  }
  const data = await response.json().catch(() => null);
  if (signal.aborted) throw new DOMException('Aborted', 'AbortError');
  if (!isRecord(data) || data.id !== entry.id || data.status !== 'copied' || typeof data.workspace_id !== 'string')
    throw new ApiError('schema');
  return data.workspace_id;
}
