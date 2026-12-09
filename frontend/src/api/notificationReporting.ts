import { app } from '../host/comfy';
import type { FrontendArea } from './failureReporting';

export type NotificationKind = 'success' | 'info' | 'warning' | 'error';

/** What the presentation exit knows about the notification it is about to show. */
export type NotificationEvidence = {
  area: FrontendArea;
  /** Locale-independent signature of one logical notification; repeats reuse its id. */
  key: string;
  operationId?: string;
  promptId?: string;
  nodeId?: string;
  requestId?: string;
  errorCode?: string;
  stage?: string;
  reasonCode?: string;
};

const MAX_TRACKED = 256;
const RETRY_MS = 5_000;
const MAX_AGE_MS = 14 * 24 * 60 * 60 * 1000;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const CODE = /^[A-Z][A-Z0-9_]{0,63}$/;
const entries = new Map<string, {
  body: Record<string, unknown>;
  generation: string;
  presented: number;
  pending: boolean;
}>();
let generation: string | undefined;
let generationAlias: string | undefined;
let requestedGeneration = 0;
let observedGeneration = 0;
let loadingGeneration: Promise<string | undefined> | undefined;
let sending = false;
let retry: ReturnType<typeof setTimeout> | undefined;

/** Establish a host generation before notifications need to be replayed. */
export function initializeNotificationReporting(): Promise<string | undefined> {
  loadingGeneration ??= Promise.resolve().then(async () => {
    const observation = beginNotificationObservation();
    const response = await app.api.fetchApi('/astrophoto/v1/status', {
      cache: 'no-store', signal: AbortSignal.timeout(5_000),
    });
    if (!response.ok) return undefined;
    const status: { notification_generation?: unknown; notification_alias?: unknown } | null = await response.json();
    observeNotificationGeneration(status?.notification_generation, status?.notification_alias, observation);
    return generation;
  }).catch(() => undefined).finally(() => { loadingGeneration = undefined; });
  return loadingGeneration;
}

export function beginNotificationObservation(): number {
  return ++requestedGeneration;
}

export function observeNotificationGeneration(value: unknown, alias?: unknown,
  observation = beginNotificationObservation()): void {
  if (observation < observedGeneration || typeof value !== 'string' || !UUID.test(value)) return;
  observedGeneration = observation;
  generation = value;
  generationAlias = typeof alias === 'string' && UUID.test(alias) ? alias : undefined;
}

/** Record the notification the frontend actually presented; re-renders keep its id. */
export function reportPresentedNotification(kind: NotificationKind, evidence: NotificationEvidence): void {
  if (typeof globalThis.crypto?.randomUUID !== 'function') return;
  if (!generation) { void initializeNotificationReporting(); return; }
  const signature = JSON.stringify([evidence.area, kind, evidence.key, evidence.operationId, evidence.promptId,
    evidence.nodeId, evidence.requestId, evidence.errorCode, evidence.stage, evidence.reasonCode]);
  const previous = entries.get(signature);
  if (previous && (previous.generation === generation || previous.generation === generationAlias)) return;
  const presented = Date.now();
  const body: Record<string, unknown> = {
    event_id: crypto.randomUUID(), kind, area: evidence.area, occurred_at: new Date(presented).toISOString(),
  };
  if (evidence.operationId && UUID.test(evidence.operationId)) body.operation_id = evidence.operationId;
  if (evidence.requestId && UUID.test(evidence.requestId)) body.request_id = evidence.requestId;
  if (evidence.promptId) body.prompt_id = evidence.promptId;
  if (evidence.nodeId) body.node_id = evidence.nodeId;
  if (evidence.errorCode && CODE.test(evidence.errorCode)) body.error_code = evidence.errorCode;
  if (evidence.stage) body.stage = evidence.stage;
  if (evidence.reasonCode) body.reason_code = evidence.reasonCode;
  if (entries.size >= MAX_TRACKED) {
    const oldest = entries.keys().next();
    if (!oldest.done) entries.delete(oldest.value);
  }
  entries.set(signature, { body, generation, presented, pending: true });
  if (!sending && retry === undefined) void flushNotifications();
}

async function flushNotifications(): Promise<void> {
  sending = true;
  let retryDelay = RETRY_MS;
  try {
    for (const entry of entries.values()) {
      if (!entry.pending) continue;
      if (Date.now() - entry.presented >= MAX_AGE_MS) { entry.pending = false; continue; }
      try {
        const response = await app.api.fetchApi('/astrophoto/v1/diagnostics/notifications', {
          method: 'POST',
          headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/json' },
          body: JSON.stringify({ ...entry.body, generation: entry.generation }),
          signal: AbortSignal.timeout(10_000),
        });
        if (response.status === 429) { retryDelay = 60_000; break; }
        if (response.status >= 500) break;
        entry.pending = false;
        if (response.status === 409) {
          const error: { error?: { code?: unknown } } | null = await response.json().catch(() => null);
          if (error?.error?.code === 'TARGET_INSTANCE_MISMATCH') {
            for (const queued of entries.values()) {
              if (queued.generation === entry.generation) queued.pending = false;
            }
          }
          await initializeNotificationReporting();
        }
      } catch {
        break;
      }
    }
  } finally {
    sending = false;
    if ([...entries.values()].some(entry => entry.pending)) {
      retry = setTimeout(() => { retry = undefined; void flushNotifications(); }, retryDelay);
    }
  }
}
