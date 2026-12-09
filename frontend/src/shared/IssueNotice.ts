import type { ToastId } from '@comfyorg/comfyui-frontend-types';
import { defineComponent, onScopeDispose, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { showDetails } from '../host/dialog';
import { openDiagnostics } from '../features/diagnostics/open';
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
  detailsFirst?: boolean;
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
        retry && { label: t('actions.retry'), run: () => { if (notices.get(next) === shared) runAll(shared); } },
        undefined, { label: t('diagnostics.export'), run: () => {
          closeDetails?.();
          const selector = issue.operationId
            ? { kind: 'operation_id' as const, id: issue.operationId }
            : issue.runId ? { kind: 'event_id' as const, id: issue.runId } : undefined;
          openDiagnostics({ selector });
        } }, { label: t('diagnostics.copyEvidence'), copied: t('diagnostics.copyEvidenceDone'),
          failed: t('diagnostics.copyEvidenceFailed') });
    };
    shared.toast = notifyHost(issue.kind ?? 'error', issue.title, {
      duration: (issue.kind ?? 'error') === 'warning' ? 8000 : Infinity,
      description: issue.description ?? issue.code,
      action: issue.detailsFirst && details ? { label: t('storageLifecycle.diagnostics'), onClick: openDetails }
        : retry ?? (details ? { label: t('storageLifecycle.diagnostics'), onClick: openDetails } : undefined),
    }, { area: issue.area ?? 'app', key: issue.operationId ?? issue.runId ?? issue.code ?? issue.title,
      operationId: issue.operationId, errorCode: issue.code });
    notices.set(next, shared);
    key = next;
  }

  watch([getIssue, locale], ([issue, language]) => {
    const next = issue && JSON.stringify([language, issue.kind, issue.title, issue.description, issue.code,
      Boolean(issue.retry), issue.operationId, issue.runId, Boolean(issue.detailsFirst), issue.area]);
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
    detailsFirst: props.detailsFirst, area: props.area } : undefined);
  return () => null;
}, { props: ['title', 'description', 'kind', 'code', 'details', 'retry', 'operationId', 'runId', 'detailsFirst', 'area'] });
