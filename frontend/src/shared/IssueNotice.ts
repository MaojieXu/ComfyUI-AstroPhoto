import type { ToastId } from '@comfyorg/comfyui-frontend-types';
import { defineComponent, onScopeDispose, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { showDetails } from '../host/dialog';
import { dismissNotification, notifyHost } from '../host/notify';
import type { FrontendArea } from '../api/failureReporting';

type Issue = {
  title: string;
  description?: string;
  kind?: 'error' | 'warning';
  code?: string;
  details?: string[];
  retry?: () => void;
  operationId?: string;
  runId?: string;
  requestId?: string;
  stage?: string;
  reasonCode?: string;
  detailsFirst?: boolean;
  logOnly?: boolean;
  area?: FrontendArea;
};

type Shared = { toast: ToastId | 0; owners: Set<object>; retries: Map<object, () => void> };

// Several widgets can report the same host-wide condition; keep one toast per signature.
const notices = new Map<string, Shared>();

export function useIssueNotice(getIssue: () => Issue | undefined) {
  const { t, locale } = useI18n();
  const owner = {};
  let key: string | undefined;
  let closeDetails: (() => void) | undefined;

  function leave() {
    closeDetails?.();
    closeDetails = undefined;
    const current = key;
    key = undefined;
    if (current === undefined) return;
    const shared = notices.get(current);
    if (shared === undefined) return;
    shared.owners.delete(owner);
    shared.retries.delete(owner);
    if (shared.owners.size) return;
    notices.delete(current);
    if (shared.toast !== 0) dismissNotification(shared.toast);
  }

  function runAll(shared: Shared) {
    for (const retry of [...shared.retries.values()]) retry();
  }

  function join(next: string, issue: Issue) {
    const existing = notices.get(next);
    if (existing !== undefined) {
      existing.owners.add(owner);
      if (issue.retry) existing.retries.set(owner, issue.retry);
      key = next;
      return;
    }
    const shared: Shared = { toast: 0, owners: new Set([owner]), retries: new Map() };
    if (issue.retry) shared.retries.set(owner, issue.retry);
    const retry = shared.retries.size ? { label: t('actions.retry'), onClick: () => {
      if (notices.get(next) === shared) runAll(shared);
    } } : undefined;
    const details = issue.details?.length ? issue.details : [issue.code].filter((value): value is string => Boolean(value));
    const openDetails = () => {
      if (notices.get(next) !== shared) return;
      closeDetails?.();
      closeDetails = showDetails(issue.title, details,
        issue.area !== 'mcp' && !issue.logOnly && retry ? { label: t('actions.retry'), run: () => { if (notices.get(next) === shared) runAll(shared); } } : undefined,
        undefined, undefined, issue.area === 'mcp' || issue.logOnly ? undefined : { label: t('diagnostics.copyEvidence'), copied: t('diagnostics.copyEvidenceDone'),
          failed: t('diagnostics.copyEvidenceFailed') });
    };
    shared.toast = notifyHost(issue.kind ?? 'error', issue.title, {
      duration: (issue.kind ?? 'error') === 'warning' ? 8000 : Infinity,
      description: issue.description ?? issue.code,
      detailsAction: (issue.kind ?? 'error') === 'error'
        ? { label: t('storageLifecycle.diagnostics'), onClick: openDetails } : undefined,
      action: issue.detailsFirst && details ? { label: t('storageLifecycle.diagnostics'), onClick: openDetails }
        : retry ?? (details ? { label: t('storageLifecycle.diagnostics'), onClick: openDetails } : undefined),
    });
    notices.set(next, shared);
    key = next;
  }

  watch([getIssue, locale], ([issue, language]) => {
    const next = issue && JSON.stringify([language, issue.kind, issue.title, issue.description, issue.code,
      Boolean(issue.retry), issue.operationId, issue.runId, issue.stage, issue.reasonCode,
      Boolean(issue.detailsFirst), issue.area, Boolean(issue.logOnly)]);
    if (next === key) {
      if (issue?.retry && key !== undefined) notices.get(key)?.retries.set(owner, issue.retry);
      return;
    }
    leave();
    if (issue) join(next!, issue);
  }, { immediate: true });
  onScopeDispose(leave);
}

export const IssueNotice = defineComponent((props: Issue) => {
  useIssueNotice(() => props.title ? { title: props.title, description: props.description, kind: props.kind, code: props.code,
    details: props.details, retry: props.retry, operationId: props.operationId, runId: props.runId,
    requestId: props.requestId, stage: props.stage, reasonCode: props.reasonCode,
    detailsFirst: props.detailsFirst, area: props.area, logOnly: props.logOnly } : undefined);
  return () => null;
}, { props: ['title', 'description', 'kind', 'code', 'details', 'retry', 'operationId', 'runId',
  'requestId', 'stage', 'reasonCode', 'detailsFirst', 'area', 'logOnly'] });
