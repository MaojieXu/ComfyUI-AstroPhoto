import { requestBinary } from './client';

export type DiagnosticKind =
  | 'trace_id' | 'prompt_id' | 'operation_id' | 'request_id'
  | 'mcp_call_id' | 'preview_id';

export type DiagnosticSelector = { kind: DiagnosticKind; id: string; node_id?: string; occurred_at?: string };

export type DiagnosticsArchive = { blob: Blob; filename: string };

/** Read the current session log, including when the library is not open. */
export async function fetchSessionLog(signal?: AbortSignal): Promise<DiagnosticsArchive> {
  const { blob, headers } = await requestBinary('/astrophoto/v1/diagnostics/session-log', 'GET', undefined, signal);
  const filename = headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1] ?? 'astrophoto.jsonl';
  return { blob, filename };
}

/** Download a fresh snapshot when the user requests it. */
export async function downloadSessionLog(): Promise<void> {
  saveArchive(await fetchSessionLog());
}

export function saveArchive(archive: DiagnosticsArchive) {
  const url = URL.createObjectURL(archive.blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = archive.filename;
  link.rel = 'noopener';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
