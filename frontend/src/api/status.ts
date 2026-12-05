import { ApiError, getJson, isRecord, requestJson } from './client';
export interface AstroStatus {
  extension: { id: string; version: string };
  api_version: 'v1'; status: 'ok' | 'degraded';
  runtime: { node_registered: boolean; routes_registered: boolean };
  capabilities: Record<string, { available: boolean; reason: string | null }>;
  storage: { status: 'not_open' | 'opening' | 'ready' | 'failed' | 'closing' | 'closed' };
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

/** Open the data directory only when the AstroPhoto panel is opened. */
export async function openPanelStorage(signal: AbortSignal): Promise<void> {
  const status = await fetchStatus(signal);
  if (!isRecord(status.storage) || !['not_open', 'opening', 'ready', 'failed', 'closing', 'closed'].includes(String(status.storage.status))) throw new ApiError('schema');
  if (status.storage.status !== 'ready') {
    const receipt = await requestJson('/astrophoto/v1/storage/open', 'POST', {}, signal, null);
    if (!isRecord(receipt) || receipt.status !== 'ready' || receipt.lifecycle_status !== 'ready' ||
      typeof receipt.storage_instance_id !== 'string') throw new ApiError('schema');
  }
}
