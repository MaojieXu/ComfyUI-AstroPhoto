import { app } from '../host/comfy';
import type { App } from 'vue';

export type FrontendArea =
  | 'app' | 'sidebar' | 'nodes' | 'tasks' | 'assets' | 'equipment'
  | 'projects' | 'storage' | 'mcp' | 'diagnostics';
export type FrontendKind = 'component_error' | 'network_error' | 'response_decode_error';

const reported = new Map<string, number>();
const REPORT_INTERVAL_MS = 5000;

/** Report one independent browser failure, deduplicated and rate limited locally. */
export function reportFrontendError(kind: FrontendKind, area: FrontendArea, options: {
  requestId?: string; httpStatus?: number;
} = {}): void {
  const key = `${kind}:${area}`;
  const now = Date.now();
  const last = reported.get(key) ?? 0;
  if (now - last < REPORT_INTERVAL_MS) return;
  reported.set(key, now);
  if (typeof globalThis.crypto?.randomUUID !== 'function') return;
  const body: Record<string, unknown> = { event_id: crypto.randomUUID(), kind, area, occurred_at: new Date(now).toISOString() };
  if (options.requestId) body.request_id = options.requestId;
  if (options.httpStatus !== undefined) body.http_status = options.httpStatus;
  void Promise.resolve().then(() => app.api.fetchApi('/astrophoto/v1/diagnostics/frontend-errors', {
    method: 'POST',
    headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    keepalive: true,
  })).catch(() => { /* reporting is best effort and must not recurse */ });
}

export function reportComponentErrors(root: App, area: FrontendArea): void {
  root.config.errorHandler = (error, _component, info) => {
    console.error('AstroPhoto component error', info, error);
    if (!(error instanceof DOMException && error.name === 'AbortError')) {
      reportFrontendError('component_error', area);
    }
  };
}
