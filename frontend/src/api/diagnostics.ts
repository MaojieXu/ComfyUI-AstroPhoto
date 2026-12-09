import { app } from '../host/comfy';
import { ApiError, getJson, httpError, requestBinary } from './client';

// The public surfaces query node and task references; processing bundles may
// pass any other host-supported selector kind at their own boundary.
export type DiagnosticKind =
  | 'event_id' | 'trace_id' | 'prompt_id' | 'operation_id' | 'request_id'
  | 'mcp_call_id' | 'preview_id';

export type DiagnosticSelector = { kind: DiagnosticKind; id: string; node_id?: string; occurred_at?: string };

export type EvidenceNote = { code: string; event_id?: string; id_kind?: string; id?: string };

export type SearchItem = {
  event_id: string; occurred_at_ms: number; source: string; event_name: string; level: string;
  outcome?: string; stage?: string; error_code?: string; reason_code?: string; ids: Record<string, string>;
};

export type DiagnosticEvent = SearchItem & {
  ingested_at_ms: number; phase: string; attrs: Record<string, unknown>;
  duration_ms?: number; failure_role?: string; cause_event_id?: string; node_type?: string;
  attachment?: Record<string, unknown>;
};

export type OperationProjection = {
  operation_id: string; kind: string; phase: string; counts: Record<string, number>;
  error_code?: string; created_at_ms?: number; finished_at_ms?: number;
};

export type DiagnosticDetail = {
  status: 'found' | 'partial' | 'no_match' | 'unverifiable';
  selector: { kind: DiagnosticKind; id: string; node_id?: string };
  events: DiagnosticEvent[];
  evidence_notes: EvidenceNote[];
  summary?: SearchItem;
  operation?: OperationProjection;
  next_cursor?: string;
};

export type SearchPage = { items: SearchItem[]; evidence_notes: EvidenceNote[]; next_cursor?: string };

export type DiagnosticsArchive = { blob: Blob; filename: string };

const DETAIL_FIELDS: Array<[string, (value: unknown) => boolean]> = [
  ['status', value => ['found', 'partial', 'no_match', 'unverifiable'].includes(String(value))],
  ['events', value => Array.isArray(value)],
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function parseDetail(value: unknown): DiagnosticDetail {
  if (!isRecord(value) || !DETAIL_FIELDS.every(([key, check]) => check(value[key]))) {
    throw new ApiError('schema');
  }
  return value as unknown as DiagnosticDetail;
}

function parseSearch(value: unknown): SearchPage {
  if (!isRecord(value) || !Array.isArray(value.items) || !isRecord(value.selector ?? {})) {
    if (!isRecord(value) || !Array.isArray(value.items)) throw new ApiError('schema');
  }
  return value as unknown as SearchPage;
}

/** Query one diagnostic selector; failures keep their HTTP status and request id. */
export async function getDiagnostics(selector: DiagnosticSelector, signal?: AbortSignal): Promise<DiagnosticDetail> {
  return parseDetail(await post('/astrophoto/v1/diagnostics/get', selector, signal));
}

/** Search recent primary failures. */
export async function searchDiagnostics(body: Record<string, unknown>, signal?: AbortSignal): Promise<SearchPage> {
  return parseSearch(await post('/astrophoto/v1/diagnostics/search', body, signal));
}

async function post(path: string, body: unknown, signal?: AbortSignal): Promise<unknown> {
  let response: Response;
  try {
    response = await app.api.fetchApi(path, {
      method: 'POST', signal,
      headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError('network');
  }
  if (!response.ok) throw await httpError(response);
  try {
    return await response.json();
  } catch {
    throw new ApiError('json', response.status, undefined, response.headers.get('X-Request-ID') || undefined);
  }
}

export async function fetchDiagnostics(body: Record<string, unknown>, signal?: AbortSignal): Promise<DiagnosticsArchive> {
  const { blob, headers } = await requestBinary('/astrophoto/v1/diagnostics/export', 'POST', body, signal, 30000);
  const contentType = headers.get('content-type')?.split(';')[0];
  if (contentType !== 'application/zip') throw new ApiError('schema');
  const match = /filename="?([^";]+)"?/i.exec(headers.get('content-disposition') || '');
  return { blob, filename: match?.[1] || 'astrophoto-diagnostics.zip' };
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

export { getJson };
