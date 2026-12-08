import { app } from '../host/comfy';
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
async function send<T>(path: string, method: string, body: Record<string, unknown> | undefined, signal: AbortSignal | undefined,
  timeoutMs: number | null, cache: RequestCache | undefined, consume: (response: Response) => Promise<T>): Promise<T> {
  if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
  const serialized = body ? JSON.stringify(body) : undefined;
  const controller = new AbortController();
  let timeout = false;
  const abort = () => controller.abort();
  signal?.addEventListener('abort', abort, { once: true });
  const timer = timeoutMs === null ? undefined : setTimeout(() => { timeout = true; controller.abort(); }, timeoutMs);
  try {
    let response: Response;
    try {
      response = await app.api.fetchApi(path, { method, signal: controller.signal, cache,
        headers: path.startsWith('/astrophoto/v1/') ? { 'X-AstroPhoto-Local': '1', ...(body ? { 'Content-Type': 'application/json' } : {}) } : undefined,
        body: serialized });
    } catch (error) {
      if (controller.signal.aborted) throw error;
      throw new ApiError('network');
    }
    if (!response.ok) throw await httpError(response);
    return await consume(response);
  } catch (error) {
    if (signal?.aborted) throw new DOMException('Aborted', 'AbortError');
    if (timeout) throw new ApiError('timeout');
    throw error;
  } finally { clearTimeout(timer); signal?.removeEventListener('abort', abort); }
}
export async function requestJson(path: string, method: string, body?: Record<string, unknown>, signal?: AbortSignal, timeoutMs: number | null = 10000, cache?: RequestCache): Promise<unknown> {
  return send(path, method, body, signal, timeoutMs, cache, async response => {
    if (response.status === 204) return null;
    try { return await response.json(); }
    catch { if (signal?.aborted) throw new DOMException('Aborted', 'AbortError'); throw new ApiError('json'); }
  });
}
export async function requestBinary(path: string, method: string, body?: Record<string, unknown>, signal?: AbortSignal,
  timeoutMs: number | null = 10000): Promise<{ blob: Blob; headers: Headers }> {
  return send(path, method, body, signal, timeoutMs, undefined, async response => {
    try { return { blob: await response.blob(), headers: response.headers }; }
    catch { if (signal?.aborted) throw new DOMException('Aborted', 'AbortError'); throw new ApiError('binary'); }
  });
}
