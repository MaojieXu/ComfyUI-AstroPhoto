import { ApiError, isRecord, requestParsedJson } from './client';

export type Workspace = {
  id: string; name: string; root_path: string; status: string; enabled: boolean;
  revision: number; is_default: boolean; free_bytes: number | null; missing_count?: number; underlying_status?: string;
  quota_bytes?: number | null; used_bytes?: number; reserved_bytes?: number;
};
export type Operation = { operation_id: string; kind: 'import'; phase: string };
export type Volume = {
  id: string; workspace_ids: string[]; quota_bytes: number | null; used_bytes: number;
  reserved_bytes: number; remaining_quota_bytes: number | null; free_bytes: number; available_bytes: number;
};
export type Storage = {
  status: 'ready' | 'degraded'; data_root: { path: string; source: string }; database: { assets: string };
  pending_deletion_cleanup: number;
  settings_revision: number; default_workspace_id: string; workspaces: Workspace[];
  cache: { path: string; status: string; max_size_gb: number; used_bytes: number | null; session_managed?: boolean };
  capabilities: { write: boolean; import: boolean }; operations: Operation[];
  volumes?: Volume[];
};
export type Receipt = Operation & {
  status?: 'queued' | 'running' | 'completed' | 'partial' | 'failed' | 'cancelled';
  origin?: 'agent' | 'browser';
  cancel_requested?: boolean;
  cancellable?: boolean;
  uncertain?: boolean;
  created_ns?: number;
  error: { code: string } | null;
  receipt: Record<string, unknown>;
};
const prefix = '/astrophoto/v1';
export type DirectoryListing = { path: string | null; parent: string | null;
  directories: { name: string; path: string }[]; files: { name: string; path: string }[] };

export async function browseDirectory(path: string | null, includeFiles: boolean, signal: AbortSignal): Promise<DirectoryListing> {
  const params = new URLSearchParams();
  if (includeFiles) params.set('files', '1');
  if (path !== null) params.set('path', path);
  const query = params.toString();
  return requestParsedJson(prefix + '/storage/directories' + (query ? '?' + query : ''), 'GET',
    data => parseDirectory(data, path, includeFiles), { signal });
}

function parseDirectory(data: unknown, path: string | null, includeFiles: boolean): DirectoryListing {
  const validEntries = (value: unknown): value is { name: string; path: string }[] => Array.isArray(value) && value.every(item =>
    isRecord(item) && typeof item.name === 'string' && typeof item.path === 'string');
  if (!isRecord(data) || !(data.path === null || typeof data.path === 'string') ||
      (path === null) !== (data.path === null) || !(data.parent === null || typeof data.parent === 'string') ||
      !validEntries(data.directories) || (includeFiles && (data.path === null
        ? data.files !== undefined && !validEntries(data.files) : !validEntries(data.files)))) throw new ApiError('schema');
  return { path: data.path as string | null, parent: data.parent as string | null,
    directories: data.directories, files: includeFiles && Array.isArray(data.files) ? data.files : [] };
}
const count = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0;
const nonnegativeInteger = (value: unknown): value is number => Number.isSafeInteger(value) && Number(value) >= 0;
const phases = ['queued', 'preparing', 'copying', 'verifying', 'publishing', 'importing', 'paused', 'committed', 'completed', 'failed', 'cancelled'];
const bytes = (value: unknown) => value === null || count(value);
const strings = (object: Record<string, unknown>, keys: string[]) => keys.every(key => typeof object[key] === 'string');

function operation(value: unknown): value is Operation {
  return isRecord(value) && strings(value, ['operation_id', 'phase']) && typeof value.phase === 'string' && phases.includes(value.phase) &&
    value.kind === 'import';
}

export function fetchStorage(signal?: AbortSignal): Promise<Storage> {
  return requestParsedJson(prefix + '/storage', 'GET', parseStorage, { signal });
}

function parseStorage(data: unknown): Storage {
  if (isRecord(data) && typeof data.reason === 'string') throw new ApiError(data.reason);
  if (!isRecord(data) || typeof data.status !== 'string' || !['ready', 'degraded'].includes(data.status) ||
    !isRecord(data.data_root) || !strings(data.data_root, ['path', 'source']) ||
    !isRecord(data.database) || !strings(data.database, ['assets']) || !nonnegativeInteger(data.pending_deletion_cleanup) ||
    !nonnegativeInteger(data.settings_revision) ||
    typeof data.default_workspace_id !== 'string' || !Array.isArray(data.workspaces) ||
    !data.workspaces.every(ws => isRecord(ws) && strings(ws, ['id', 'name', 'root_path', 'status']) &&
      typeof ws.enabled === 'boolean' && typeof ws.is_default === 'boolean' && nonnegativeInteger(ws.revision) && bytes(ws.free_bytes)) ||
    !isRecord(data.cache) || !strings(data.cache, ['path', 'status']) || !count(data.cache.max_size_gb) || !bytes(data.cache.used_bytes) ||
    !isRecord(data.capabilities) || typeof data.capabilities.write !== 'boolean' || typeof data.capabilities.import !== 'boolean' ||
    !Array.isArray(data.operations) || !data.operations.every(operation) ||
    (data.volumes !== undefined && (!Array.isArray(data.volumes) || !data.volumes.every(volume =>
      isRecord(volume) && typeof volume.id === 'string' && Array.isArray(volume.workspace_ids) &&
      volume.workspace_ids.every((id: unknown) => typeof id === 'string') && bytes(volume.quota_bytes) &&
      count(volume.used_bytes) && count(volume.reserved_bytes) && bytes(volume.remaining_quota_bytes) &&
      count(volume.free_bytes) && count(volume.available_bytes))))) throw new ApiError('schema');
  return data as Storage;
}

export async function mutate(path: string, body: Record<string, unknown>, signal: AbortSignal, method = 'POST', timeoutMs?: number | null) {
  return requestParsedJson(prefix + path, method, mutationReceipt, { body, signal, timeoutMs });
}

function mutationReceipt(data: unknown) {
  if (!isRecord(data) || typeof data.request_id !== 'string') throw new ApiError('schema');
  return data;
}

export async function removalPreview(id: string, revision: number, signal: AbortSignal) {
  return requestParsedJson(prefix + '/storage/locations/' + encodeURIComponent(id) + '/removal-impact',
    'POST', parseRemovalPreview, { body: { expected_revision: revision }, signal });
}

function parseRemovalPreview(value: unknown) {
  const data = mutationReceipt(value);
  const { path, offline, impact_revision, files, projects, calibrations } = data;
  const entries = (value: unknown): value is string[] =>
    Array.isArray(value) && value.every(entry => typeof entry === 'string');
  if (typeof path !== 'string' || typeof offline !== 'boolean' || typeof impact_revision !== 'string' ||
      !entries(files) || !entries(projects) || !entries(calibrations)) throw new ApiError('schema');
  return { path, offline, impact_revision, files, projects, calibrations };
}

export function operationPath(job: Operation) {
  const path = '/assets/imports';
  return path + '/' + encodeURIComponent(job.operation_id);
}

function validReceipt(value: unknown): value is Record<string, unknown> {
  if (!isRecord(value)) return false;
  if (!['processed', 'total', 'copied', 'failed', 'skipped', 'retryable'].every(key => !(key in value) || nonnegativeInteger(value[key]))) return false;
  if (value.binding_error !== undefined && value.binding_error !== null &&
      (!isRecord(value.binding_error) || typeof value.binding_error.code !== 'string' || !value.binding_error.code)) return false;
  return value.errors === undefined || Array.isArray(value.errors) &&
    value.errors.every(error => isRecord(error) && nonnegativeInteger(error.entry) && error.entry > 0 &&
      typeof error.code === 'string' && !!error.code);
}

export function isPartialReceipt(job: Receipt): boolean {
  if (job.kind === 'import' && job.receipt.direct_import !== true) return job.status === 'partial';
  return job.phase === 'completed' && typeof job.receipt.failed === 'number' && job.receipt.failed > 0;
}

function validStatus(value: Record<string, unknown>): boolean {
  if (value.cancellable !== undefined && typeof value.cancellable !== 'boolean') return false;
  if (value.uncertain !== undefined && typeof value.uncertain !== 'boolean') return false;
  // Nanosecond timestamps exceed JavaScript's safe integer range; their
  // approximate numeric value is sufficient for ordering tasks.
  if (value.created_ns !== undefined && !(typeof value.created_ns === 'number' && Number.isInteger(value.created_ns) && value.created_ns >= 0)) return false;
  if (value.status === undefined) return value.kind !== 'import' ||
    isRecord(value.receipt) && value.receipt.direct_import === true;
  return typeof value.status === 'string' &&
    ['queued', 'running', 'completed', 'partial', 'failed', 'cancelled'].includes(value.status);
}

export function fetchReceipt(job: Operation, signal: AbortSignal): Promise<Receipt> {
  return requestParsedJson(prefix + operationPath(job), 'GET', data => parseReceipt(data, job), { signal });
}

function parseReceipt(data: unknown, job: Operation): Receipt {
  if (!isRecord(data) || !validStatus(data) || data.operation_id !== job.operation_id || data.kind !== job.kind ||
    (data.origin !== undefined && data.origin !== 'agent' && data.origin !== 'browser') ||
    (data.cancel_requested !== undefined && typeof data.cancel_requested !== 'boolean') ||
    !validReceipt(data.receipt) || (data.error !== null && (!isRecord(data.error) || typeof data.error.code !== 'string' || !data.error.code)) ||
    !operation(data)) throw new ApiError('schema');
  return data as Receipt;
}

export function fetchOperations(signal: AbortSignal): Promise<Receipt[]> {
  return requestParsedJson(prefix + '/storage/operations', 'GET', parseOperations, { signal, background: 'tasks' });
}

function parseOperations(data: unknown): Receipt[] {
  if (!isRecord(data) || !Array.isArray(data.operations) || !data.operations.every(value => {
    if (!isRecord(value)) return false;
    const { receipt, error } = value;
    return operation(value) && validStatus(value) && validReceipt(receipt) &&
      (error === null || isRecord(error) && typeof error.code === 'string' && !!error.code);
  })) throw new ApiError('schema');
  return data.operations as Receipt[];
}
