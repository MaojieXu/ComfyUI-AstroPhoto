import { ApiError, getJson, isRecord, requestJson } from './client';
export interface AstroStatus {
  extension: { id: string; version: string };
  api_version: 'v1'; status: 'ok' | 'degraded';
  runtime: { node_registered: boolean; routes_registered: boolean };
  capabilities: Record<string, { available: boolean; reason: string | null }>;
  compatibility: {
    state: 'supported' | 'unsupported' | 'unverified';
    components: { component: string; label: string; detected: string | null; supported: boolean;
      state: 'supported' | 'unsupported' | 'unverified' | 'unavailable'; range: string }[];
  };
  storage: { status: 'not_open' | 'opening' | 'waiting_retry' | 'waiting_user' | 'ready' | 'relocating' | 'resetting' | 'closing' | 'closed' };
}
export function parseStatus(value: unknown): AstroStatus {
  if (!isRecord(value) || !isRecord(value.extension) ||
    value.extension.id !== 'ComfyUI_AstroPhoto' || typeof value.extension.version !== 'string' ||
    value.api_version !== 'v1' || !['ok', 'degraded'].includes(String(value.status)) ||
    !isRecord(value.runtime) || typeof value.runtime.node_registered !== 'boolean' ||
    typeof value.runtime.routes_registered !== 'boolean' || !isRecord(value.storage) ||
    !['not_open', 'opening', 'waiting_retry', 'waiting_user', 'ready', 'relocating', 'resetting', 'closing', 'closed'].includes(String(value.storage.status)) ||
    !isRecord(value.capabilities) ||
    !Object.values(value.capabilities).every(c => isRecord(c) && typeof c.available === 'boolean' && (c.reason === null || typeof c.reason === 'string')) ||
    !isRecord(value.compatibility) || !['supported', 'unsupported', 'unverified'].includes(String(value.compatibility.state)) ||
    !Array.isArray(value.compatibility.components) || !value.compatibility.components.every(c => isRecord(c) &&
      typeof c.component === 'string' && typeof c.label === 'string' && (c.detected === null || typeof c.detected === 'string') &&
      typeof c.supported === 'boolean' && ['supported', 'unsupported', 'unverified', 'unavailable'].includes(String(c.state)) &&
      typeof c.range === 'string'))
    throw new ApiError('schema');
  return value as unknown as AstroStatus;
}
export async function fetchStatus(signal?: AbortSignal) { return parseStatus(await getJson('/astrophoto/v1/status', signal)); }

type StorageFailure = { code: string; message: string; details?: Record<string, unknown>; diagnostic_id?: string | null };
export type StorageLifecycle = {
  status: string; lifecycle_status: string; step: string | null;
  data_root: { path: string }; error: StorageFailure | null;
  notice_error?: { code: string; message: string; diagnostic_id?: string | null } | null;
  next_retry_at: string | null; notices: { id: string; type: string; created_at: string; details: Record<string, unknown> }[];
  relocation?: DataRootRelocation | null;
  reset?: { step: string; backup_path: string | null; moved: string[]; error?: StorageFailure | null;
    copied_bytes?: number | null; total_bytes?: number | null;
    workspace_path?: string | null; workspace_created?: boolean; pending?: boolean;
    backup_available?: boolean; backup_reselect?: boolean } | null;
};
export async function fetchStorageLifecycle(signal?: AbortSignal): Promise<StorageLifecycle> {
  const value = await getJson('/astrophoto/v1/storage/lifecycle', signal);
  if (!isRecord(value) || typeof value.lifecycle_status !== 'string' || !isRecord(value.data_root) ||
      typeof value.data_root.path !== 'string') throw new ApiError('schema');
  if (value.relocation !== undefined && value.relocation !== null) {
    const relocation = value.relocation;
    if (!isRecord(relocation) || typeof relocation.source !== 'string' || typeof relocation.target !== 'string' ||
        typeof relocation.step !== 'string' ||
        !['processed', 'total', 'copy_bytes', 'files'].every(key =>
          typeof relocation[key] === 'number' && Number.isSafeInteger(relocation[key]) && Number(relocation[key]) >= 0))
      throw new ApiError('schema');
  }
  if (value.reset !== undefined && value.reset !== null) {
    const reset = value.reset;
    if (!isRecord(reset) || typeof reset.step !== 'string' ||
        (reset.backup_path !== null && typeof reset.backup_path !== 'string') ||
        !Array.isArray(reset.moved) || !reset.moved.every(path => typeof path === 'string')) throw new ApiError('schema');
  }
  return value as unknown as StorageLifecycle;
}
export async function openPanelStorage(signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/open', 'POST', {}, signal);
}
export async function recoverDatabase(sourcePath: string, signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/recovery/database', 'POST', { source_path: sourcePath }, signal);
}
export async function resetStorage(backupDirectory?: string, backupId?: string): Promise<void> {
  await requestJson('/astrophoto/v1/storage/reset', 'POST', backupDirectory
    ? { backup_directory: backupDirectory, backup_id: backupId } : {}, undefined, null);
}
export async function acknowledgeNotices(ids: string[], signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/notices/acknowledge', 'POST', { notice_ids: ids }, signal);
}

export type DataRootRelocation = {
  source: string;
  target: string;
  step: string;
  processed: number;
  total: number;
  copy_bytes: number;
  files: number;
};

export type DataRootPreflight = {
  source: string;
  target: string;
  copy_bytes: number;
  free_bytes: number;
  files: number;
  external_workspaces: string[];
};

export async function preflightDataRoot(target: string, signal: AbortSignal): Promise<DataRootPreflight> {
  const value = await requestJson('/astrophoto/v1/storage/data-root/preflight', 'POST', { target_path: target }, signal, null);
  if (!isRecord(value) || typeof value.source !== 'string' || typeof value.target !== 'string' ||
      typeof value.copy_bytes !== 'number' || !Number.isSafeInteger(value.copy_bytes) || value.copy_bytes < 0 ||
      typeof value.free_bytes !== 'number' || !Number.isSafeInteger(value.free_bytes) || value.free_bytes < 0 ||
      typeof value.files !== 'number' || !Number.isSafeInteger(value.files) || value.files < 0 ||
      !Array.isArray(value.external_workspaces) || !value.external_workspaces.every(path => typeof path === 'string'))
    throw new ApiError('schema');
  return value as DataRootPreflight;
}

export async function moveDataRoot(target: string, signal: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/data-root/move', 'POST', { target_path: target }, signal, null);
}
