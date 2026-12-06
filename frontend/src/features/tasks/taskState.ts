import { shallowRef } from 'vue';
import { dismissNotification, notifyHost } from '../../host/notify';
import { showDetails } from '../../host/dialog';
import { displayError, isRecord } from '../../api/client';
import { fetchOperations, isPartialReceipt, mutate, operationPath, type Receipt } from '../../api/storage';

export const taskReceipts = shallowRef<Receipt[]>([]);
export const taskPollError = shallowRef('');
export const taskLocalErrors = shallowRef<Record<string, string>>({});
const seen = new Map<string, string>();
let initialized = false;
let controller: AbortController | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;
let suspended = false;
type Translator = (key: string, values?: Record<string, unknown>) => string;
let translate: Translator | undefined;

// A task may be observed by both its initiating page and the global panel.
const notifications = new Set<string>();
const openNotices = new Map<string, ReturnType<typeof notifyHost>>();
const retrying = new Set<string>();

export function observeTask(id: string) {
  const receipt = taskReceipts.value.find(job => job.operation_id === id);
  if (receipt && translate) reportOutcome(receipt);
  if (!seen.has(id)) seen.set(id, 'queued');
}

export function notifyTask(id: string, state: string, kind: 'success' | 'error' | 'warning', title: string, description?: string,
  action?: { label: string; onClick: () => unknown }) {
  const key = `${id}:${state}`;
  if (notifications.has(key)) return;
  if (kind === 'success') {
    dismissNotification(openNotices.get(id));
    openNotices.delete(id);
    notifyHost(kind, title, { description });
  } else {
    dismissNotification(openNotices.get(id));
    openNotices.set(id, notifyHost(kind, title, { description, action, duration: Infinity }));
  }
  notifications.add(key);
}

export function reportTaskError(id: string, code: string, title: string, description?: string) {
  taskLocalErrors.value = { ...taskLocalErrors.value, [id]: code };
  notifyTask(id, `error:${code}`, 'error', title, description);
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
      notifyTask(job.operation_id, `retry:${code}`, 'error', translate('taskPanel.retryFailed'), code,
        { label: translate('actions.retry'), onClick: () => retryTask(job, signal) });
    }
  } finally {
    retrying.delete(job.operation_id);
  }
}

function reportOutcome(job: Receipt) {
  if (!translate) return;
  const name = translate(job.kind === 'import' ? 'taskPanel.import' : 'taskPanel.migration');
  const firstError = Array.isArray(job.receipt.errors) ? job.receipt.errors[0] : undefined;
  const issueDetails = Array.isArray(job.receipt.errors) ? job.receipt.errors.map(item => [item.entry, item.code].filter(Boolean).join(' · ')) : [];
  const details = (title: string, lines: string[]) => {
    const t = translate!;
    return { label: t('storageLifecycle.diagnostics'), onClick: () => {
      const latest = taskReceipts.value.find(row => row.operation_id === job.operation_id) ?? job;
      const close = showDetails(title, lines, canRetryTask(latest) ? { label: t('actions.retry'), run: () => {
        close?.();
        const current = taskReceipts.value.find(row => row.operation_id === job.operation_id);
        if (current) void retryTask(current);
      } } : undefined);
    } };
  };
  if (job.error || job.phase === 'failed' || job.receipt.direct_import === true && firstError) {
    const code = job.error?.code || firstError?.code || 'unknown';
    const title = translate('taskPanel.failedTitle', { name });
    notifyTask(job.operation_id, `error:${code}`, 'error', title, translate('taskPanel.failedHint'), details(title, [code, ...issueDetails]));
  } else if (hasBindingFailure(job)) {
    notifyTask(job.operation_id, 'partial:binding', 'warning', translate('assetLibrary.bindingFailed'), translate('assetLibrary.bindingFailedHint'));
  } else if (isPartialReceipt(job)) {
    const title = translate('taskPanel.partial', { name });
    notifyTask(job.operation_id, 'partial', 'warning', title, translate('taskPanel.partialHint'), details(title,
      [translate('taskPanel.partialHint'), ...issueDetails]));
  } else if (job.phase === 'completed') {
    notifyTask(job.operation_id, 'completed', 'success', translate('taskPanel.completed', { name }));
  }
}

export function startTaskTracking(t: Translator) {
  translate = t;
  window.addEventListener('pagehide', suspendTaskTracking);
  window.addEventListener('pageshow', resumeTaskTracking);
  if (controller || suspended) return;
  controller = new AbortController();
  const signal = controller.signal;

  async function poll() {
    try {
      const next = await fetchOperations(signal);
      if (signal.aborted) return;
      for (const job of next) {
        const partial = isPartialReceipt(job);
        const firstError = job.receipt.direct_import === true && Array.isArray(job.receipt.errors) ? job.receipt.errors[0] : undefined;
        const state = job.error || firstError ? `error:${job.error?.code || firstError.code}`
          : hasBindingFailure(job) ? 'partial:binding' : partial ? 'partial' : job.phase;
        if ((initialized || seen.has(job.operation_id)) && seen.get(job.operation_id) !== state) {
          const previous = seen.get(job.operation_id);
          if (previous) notifications.delete(`${job.operation_id}:${previous}`);
          dismissNotification(openNotices.get(job.operation_id));
          openNotices.delete(job.operation_id);
          reportOutcome(job);
        }
        seen.set(job.operation_id, state);
      }
      initialized = true;
      taskReceipts.value = next;
      taskPollError.value = '';
    } catch (cause) {
      if (!signal.aborted) taskPollError.value = displayError(cause).code;
    } finally {
      if (!signal.aborted) timer = setTimeout(() => void poll(), 1200);
    }
  }
  void poll();
}

function suspendTaskTracking() {
  suspended = true;
  controller?.abort();
  controller = undefined;
  clearTimeout(timer);
  timer = undefined;
}

function resumeTaskTracking() {
  if (!suspended) return;
  suspended = false;
  if (translate) startTaskTracking(translate);
}

export function stopTaskTracking() {
  suspendTaskTracking();
  suspended = false;
  window.removeEventListener('pagehide', suspendTaskTracking);
  window.removeEventListener('pageshow', resumeTaskTracking);
  translate = undefined;
  seen.clear();
  notifications.clear();
  openNotices.forEach(dismissNotification);
  openNotices.clear();
  initialized = false;
  taskReceipts.value = [];
  taskPollError.value = '';
  taskLocalErrors.value = {};
}
