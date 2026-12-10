import { app } from '../host/comfy';
import type { App } from 'vue';

export type FrontendArea =
  | 'app' | 'sidebar' | 'nodes' | 'tasks' | 'assets' | 'equipment'
  | 'projects' | 'storage' | 'mcp' | 'diagnostics';
export type FrontendKind = 'component_error' | 'network_error' | 'response_decode_error' | 'clipboard_error';

const reported = new Map<string, number>();
const REPORT_INTERVAL_MS = 5000;
const startupRoutes = new Set([
  '/status', '/storage', '/storage/lifecycle', '/storage/open', '/storage/operations',
  '/library/assets', '/library/import-groups', '/catalog/projects', '/equipment', '/previews/settings', '/mcp',
]);

/** Report one independent browser failure, deduplicated and rate limited locally. */
export function reportFrontendError(kind: FrontendKind, area: FrontendArea, options: {
  requestId?: string; httpStatus?: number;
  failureDetail?: 'timeout' | 'invalid_json' | 'invalid_schema' | 'clipboard_unavailable' | 'clipboard_rejected';
  timeoutMs?: number; path?: string;
} = {}): void {
  const route = options.path?.split('?', 1)[0].replace(/^\/astrophoto\/v1/, '');
  const operation = route && startupRoutes.has(route) ? route : undefined;
  const key = `${kind}:${area}:${operation ?? ''}`;
  const now = Date.now();
  const last = reported.get(key) ?? 0;
  if (now - last < REPORT_INTERVAL_MS) return;
  reported.set(key, now);
  const body: Record<string, unknown> = { kind, area };
  if (options.requestId && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(options.requestId))
    body.request_id = options.requestId;
  if (options.httpStatus !== undefined && Number.isInteger(options.httpStatus) &&
      options.httpStatus >= 200 && options.httpStatus <= 299) body.http_status = options.httpStatus;
  if (options.failureDetail) body.failure_detail = options.failureDetail;
  if (options.timeoutMs !== undefined) body.timeout_ms = options.timeoutMs;
  if (operation) body.operation = operation;
  postDiagnosticReport('/astrophoto/v1/diagnostics/frontend-errors', body);
}

/**
 * Send one best-effort diagnostics report.
 *
 * A rejected report means the browser fact never reached the session log, so the
 * console keeps the status and request id instead of dropping the failure.
 */
export function postDiagnosticReport(route: string, body: Record<string, unknown>): void {
  void Promise.resolve().then(() => app.api.fetchApi(route, {
    method: 'POST',
    headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    keepalive: true,
    redirect: 'error',
  })).then(response => {
    if (!response.ok) return reportRejection(route, response);
  }, error => {
    console.error(`AstroPhoto could not send diagnostics to ${route}`,
      { kind: body.kind, area: body.area, operation: body.operation, detail: body.failure_detail, error });
  });
}

async function reportRejection(route: string, response: Response) {
  const text = await response.text().catch(() => '');
  console.error(`AstroPhoto diagnostics report was rejected (HTTP ${response.status}); the browser fact did not reach the session log`,
    { route, status: response.status, requestId: response.headers.get('X-Request-ID') ?? undefined, response: text });
}

export function reportComponentErrors(root: App, area: FrontendArea): void {
  root.config.errorHandler = (error) => {
    if (!(error instanceof DOMException && error.name === 'AbortError')) {
      reportFrontendError('component_error', area);
    }
  };
}
