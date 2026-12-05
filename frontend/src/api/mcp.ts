import { getJson, isRecord, requestJson } from './client';

export type McpConnection = { id: string; role: string | null; state: string; operation: string | null };
export type McpStatus = { status: 'stopped' | 'starting' | 'running' | 'failed' | 'stopping'; url: string; error: { code: string; message: string; repair_command?: string } | null; connections: McpConnection[] };

export async function fetchMcp(signal?: AbortSignal): Promise<McpStatus> {
  const value = await getJson('/astrophoto/v1/mcp', signal);
  if (!isRecord(value) || typeof value.status !== 'string' || !['stopped', 'starting', 'running', 'failed', 'stopping'].includes(value.status) || typeof value.url !== 'string' || !Array.isArray(value.connections)) throw new Error('Invalid MCP status');
  return value as McpStatus;
}
export async function retryMcp(signal?: AbortSignal): Promise<void> {
  await requestJson('/astrophoto/v1/mcp/retry', 'POST', {}, signal);
}
