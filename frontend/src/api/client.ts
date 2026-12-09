import { app } from '../host/comfy';
import { reportFrontendError } from './failureReporting';
export class ApiError extends Error {
  constructor(public code: string, public status?: number, public fields?: Record<string, unknown>, public requestId?: string,
    public details?: Record<string, unknown>) { super(code); }
}
export function displayError(error: unknown): ApiError {
  if (error instanceof ApiError) return error;
  console.error('AstroPhoto unexpected error', error);
  return new ApiError('unknown');
}
export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
export async function httpError(response: Response): Promise<ApiError> {
  const result = await response.json?.().catch(() => null);
  const error = isRecord(result) && isRecord(result.error) ? result.error.code : isRecord(result) ? result.reason : null;
  const details = isRecord(result) && isRecord(result.error) && isRecord(result.error.details) ? result.error.details : null;
  return new ApiError(typeof error === 'string' ? error : 'http', response.status,
    isRecord(details?.fields) ? details.fields : undefined,
    isRecord(result) && typeof result.request_id === 'string' ? result.request_id : undefined, details ?? undefined);
}
export async function getJson(path: string, signal?: AbortSignal, cache?: RequestCache): Promise<unknown> {
  return requestJson(path, "GET", undefined, signal, undefined, cache);
}
async function send<T>(path: string, init: RequestInit, timeoutMs: number | null,
  consume: (response: Response) => Promise<T>): Promise<T> {
  const signal = init.signal;
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  const controller = new AbortController();
  let timeout = false;
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  const timer = timeoutMs === null ? undefined : setTimeout(() => { timeout = true; controller.abort(); }, timeoutMs);
  let response: Response | undefined;
  const report = path.startsWith('/astrophoto/v1/') && !path.startsWith('/astrophoto/v1/diagnostics/');
  try {
    try {
      response = await app.api.fetchApi(path, { ...init, signal: controller.signal });
    } catch (error) {
      if (controller.signal.aborted) throw error;
      throw new ApiError('network');
    }
    if (!response.ok) throw await httpError(response);
    const result = await consume(response);
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    return result;
  } catch (error) {
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    if (report && !response && (timeout || error instanceof ApiError && error.code === 'network')) {
      reportFrontendError('network_error', 'app');
    }
    if (timeout) throw new ApiError('timeout');
    if (response?.ok && error instanceof ApiError && ['json', 'schema'].includes(error.code)) {
      const requestId = response.headers.get('X-Request-ID') ?? undefined;
      if (report) reportFrontendError('response_decode_error', 'app', { requestId, httpStatus: response.status });
      throw new ApiError(error.code, response.status, error.fields, requestId, error.details);
    }
    throw error;
  } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
}

function jsonRequest(path: string, method: string, body?: Record<string, unknown>,
  signal?: AbortSignal, cache?: RequestCache): RequestInit {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  return { method, signal, cache, body: body ? JSON.stringify(body) : undefined,
    headers: path.startsWith('/astrophoto/v1/') ? {
      'X-AstroPhoto-Local': '1', ...(body ? { 'Content-Type': 'application/json' } : {}),
    } : undefined };
}

async function responseJson(response: Response): Promise<unknown> {
  if (response.status === 204) return null;
  try { return await response.json(); }
  catch { throw new ApiError('json'); }
}

export async function requestJson(path: string, method: string, body?: Record<string, unknown>, signal?: AbortSignal, timeoutMs: number | null = 10000, cache?: RequestCache): Promise<unknown> {
  return send(path, jsonRequest(path, method, body, signal, cache), timeoutMs, responseJson);
}

/** Validate a successful response while its status and request ID are available. */
export async function requestParsedJson<T>(path: string, method: string, parse: (data: unknown) => T,
  options: { body?: Record<string, unknown>; signal?: AbortSignal; timeoutMs?: number | null; cache?: RequestCache } = {}): Promise<T> {
  const { body, signal, timeoutMs = 10000, cache } = options;
  return send(path, jsonRequest(path, method, body, signal, cache), timeoutMs,
    async response => parse(await responseJson(response)));
}

/** Stream one file through the same transport and response error boundary. */
export async function uploadParsedJson<T>(path: string, file: File, signal: AbortSignal,
  parse: (data: unknown) => T): Promise<T> {
  return send(path, { method: 'PUT', body: file, signal,
    headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/octet-stream' } }, null,
    async response => parse(await responseJson(response)));
}

export async function requestBinary(path: string, method: string, body?: Record<string, unknown>, signal?: AbortSignal,
  timeoutMs: number | null = 10000): Promise<{ blob: Blob; headers: Headers }> {
  return send(path, jsonRequest(path, method, body, signal), timeoutMs, async response => {
    try { return { blob: await response.blob(), headers: response.headers }; }
    catch { if (signal?.aborted) throw new DOMException('Aborted', 'AbortError'); throw new ApiError('binary'); }
  });
}
