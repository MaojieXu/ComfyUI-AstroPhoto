import { computed, h, onScopeDispose, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ToastId } from '@comfyorg/comfyui-frontend-types';
import {
  acknowledgeNotices as acknowledgeStorageNotices,
  fetchStorageLifecycle,
  openPanelStorage,
  resetStorage,
  type StorageLifecycle,
} from '../../api/status';
import { displayError } from '../../api/client';
import { showDetails, showReactiveDialog } from '../../host/dialog';
import { buttonVariants } from '@comfyorg/design-system/button.variants';
import { dismissNotification, notifyHost } from '../../host/notify';
import { getPreviewSettings } from '@/node_components/preview/settings';
import { workflowCache } from '../../host/workflowCache';
import { app } from '../../host/comfy';
import { errorText as resolveErrorText } from '../../i18n/errorText';

const OPENING_MS = 1000;
const RETRY_MS = 5000;
const WAITING_USER_MS = 10000;
const READY_MS = 10000;
/** Stable failure facts of one presented failure, independent of the shown language. */
type FailureFacts = { code?: string; stage?: string; reasonCode?: string };
let notifiedFailure = '';
let failureToast: ToastId | undefined;
let notifiedReset = '';
let resetProgress: ToastId | undefined;
let resetSuccess: ToastId | undefined;
let noticesToast: ToastId | undefined;
let noticesShown: string[] = [];
const shownNotices = new Set<string>();
const acknowledgedNotices = new Set<string>();
const reportedUnclearedNotices = new Set<string>();
let acknowledgingNotices = false;
let currentRecovery: (() => void) | undefined;
let pollFailure: (FailureFacts & { titleKey: string }) | undefined;

function intervalFor(phase: string): number | undefined {
  if (phase === 'opening' || phase === 'not_open' || phase === 'closing') return OPENING_MS;
  if (phase === 'waiting_retry') return RETRY_MS;
  if (phase === 'waiting_user') return WAITING_USER_MS;
  if (phase === 'resetting') return OPENING_MS;
  if (phase === 'ready') return READY_MS;
  return undefined;
}

/** Owns the storage lifecycle query, retry loop, recovery, notices and failure notification. */
export function useStorageLifecycle() {
  const { t, locale } = useI18n();
  const lifecycle = shallowRef<StorageLifecycle | null>(null);
  const ready = shallowRef(false);
  const recoveryBusy = shallowRef(false);
  const confirmingReset = shallowRef(false);
  const phase = computed(() => lifecycle.value?.lifecycle_status ?? 'not_open');
  const canReset = computed(() => ['ready', 'waiting_user', 'waiting_retry'].includes(phase.value));
  let pollTimer: ReturnType<typeof setTimeout> | undefined;
  let controller: AbortController | undefined;
  let disposed = false;
  let visible = document.visibilityState !== 'hidden';
  let suspended = false;
  let hostConnected = true;
  let currentStorageFailureLines: string[] = [];
  const cache = workflowCache(app);

  function notifyFailure(title: string, reason: string | undefined, lines: string[] | (() => string[]), signature: string, recovery = false) {
    if (signature === notifiedFailure) return;
    if (failureToast !== undefined) dismissNotification(failureToast);
    const label = 'storageLifecycle.diagnostics';
    failureToast = notifyHost('error', title, {
      description: reason, duration: Infinity,
      detailsAction: { label: t(label), onClick: openDetails },
    });
    notifiedFailure = signature;

    function openDetails() {
      const pending = lifecycle.value?.reset;
      const currentError = lifecycle.value?.error;
      const entries = currentError?.code === 'TARGET_NOT_EMPTY' ? currentError.details?.entries : undefined;
      const names = Array.isArray(entries) ? entries.filter((entry): entry is string => typeof entry === 'string') : [];
      const facts = typeof lines === 'function' ? lines() : lines;
      const detailLines = names.length ? [...facts, t('storageLifecycle.unknownEntries'), ...names] : [...facts];
      const close = showDetails(title, detailLines, recovery ? {
        label: t(pending?.pending ? 'storageLifecycle.resumeReset' : 'storageLifecycle.cleanup'), run: () => {
          close?.();
          currentRecovery?.();
        },
      } : undefined);
    }
  }

  function clearFailure() {
    dismissNotification(failureToast);
    failureToast = undefined;
    notifiedFailure = '';
  }

  // Resident notifications are rebuilt in the new language; a transient success toast keeps its wording.
  function refreshNotifications() {
    for (const toast of [failureToast, resetProgress, noticesToast]) dismissNotification(toast);
    failureToast = undefined;
    resetProgress = undefined;
    noticesToast = undefined;
    for (const id of noticesShown) shownNotices.delete(id);
    noticesShown = [];
    notifiedFailure = '';
    if (lifecycle.value) syncNotifications(lifecycle.value);
    // A failed refresh has no state to rebuild from; keep its resident notice in the new language.
    if (pollFailure) {
      const reason = errorText(pollFailure);
      notifyFailure(t(pollFailure.titleKey), reason,
        [reason, pollFailure.code, ...failureFactLines(pollFailure)].filter((line): line is string => Boolean(line)),
        'poll');
    }
  }

  watch(locale, refreshNotifications);

  function errorText(source: string | FailureFacts) {
    return resolveErrorText(t, source);
  }

  /** Stage and reason lines of a failure whose code alone does not locate it. */
  function failureFactLines(failure: FailureFacts) {
    return [failure.stage && `${t('diagnostics.stage')}: ${failure.stage}`,
      failure.reasonCode && `${t('diagnostics.reasonCode')}: ${failure.reasonCode}`,
    ].filter((line): line is string => Boolean(line));
  }

  function syncNotifications(state: StorageLifecycle) {
    const reset = state.reset;
    if (state.lifecycle_status === 'resetting' && !confirmingReset.value) {
      if (resetSuccess !== undefined) {
        dismissNotification(resetSuccess);
        resetSuccess = undefined;
      }
      resetProgress ??= notifyHost('info', t('storageLifecycle.resetting'), { duration: Infinity });
    } else if (resetProgress !== undefined) {
      dismissNotification(resetProgress);
      resetProgress = undefined;
    }
    const resetFailed = reset?.step === 'failed';
    const error = resetFailed ? reset.error ?? state.error : state.error;
    if (resetFailed || (error && ['waiting_retry', 'waiting_user'].includes(state.lifecycle_status))) {
      const title = t(resetFailed ? 'storageLifecycle.resetSteps.failed' : 'storageLifecycle.failureTitle');
      const reason = error?.details?.reason === 'reset_interrupted' ? t('storageLifecycle.resetInterrupted')
        : !resetFailed && error?.details?.config_invalid === true ? t('storageLifecycle.configInvalid')
          : error ? errorText(error.code) : title;
      const lines = [reason, error?.code, error?.message === error?.code ? null : error?.message,
        ...failureFactLines({ stage: error?.stage, reasonCode: error?.reason_code }),
        typeof error?.details?.request_id === 'string' && t('diagnostics.requestId') + ' ' + error.details.request_id,
        t('storageLifecycle.location') + ': ' + state.data_root.path,
        typeof error?.details?.path === 'string' ? error.details.path : null,
        reset?.backup_path && t('storageLifecycle.backupPath') + ': ' + reset.backup_path,
        reset?.pending && reset.backup_available === false && t(reset.backup_reselect
          ? 'storageLifecycle.backupReselectHint' : 'storageLifecycle.backupReconnectHint'),
        reset?.moved.length && t('storageLifecycle.backupFiles') + ': ' + reset.moved.join(', '),
      ].filter((line): line is string => typeof line === 'string' && Boolean(line));
      currentStorageFailureLines = lines;
      // The signature follows the shown title, reason and recovery actions; attempt messages and
      // diagnostic ids change on every retry and must not create a second notification. It stays
      // language independent so a rebuilt toast keeps reporting the same notification.
      notifyFailure(title, resetFailed ? reason : undefined, () => currentStorageFailureLines, JSON.stringify([resetFailed, error?.code, error?.details?.reason,
        error?.details?.path, reset?.backup_path, reset?.backup_available, reset?.backup_reselect,
        state.lifecycle_status]), resetFailed || state.lifecycle_status === 'waiting_user');
    } else if (state.lifecycle_status === 'ready') {
      clearFailure();
    }
    if (reset?.step === 'completed' && reset.backup_path && reset.backup_path !== notifiedReset) {
      notifiedReset = reset.backup_path;
      const title = t('storageLifecycle.resetSteps.completed');
      const description = reset.workspace_path ? t(reset.workspace_created
        ? 'storageLifecycle.newWorkspace' : 'storageLifecycle.reusedWorkspace', { path: reset.workspace_path }) : undefined;
      const lines = [t('storageLifecycle.backupPath') + ': ' + reset.backup_path];
      if (description) lines.unshift(description);
      resetSuccess = notifyHost('success', title, { description, duration: 4000,
        action: { label: t('storageLifecycle.diagnostics'), onClick: () => showDetails(title, lines) } });
    }
    const uncleared = (state.notices ?? []).filter(notice => acknowledgedNotices.has(notice.id) &&
      !reportedUnclearedNotices.has(notice.id));
    if (uncleared.length) {
      uncleared.forEach(notice => reportedUnclearedNotices.add(notice.id));
      console.error('AstroPhoto acknowledged storage notices are still listed; the data root did not clear them',
        uncleared.map(notice => ({ id: notice.id, type: notice.type })));
    }
    const notices = (state.notices ?? []).filter(notice => !acknowledgedNotices.has(notice.id));
    if (noticesToast !== undefined && !notices.some(notice => noticesShown.includes(notice.id))) {
      dismissNotification(noticesToast);
      noticesToast = undefined;
      noticesShown = [];
    }
    if (notices.some(notice => !shownNotices.has(notice.id))) {
      notices.forEach(notice => shownNotices.add(notice.id));
      // One toast carries every listed notice: a later notice replaces it instead of stacking
      // another toast, and one action confirms all of them.
      dismissNotification(noticesToast);
      const ids = notices.map(notice => notice.id);
      noticesShown = ids;
      noticesToast = notifyHost('info', t('storageLifecycle.notices'), {
        duration: Infinity,
        description: notices.map(notice => t(notice.type === 'created' || notice.type === 'storage_created'
          ? 'storageLifecycle.created' : 'storageLifecycle.recovered')).join(' · '),
        action: { label: t('storageLifecycle.acknowledge'), onClick: () => acknowledgeNotices(ids) },
      });
    }
  }

  function schedule(phase: string | undefined) {
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
    if (disposed || !visible || suspended || !hostConnected) return;
    const delay = intervalFor(phase ?? 'not_open');
    if (delay === undefined) return;
    pollTimer = setTimeout(() => { void poll(); }, delay);
  }

  async function poll(start = false) {
    if (!hostConnected || suspended || disposed) return;
    controller?.abort();
    const current = controller = new AbortController();
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
    try {
      let state = await fetchStorageLifecycle(current.signal);
      if (current.signal.aborted || disposed) return;
      if (state.lifecycle_status === 'not_open' ||
          (start && ['waiting_retry', 'waiting_user'].includes(state.lifecycle_status))) {
        await openPanelStorage(current.signal);
        state = await fetchStorageLifecycle(current.signal);
      }
      if (current.signal.aborted || disposed) return;
      const becameReady = state.lifecycle_status === 'ready' && !ready.value;
      if (becameReady) {
        void getPreviewSettings(current.signal).catch(error => {
          if (!current.signal.aborted) console.warn('AstroPhoto preview settings are unavailable; the canvas keeps its defaults',
            displayError(error).code);
        });
      }
      lifecycle.value = state;
      ready.value = state.lifecycle_status === 'ready';
      workflowCache(app)?.setStorageReady(ready.value);
      pollFailure = undefined;
      syncNotifications(state);
      schedule(state.lifecycle_status);
    } catch (error) {
      if (current.signal.aborted || disposed) return;
      ready.value = false;
      workflowCache(app)?.setStorageReady(false);
      const titleKey = lifecycle.value ? 'storageLifecycle.stale' : 'storageLifecycle.error';
      const failure = displayError(error);
      pollFailure = { titleKey, code: failure.code, stage: failure.stage, reasonCode: failure.reasonCode };
      notifyFailure(t(titleKey), errorText(failure),
        [errorText(failure), failure.code, ...failureFactLines(failure)].filter((line): line is string => Boolean(line)),
        'poll');
      schedule(undefined);
    }
  }

  async function acknowledgeNotices(ids: string[]) {
    if (acknowledgingNotices || ids.length === 0) return;
    acknowledgingNotices = true;
    try {
      await acknowledgeStorageNotices(ids);
      ids.forEach(id => acknowledgedNotices.add(id));
      // The acknowledged toast must not offer the same confirmation again while the host clears them.
      dismissNotification(noticesToast);
      noticesToast = undefined;
      noticesShown = [];
      await poll();
    } catch (error) {
      const failure = displayError(error);
      notifyFailure(t('storageLifecycle.noticeError'), errorText(failure),
        [errorText(failure), failure.code, ...failureFactLines(failure)].filter((line): line is string => Boolean(line)),
        'notice:' + failure.code);
    } finally {
      acknowledgingNotices = false;
    }
  }

  async function reset() {
    if (recoveryBusy.value) return;
    recoveryBusy.value = true;
    ready.value = false;
    workflowCache(app)?.setStorageReady(false);
    clearFailure();
    try {
      await resetStorage();
      await poll();
      return undefined;
    } catch (error) {
      const failure = displayError(error);
      notifyFailure(t('storageLifecycle.resetSteps.failed'), errorText(failure),
        [errorText(failure), failure.code, ...failureFactLines(failure)].filter((line): line is string => Boolean(line)),
        'reset-request:' + failure.code, true);
      void poll();
      return failure.code;
    } finally {
      recoveryBusy.value = false;
    }
  }

  function action(label: string, run: () => void, variant: 'primary' | 'secondary' = 'secondary', disabled = false) {
    return h('button', { type: 'button', class: buttonVariants({ variant, size: 'md' }), onClick: run, disabled }, label);
  }

  function confirmReset() {
    if (confirmingReset.value || recoveryBusy.value || !canReset.value) return;
    confirmingReset.value = true;
    const root = lifecycle.value?.data_root.path;
    const destination = lifecycle.value?.reset?.pending ? lifecycle.value.reset.backup_path : root && root + '.backup-N';
    try {
      const close = showReactiveDialog(t('storageLifecycle.cleanupTitle'), () => h('div', { class: 'space-y-3' }, [
        h('p', t('storageLifecycle.resetConfirmation')),
        h('p', { style: { overflowWrap: 'anywhere' } }, [t('storageLifecycle.backupDestination'), ' ', destination]),
        h('div', { class: 'mt-4 flex justify-end gap-2' }, [
          action(t('storageLifecycle.cancelReset'), close),
          action(t('storageLifecycle.startReset'), () => {
            close();
            void reset();
          }, 'primary'),
        ]),
      ]), () => { confirmingReset.value = false; });
    } catch (error) {
      confirmingReset.value = false;
      notifyHost('error', errorText(displayError(error)));
    }
  }
  currentRecovery = confirmReset;

  function pause() {
    suspended = true;
    ready.value = false;
    workflowCache(app)?.setStorageReady(false);
    controller?.abort();
    controller = undefined;
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
  }

  function resume() {
    if (!suspended || disposed) return;
    suspended = false;
    visible = true;
    void poll();
  }

  function onVisibilityChange() {
    if (document.visibilityState === 'hidden') {
      visible = false;
      pause();
    } else if (!visible) {
      visible = true;
      suspended = false;
      void poll();
    }
  }

  function onPageHide() {
    visible = false;
    pause();
  }

  function onPageShow() {
    visible = true;
    resume();
  }

  function onHostReconnected() {
    hostConnected = true;
    pause();
    if (visible) resume();
  }

  function onHostReconnecting() {
    hostConnected = false;
    pause();
  }

  if (cache) watch(cache.connected, connected => {
    if (!connected) pause();
    else if (visible && hostConnected) resume();
  }, { flush: 'sync' });

  function stop() {
    disposed = true;
    // Unmounting the sidebar ends its polling, but the connected canvas still owns its cache.
    ready.value = false;
    if (currentRecovery === confirmReset) currentRecovery = undefined;
    controller?.abort();
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
    document.removeEventListener('visibilitychange', onVisibilityChange);
    window.removeEventListener('pagehide', onPageHide);
    window.removeEventListener('pageshow', onPageShow);
    app.api.removeEventListener('reconnecting', onHostReconnecting);
    app.api.removeEventListener('reconnected', onHostReconnected);
  }

  document.addEventListener('visibilitychange', onVisibilityChange);
  window.addEventListener('pagehide', onPageHide);
  window.addEventListener('pageshow', onPageShow);
  app.api.addEventListener('reconnecting', onHostReconnecting);
  app.api.addEventListener('reconnected', onHostReconnected);
  onScopeDispose(stop);
  if (visible) void poll();

  return {
    lifecycle,
    ready,
    recoveryBusy,
    phase,
    canReset,
    confirmingReset,
    refresh: poll,
    confirmReset,
    stop,
  };
}

export type StorageLifecycleController = ReturnType<typeof useStorageLifecycle>;
