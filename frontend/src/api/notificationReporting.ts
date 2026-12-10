import type { FrontendArea } from './failureReporting';
import { postDiagnosticReport } from './failureReporting';

export type NotificationKind = 'success' | 'info' | 'warning' | 'error';

export type NotificationEvidence = {
  area: FrontendArea;
  /** Locale-independent identity of a notification in this page. */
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
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const CODE = /^[A-Z][A-Z0-9_]{0,63}$/;
const presented = new Set<string>();

/** Send one best-effort report when a business notification is presented. */
export function reportPresentedNotification(kind: NotificationKind, evidence: NotificationEvidence): void {
  const signature = JSON.stringify([evidence.area, kind, evidence.key, evidence.operationId, evidence.promptId,
    evidence.nodeId, evidence.requestId, evidence.errorCode, evidence.stage, evidence.reasonCode]);
  if (presented.has(signature)) return;
  if (presented.size >= MAX_TRACKED) {
    const oldest = presented.values().next();
    if (!oldest.done) presented.delete(oldest.value);
  }
  presented.add(signature);

  const body: Record<string, unknown> = { kind, area: evidence.area };
  if (evidence.operationId && UUID.test(evidence.operationId)) body.operation_id = evidence.operationId;
  if (evidence.requestId && UUID.test(evidence.requestId)) body.request_id = evidence.requestId;
  if (evidence.promptId) body.prompt_id = evidence.promptId;
  if (evidence.nodeId) body.node_id = evidence.nodeId;
  if (evidence.errorCode && CODE.test(evidence.errorCode)) body.error_code = evidence.errorCode;
  if (evidence.stage) body.stage = evidence.stage;
  if (evidence.reasonCode) body.reason_code = evidence.reasonCode;
  postDiagnosticReport('/astrophoto/v1/diagnostics/notifications', body);
}
