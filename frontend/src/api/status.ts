import { ApiError, isRecord, requestJson, requestParsedJson } from './client';
import { beginNotificationObservation, observeNotificationGeneration } from './notificationReporting';
export interface AstroStatus {
  notification_generation?: string | null;
  notification_alias?: string | null;
  extension: { id: string; version: string };
  api_version: 'v1'; status: 'ok' | 'degraded';
  runtime: { node_registered: boolean; routes_registered: boolean };
  capabilities: Record<string, { available: boolean; reason: string | null }>;
  compatibility: {
    state: 'supported' | 'unsupported' | 'unverified';
    components: { component: string; label: string; detected: string | null; supported: boolean;
      state: 'supported' | 'unsupported' | 'unverified' | 'unavailable'; range: string }[];
  };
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
    !Object.values(value.capabilities).every(c => isRecord(c) && typeof c.available === 'boolean' && (c.reason === null || typeof c.reason === 'string')) ||
    !isRecord(value.compatibility) || !['supported', 'unsupported', 'unverified'].includes(String(value.compatibility.state)) ||
    !Array.isArray(value.compatibility.components) || !value.compatibility.components.every(c => isRecord(c) &&
      typeof c.component === 'string' && typeof c.label === 'string' && (c.detected === null || typeof c.detected === 'string') &&
      typeof c.supported === 'boolean' && ['supported', 'unsupported', 'unverified', 'unavailable'].includes(String(c.state)) &&
      typeof c.range === 'string'))
    throw new ApiError('schema');
  return value as unknown as AstroStatus;
}
export async function fetchStatus(signal?: AbortSignal) {
  const observation = beginNotificationObservation();
  const status = await requestParsedJson('/astrophoto/v1/status', 'GET', parseStatus, { signal });
  observeNotificationGeneration(status.notification_generation, status.notification_alias, observation);
  return status;
}

type StorageFailure = { code: string; message: string; details?: Record<string, unknown>; event_id?: string | null };
export type StorageLifecycle = {
  notification_generation?: string | null;
  notification_alias?: string | null;
  status: string; lifecycle_status: string; step: string | null;
  data_root: { path: string }; error: StorageFailure | null;
  notice_error?: { code: string; message: string; event_id?: string | null } | null;
  next_retry_at: string | null; notices: { id: string; type: string; created_at: string; details: Record<string, unknown> }[];
  reset?: { step: string; backup_path: string | null; moved: string[]; error?: StorageFailure | null;
    copied_bytes?: number | null; total_bytes?: number | null;
    workspace_path?: string | null; workspace_created?: boolean; pending?: boolean;
    backup_available?: boolean; backup_reselect?: boolean } | null;
};
export async function fetchStorageLifecycle(signal?: AbortSignal): Promise<StorageLifecycle> {
  const observation = beginNotificationObservation();
  const lifecycle = await requestParsedJson('/astrophoto/v1/storage/lifecycle', 'GET', parseLifecycle, { signal });
  observeNotificationGeneration(lifecycle.notification_generation, lifecycle.notification_alias, observation);
  return lifecycle;
}

function parseLifecycle(value: unknown): StorageLifecycle {
  if (!isRecord(value) || typeof value.lifecycle_status !== 'string' || !isRecord(value.data_root) ||
      typeof value.data_root.path !== 'string') throw new ApiError('schema');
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
  await requestJson('/astrophoto/v1/storage/reset', 'POST',
    { backup_directory: backupDirectory, backup_id: backupId }, undefined, null);
}
export async function acknowledgeNotices(ids: string[], signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/storage/notices/acknowledge', 'POST', { notice_ids: ids }, signal);
}
