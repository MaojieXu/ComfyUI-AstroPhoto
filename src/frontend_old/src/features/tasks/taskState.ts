import { ref, shallowRef, watch, type Ref } from 'vue';
import { dismissNotification, notifyHost } from '../../host/notify';
import { showDetails } from '../../host/dialog';
import { displayError, isRecord } from '../../api/client';
import { fetchOperations, isPartialReceipt, mutate, operationPath, type Receipt } from '../../api/storage';
import { errorText, type Translate } from '../../i18n/errorText';

export type TaskPollError = {
  code: string;
  stage?: string;
  reasonCode?: string;
  requestId?: string;
};

export const taskReceipts = shallowRef<Receipt[]>([]);
export const taskPollError = shallowRef<TaskPollError | null>(null);
export const taskLocalErrors = shallowRef<Record<string, string>>({});
const seen = new Map<string, string>();
let initialized = false;
let controller: AbortController | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;
const panelEnabled = ref(false);
const panelObserved = new Set<string>();
const tracked = new Set<string>();
const activeCount = ref(0);
export const missingReceipts = shallowRef(new Set<string>());

export function trackImport(id: string, job?: Receipt) {
  if (job) {
    taskReceipts.value = [job, ...taskReceipts.value.filter(row => row.operation_id !== id)];
    if (missingReceipts.value.has(id)) {
      const missing = new Set(missingReceipts.value);
      missing.delete(id);
      missingReceipts.value = missing;
    }
  }
  if (job && ['completed','failed','cancelled'].includes(job.phase)) tracked.delete(id);
  else tracked.add(id);
  activeCount.value = tracked.size;
}

export function bindTaskTracking(ready: Ref<boolean>, foreground: Ref<boolean>, t: Translate) {
  watch(() => ready.value && foreground.value && (panelEnabled.value || activeCount.value > 0), enabled => {
    if (enabled) startTaskTracking(t);
    else suspendTaskTracking();
  }, { immediate: true });
}
let translate: Translate | undefined;

// A task may be observed by both its initiating page and the global panel.
const notifications = new Set<string>();
const openNotices = new Map<string, ReturnType<typeof notifyHost>>();
const retrying = new Set<string>();

export function setTaskPanelOpen(open: boolean) {
  if (!open) panelObserved.clear();
  panelEnabled.value = open;
}

export function observeTask(id: string) {
  const receipt = taskReceipts.value.find(job => job.operation_id === id);
  if (receipt && translate) reportOutcome(receipt);
}

export function notifyTask(id: string, state: string, kind: 'success' | 'error' | 'warning', title: string, description?: string,
  action?: { label: string; onClick: () => unknown; opensDetails?: true }) {
  const key = `${id}:${state}`;
  if (notifications.has(key)) return;
  if (kind === 'success') {
    dismissNotification(openNotices.get(id));
    openNotices.delete(id);
    notifyHost(kind, title, { description, duration: 4000 });
  } else {
    dismissNotification(openNotices.get(id));
    openNotices.set(id, notifyHost(kind, title, {
      description, action: action?.opensDetails ? undefined : action,
      detailsAction: action?.opensDetails ? action : undefined, duration: kind === 'warning' ? 8000 : Infinity,
    }));
  }
  notifications.add(key);
}

export function reportTaskError(id: string, code: string, title: string, description?: string) {
  taskLocalErrors.value = { ...taskLocalErrors.value, [id]: code };
  notifyTask(id, `error:${code}`, 'error', title, description ?? (translate ? errorText(translate, code) : code));
}

export function clearTaskError(id: string) {
  const code = taskLocalErrors.value[id];
  if (code) {
    notifications.delete(`${id}:error:${code}`);
    dismissNotification(openNotices.get(id));
    openNotices.delete(id);
  }
  const next = { ...taskLocalErrors.value };
  delete next[id];
  taskLocalErrors.value = next;
}

export function hasBindingFailure(job: Receipt) {
  return job.phase === 'completed' && isRecord(job.receipt.binding_error);
}

export function canRetryTask(job: Receipt) {
  const terminal = ['completed', 'failed', 'cancelled'].includes(job.phase);
  return job.receipt.direct_import !== true && ((!!job.error && !terminal) ||
    (job.kind === 'import' && terminal && typeof job.receipt.retryable === 'number' && job.receipt.retryable > 0));
}

export function canCancelTask(job: Receipt) {
  return job.cancellable === true && !job.cancel_requested;
}

export async function retryTask(job: Receipt, signal?: AbortSignal) {
  if (!canRetryTask(job) || retrying.has(job.operation_id)) return;
  retrying.add(job.operation_id);
  try {
    const remaining = job.kind === 'import' && ['completed', 'failed', 'cancelled'].includes(job.phase);
    const path = remaining ? `/library/imports/${encodeURIComponent(job.operation_id)}/retry-remaining` : `${operationPath(job)}/retry`;
    const result = await mutate(path, {}, signal ?? new AbortController().signal);
    if (remaining && typeof result.operation_id === 'string') observeTask(result.operation_id);
  } catch (cause) {
    if (!signal?.aborted && translate) {
      const code = displayError(cause).code;
      notifyTask(job.operation_id, `retry:${code}`, 'error', translate('taskPanel.retryFailed'), errorText(translate, code),
        { label: translate('actions.retry'), onClick: () => retryTask(job, signal) });
    }
  } finally {
    retrying.delete(job.operation_id);
  }
}

function reportOutcome(job: Receipt) {
  if (!translate) return;
  const name = translate('taskPanel.import');
  const firstError = Array.isArray(job.receipt.errors) ? job.receipt.errors[0] : undefined;
  const issueDetails = Array.isArray(job.receipt.errors)
    ? job.receipt.errors.map(item => [item.entry, errorText(translate!, item.code)].filter(Boolean).join(' · ')) : [];
  const details = (title: string, lines: string[], operationId = job.operation_id) => {
    const t = translate!;
    const facts = [...lines, `${t('diagnostics.taskId')}: ${operationId}`];
    return { label: t('taskPanel.details'), opensDetails: true as const, onClick: () => {
      const latest = taskReceipts.value.find(row => row.operation_id === job.operation_id) ?? job;
      const copy = { label: t('diagnostics.copyEvidence'), copied: t('diagnostics.copyEvidenceDone'),
        failed: t('diagnostics.copyEvidenceFailed') };
      const close = showDetails(title, facts, canRetryTask(latest) ? { label: t('actions.retry'), run: () => {
        close?.();
        const current = taskReceipts.value.find(row => row.operation_id === job.operation_id);
        if (current) void retryTask(current);
      } } : undefined, undefined, undefined, copy);
    } };
  };
  if (job.phase === 'completed' && !job.error) clearTaskError(job.operation_id);
  if (job.error || job.phase === 'failed' || job.receipt.direct_import === true && firstError) {
    const code = job.error?.code || firstError?.code || 'unexpected';
    const title = translate('taskPanel.failedTitle', { name });
    notifyTask(job.operation_id, `error:${code}`, 'error', title, errorText(translate, code),
      details(title, [errorText(translate, code), code, ...issueDetails]));
  } else if (hasBindingFailure(job)) {
    notifyTask(job.operation_id, 'partial:binding', 'warning', translate('assetLibrary.bindingFailed'), translate('assetLibrary.bindingFailedHint'),
      details(translate('assetLibrary.bindingFailed'), [translate('assetLibrary.bindingFailedHint')]));
  } else if (isPartialReceipt(job)) {
    const title = translate('taskPanel.partial', { name });
    notifyTask(job.operation_id, 'partial', 'warning', title, translate('taskPanel.partialHint'), details(title,
      [translate('taskPanel.partialHint'), ...issueDetails]));
  } else if (job.phase === 'completed') {
    // Agent imports only notify when the panel was already open and had observed
    // this task before it reached its terminal state. Reopening never replays it.
    if (job.origin === 'agent' && !panelObserved.has(job.operation_id)) return;
    notifyTask(job.operation_id, 'completed', 'success', translate('taskPanel.completed', { name }));
  }
}

/** Rebuild open task notifications in the current language without stacking a second one. */
export function refreshTaskNotifications() {
  if (!translate) return;
  const open = [...openNotices.keys()];
  if (!open.length) return;
  for (const id of open) dismissNotification(openNotices.get(id));
  openNotices.clear();
  notifications.clear();
  for (const id of open) {
    const code = taskLocalErrors.value[id];
    if (code) {
      // A client-side failure is more specific than the receipt it belongs to.
      reportTaskError(id, code, translate('taskPanel.failedTitle', { name: translate('taskPanel.import') }),
        translate('taskPanel.failedHint'));
      continue;
    }
    const receipt = taskReceipts.value.find(job => job.operation_id === id);
    if (receipt) reportOutcome(receipt);
  }
}

export function startTaskTracking(t: Translate) {
  translate = t;
  if (controller) return;
  controller = new AbortController();
  const signal = controller.signal;

  async function poll() {
    try {
      const absent = new Set(tracked);
      const next = await fetchOperations(signal);
      if (signal.aborted) return;
      for (const job of next) {
        const tracking = absent.delete(job.operation_id);
        if (['completed','failed','cancelled'].includes(job.phase)) tracked.delete(job.operation_id);
        const partial = isPartialReceipt(job);
        const firstError = job.receipt.direct_import === true && Array.isArray(job.receipt.errors) ? job.receipt.errors[0] : undefined;
        const state = job.error || firstError ? `error:${job.error?.code || firstError.code}`
          : hasBindingFailure(job) ? 'partial:binding' : partial ? 'partial' : job.phase;
        // A reopened view must not replay completions that nobody observed.
        if ((initialized || seen.has(job.operation_id)) && seen.get(job.operation_id) !== state
            && (state !== 'completed' || panelObserved.has(job.operation_id) || tracking)) {
          const previous = seen.get(job.operation_id);
          if (previous) notifications.delete(`${job.operation_id}:${previous}`);
          dismissNotification(openNotices.get(job.operation_id));
          openNotices.delete(job.operation_id);
          reportOutcome(job);
        }
        seen.set(job.operation_id, state);
        if (panelEnabled.value) panelObserved.add(job.operation_id);
      }
      for (const id of absent) tracked.delete(id);
      missingReceipts.value = new Set([...missingReceipts.value, ...absent].filter(id => !next.some(row => row.operation_id === id)));
      activeCount.value = tracked.size;
      initialized = true;
      taskReceipts.value = [...next].sort((left, right) => {
        const leftActive = !['completed', 'failed', 'cancelled'].includes(left.phase);
        const rightActive = !['completed', 'failed', 'cancelled'].includes(right.phase);
        if (leftActive !== rightActive) return leftActive ? -1 : 1;
        return (right.created_ns ?? 0) - (left.created_ns ?? 0);
      });
      taskPollError.value = null;
    } catch (cause) {
      if (!signal.aborted) {
        const error = displayError(cause);
        taskPollError.value = { code: error.code, stage: error.stage, reasonCode: error.reasonCode,
          requestId: error.requestId };
      }
    } finally {
      if (!signal.aborted) timer = setTimeout(() => void poll(), 1200);
    }
  }
  void poll();
}

export function suspendTaskTracking() {
  panelObserved.clear();
  controller?.abort();
  controller = undefined;
  clearTimeout(timer);
  timer = undefined;
  taskPollError.value = null;
}

export function stopTaskTracking() {
  suspendTaskTracking();
  translate = undefined;
  seen.clear();
  notifications.clear();
  openNotices.forEach(dismissNotification);
  openNotices.clear();
  initialized = false;
  setTaskPanelOpen(false);
  tracked.clear();
  activeCount.value = 0;
  missingReceipts.value = new Set();
  taskReceipts.value = [];
  taskPollError.value = null;
  taskLocalErrors.value = {};
}
