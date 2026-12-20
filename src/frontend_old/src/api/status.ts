import { ApiError, isRecord, requestJson, requestParsedJson } from './client';
export interface AstroStatus {
  extension: { id: string; version: string };
  api_version: 'v1'; status: 'ok' | 'degraded';
  runtime: { node_registered: boolean; routes_registered: boolean };
  capabilities: Record<string, { available: boolean; reason: string | null }>;
  storage: { status: 'not_open' | 'opening' | 'waiting_retry' | 'waiting_user' | 'ready' | 'resetting' | 'closing' | 'closed' };
}
export function parseStatus(value: unknown): AstroStatus {
  if (!isRecord(value) || !isRecord(value.extension) ||
    value.extension.id !== 'ComfyUI_AstroPhoto' || typeof value.extension.version !== 'string' ||
    value.api_version !== 'v1' || !['ok', 'degraded'].includes(String(value.status)) ||
    !isRecord(value.runtime) || typeof value.runtime.node_registered !== 'boolean' ||
    typeof value.runtime.routes_registered !== 'boolean' || !isRecord(value.storage) ||
    !['not_open', 'opening', 'waiting_retry', 'waiting_user', 'ready', 'resetting', 'closing', 'closed'].includes(String(value.storage.status)) ||
    !isRecord(value.capabilities) ||
    !Object.values(value.capabilities).every(c => isRecord(c) && typeof c.available === 'boolean' && (c.reason === null || typeof c.reason === 'string')))
    throw new ApiError('schema');
  return value as unknown as AstroStatus;
}
export function fetchStatus(signal?: AbortSignal) {
  return requestParsedJson('/astrophoto/v1/status', 'GET', parseStatus, { signal });
}

type StorageFailure = { code: string; message: string; details?: Record<string, unknown>;
  stage?: string; reason_code?: string };
export type StorageLifecycle = {
  status: string; lifecycle_status: string; step: string | null;
  data_root: { path: string }; error: StorageFailure | null;
  notice_error?: StorageFailure | null;
  next_retry_at: string | null; notices: { id: string; type: string; created_at: string; details: Record<string, unknown> }[];
  reset?: { step: string; backup_path: string | null; error?: StorageFailure | null; pending?: boolean } | null;
};
export function fetchStorageLifecycle(signal?: AbortSignal): Promise<StorageLifecycle> {
  return requestParsedJson('/astrophoto/v1/storage/lifecycle', 'GET', parseLifecycle, { signal });
}

function parseLifecycle(value: unknown): StorageLifecycle {
  if (!isRecord(value) || typeof value.lifecycle_status !== 'string' || !isRecord(value.data_root) ||
      typeof value.data_root.path !== 'string') throw new ApiError('schema');
  if (value.reset !== undefined && value.reset !== null) {
    const reset = value.reset;
    if (!isRecord(reset) || typeof reset.step !== 'string' ||
        (reset.backup_path !== null && typeof reset.backup_path !== 'string') ||
        (reset.pending !== undefined && typeof reset.pending !== 'boolean')) throw new ApiError('schema');
  }
  return value as unknown as StorageLifecycle;
}
export async function openPanelStorage(signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/open', 'POST', {}, signal);
}
export async function recoverDatabase(sourcePath: string, signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/recovery/database', 'POST', { source_path: sourcePath }, signal);
}
export async function resetStorage(): Promise<void> {
  await requestJson('/astrophoto/v1/storage/reset', 'POST',
    {}, undefined, null);
}
export async function acknowledgeNotices(ids: string[], signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/notices/acknowledge', 'POST', { notice_ids: ids }, signal);
}
