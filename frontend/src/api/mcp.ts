import { ApiError, isRecord, requestJson, requestParsedJson } from './client';

export type McpConnection = { id: string; role: string | null; state: string; operation: string | null };
export type McpStatus = { status: 'stopped' | 'starting' | 'running' | 'failed' | 'stopping'; url: string; error: { code: string; message: string; repair_command?: string } | null; connections: McpConnection[]; registrations: (string | null)[]; unassociated_registration: boolean; canvas_changes: { session_id: string; target_id: string; role: string | null }[] };

export function fetchMcp(signal?: AbortSignal): Promise<McpStatus> {
  return requestParsedJson('/astrophoto/v1/mcp', 'GET', parseMcp, { signal });
}

function parseMcp(value: unknown): McpStatus {
  if (!isRecord(value) || typeof value.status !== 'string' || !['stopped', 'starting', 'running', 'failed', 'stopping'].includes(value.status) ||
      typeof value.url !== 'string' || !Array.isArray(value.connections) || !Array.isArray(value.registrations) || typeof value.unassociated_registration !== 'boolean' || !Array.isArray(value.canvas_changes) ||
      !value.registrations.every(row => row === null || typeof row === 'string') ||
      !value.canvas_changes.every(row => isRecord(row) && typeof row.session_id === 'string' && typeof row.target_id === 'string' && (row.role === null || typeof row.role === 'string')) ||
      !(value.error === null || isRecord(value.error) && typeof value.error.code === 'string' && typeof value.error.message === 'string' &&
        (value.error.repair_command === undefined || typeof value.error.repair_command === 'string')) ||
      !value.connections.every(row => isRecord(row) && typeof row.id === 'string' &&
        (row.role === null || typeof row.role === 'string') && typeof row.state === 'string' &&
        (row.operation === null || typeof row.operation === 'string'))) throw new ApiError('schema');
  return value as McpStatus;
}
export async function retryMcp(signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/mcp/retry', 'POST', {}, signal);
}
