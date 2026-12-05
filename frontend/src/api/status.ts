import { ApiError, getJson, isRecord, requestJson } from './client';
export interface AstroStatus {
  extension: { id: string; version: string };
  api_version: 'v1'; status: 'ok' | 'degraded';
  runtime: { node_registered: boolean; routes_registered: boolean };
  capabilities: Record<string, { available: boolean; reason: string | null }>;
  storage: { status: 'not_open' | 'opening' | 'waiting_retry' | 'waiting_user' | 'ready' | 'failed' | 'closing' | 'closed' };
}
export function parseStatus(value: unknown): AstroStatus {
  if (!isRecord(value) || !isRecord(value.extension) ||
    value.extension.id !== 'ComfyUI_AstroPhoto' || typeof value.extension.version !== 'string' ||
    value.api_version !== 'v1' || !['ok', 'degraded'].includes(String(value.status)) ||
    !isRecord(value.runtime) || typeof value.runtime.node_registered !== 'boolean' ||
    typeof value.runtime.routes_registered !== 'boolean' || !isRecord(value.capabilities) ||
    !Object.values(value.capabilities).every(c => isRecord(c) && typeof c.available === 'boolean' && (c.reason === null || typeof c.reason === 'string')))
    throw new ApiError('schema');
  return value as unknown as AstroStatus;
}
export async function fetchStatus(signal?: AbortSignal) { return parseStatus(await getJson('/astrophoto/v1/status', signal)); }

export type StorageLifecycle = {
  status: string; lifecycle_status: string; step: string | null;
  data_root: { path: string }; error: { code: string; message: string; details?: Record<string, unknown>; diagnostic_id?: string | null } | null;
  notice_error?: { code: string; message: string; diagnostic_id?: string | null } | null;
  next_retry_at: string | null; notices: { id: string; type: string; created_at: string; details: Record<string, unknown> }[];
};
export async function fetchStorageLifecycle(signal?: AbortSignal): Promise<StorageLifecycle> {
  const value = await getJson('/astrophoto/v1/storage/lifecycle', signal);
  if (!isRecord(value) || typeof value.lifecycle_status !== 'string' || !isRecord(value.data_root) ||
      typeof value.data_root.path !== 'string') throw new ApiError('schema');
  return value as unknown as StorageLifecycle;
}
export async function openPanelStorage(signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/open', 'POST', {}, signal);
}
export async function recoverDatabase(path: string, signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/recovery/database', 'POST', { source_path: path }, signal);
}
export async function acknowledgeNotices(ids: string[], signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/notices/acknowledge', 'POST', { notice_ids: ids }, signal);
}
