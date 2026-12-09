import { computed, h, onScopeDispose, shallowRef, watch, type ShallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import type { ToastId } from '@comfyorg/comfyui-frontend-types';
import {
  acknowledgeNotices as acknowledgeStorageNotices,
  fetchStorageLifecycle,
  openPanelStorage,
  recoverDatabase as recoverStorageDatabase,
  resetStorage,
  type StorageLifecycle,
} from '../../api/status';
import { displayError } from '../../api/client';
import { showDetails, showReactiveDialog } from '../../host/dialog';
import { buttonVariants } from '@comfyorg/design-system/button.variants';
import Input from '@comfyorg/design-system/input/Input';
import { dismissNotification, notifyHost } from '../../host/notify';
import { nativePicker } from './nativePicker';
import { getPreviewSettings } from '@/node_components/preview/settings';
import { workflowCache } from '../../host/workflowCache';
import { app } from '../../host/comfy';
import { formatBytes } from './format';
import { errorText as resolveErrorText } from '../../i18n/errorText';

const OPENING_MS = 1000;
const RETRY_MS = 5000;
const WAITING_USER_MS = 10000;
const READY_MS = 10000;
let notifiedFailure = '';
let failureToast: ToastId | undefined;
let notifiedReset = '';
let resetProgress: ToastId | undefined;
let resetSuccess: ToastId | undefined;
let noticesToast: ToastId | undefined;
let noticesShown: string[] = [];
const shownNotices = new Set<string>();
let currentRecovery: ((chooseAnother?: boolean, diagnostics?: string[]) => void) | undefined;
let pollFailure: { titleKey: string; code: string } | undefined;

function joinHostPath(directory: string, name: string) {
  const separator = directory.includes('\\') ? '\\' : '/';
  return directory.replace(/[\\/]+$/, '') + separator + name;
}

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
  const recoveryBusy = shallowRef(false);
  const confirmingReset = shallowRef(false);
  const phase = computed(() => lifecycle.value?.lifecycle_status ?? 'not_open');
  const canReset = computed(() => ['ready', 'waiting_user', 'waiting_retry'].includes(phase.value));
  const canRecoverDatabase = computed(() => lifecycle.value?.lifecycle_status === 'waiting_user' &&
    lifecycle.value?.error?.details?.database_recovery_available === true);
  let pollTimer: ReturnType<typeof setTimeout> | undefined;
  let controller: AbortController | undefined;
  let disposed = false;
  let visible = document.visibilityState !== 'hidden';
  let suspended = false;

  function notifyFailure(title: string, reason: string, lines: string[], signature: string, recovery = false,
                         code?: string) {
    if (signature === notifiedFailure) return;
    if (failureToast !== undefined) dismissNotification(failureToast);
    const direct = recovery && !lifecycle.value?.reset?.pending && !canRecoverDatabase.value &&
      lifecycle.value?.error?.details?.config_invalid === true;
    const label = direct ? 'storageLifecycle.cleanup' : recovery ? 'storageLifecycle.recoveryOptions' : 'storageLifecycle.diagnostics';
    failureToast = notifyHost('error', title, {
      description: reason, duration: Infinity,
      action: { label: t(label), onClick: direct ? () => currentRecovery?.(false, lines) : openDetails },
    }, { area: 'storage', key: signature, errorCode: code });
    notifiedFailure = signature;

    function openDetails() {
      const pending = lifecycle.value?.reset;
      const currentError = lifecycle.value?.error;
      const entries = currentError?.code === 'TARGET_NOT_EMPTY' ? currentError.details?.entries : undefined;
      const names = Array.isArray(entries) ? entries.filter((entry): entry is string => typeof entry === 'string') : [];
      const detailLines = names.length ? [...lines, t('storageLifecycle.unknownEntries'), ...names] : [...lines];
      const close = showDetails(title, detailLines, recovery ? {
        label: t(pending?.pending ? 'storageLifecycle.resumeReset' : 'storageLifecycle.cleanup'), run: () => {
          close?.();
          currentRecovery?.(false, detailLines);
        },
      } : undefined, recovery && pending?.backup_reselect ? {
        label: t('storageLifecycle.reselectBackup'), run: () => { close?.(); currentRecovery?.(true, detailLines); },
      } : undefined, canRecoverDatabase.value ? {
        label: t('storageLifecycle.selectDatabase'), run: () => { close?.(); void selectDatabase(); },
      } : undefined, { label: t('diagnostics.copyEvidence'), copied: t('diagnostics.copyEvidenceDone'),
        failed: t('diagnostics.copyEvidenceFailed') });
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
    if (pollFailure) notifyFailure(t(pollFailure.titleKey), errorText(pollFailure.code),
      [errorText(pollFailure.code), pollFailure.code], 'poll', false, pollFailure.code);
  }

  watch(locale, refreshNotifications);

  function errorText(code: string) {
    return resolveErrorText(t, code);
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
        error?.event_id && t('storageLifecycle.diagnostic') + ': ' + error.event_id,
        t('storageLifecycle.location') + ': ' + state.data_root.path,
        typeof error?.details?.path === 'string' ? error.details.path : null,
        reset?.backup_path && t('storageLifecycle.backupPath') + ': ' + reset.backup_path,
        reset?.pending && reset.backup_available === false && t(reset.backup_reselect
          ? 'storageLifecycle.backupReselectHint' : 'storageLifecycle.backupReconnectHint'),
        reset?.moved.length && t('storageLifecycle.backupFiles') + ': ' + reset.moved.join(', '),
      ].filter((line): line is string => typeof line === 'string' && Boolean(line));
      // The signature follows the shown title, reason and recovery actions; attempt messages and
      // diagnostic ids change on every retry and must not create a second notification.
      notifyFailure(title, reason, lines, JSON.stringify([resetFailed, error?.code, reason, error?.details?.path,
        reset?.backup_path, reset?.backup_available, reset?.backup_reselect,
        error?.details?.database_recovery_available]), true, error?.code);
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
    const notices = (state.notices ?? []).filter(notice => !shownNotices.has(notice.id));
    if (noticesToast !== undefined && !(state.notices ?? []).some(notice => noticesShown.includes(notice.id))) {
      dismissNotification(noticesToast);
      noticesToast = undefined;
      noticesShown = [];
    }
    if (notices.length) {
      notices.forEach(notice => shownNotices.add(notice.id));
      noticesShown = notices.map(notice => notice.id);
      noticesToast = notifyHost('info', t('storageLifecycle.notices'), {
        duration: Infinity,
        description: notices.map(notice => t(notice.type === 'created' || notice.type === 'storage_created'
          ? 'storageLifecycle.created' : 'storageLifecycle.recovered')).join(' · '),
        action: { label: t('storageLifecycle.acknowledge'), onClick: () => acknowledgeNotices(noticesShown) },
      });
    }
  }

  function schedule(phase: string | undefined) {
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
    if (disposed || !visible || suspended) return;
    const delay = intervalFor(phase ?? 'not_open');
    if (delay === undefined) return;
    pollTimer = setTimeout(() => { void poll(); }, delay);
  }

  async function poll(start = false) {
    controller?.abort();
    const current = controller = new AbortController();
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
    try {
      let state = await fetchStorageLifecycle(current.signal);
      if (state.lifecycle_status === 'not_open' ||
          (start && ['waiting_retry', 'waiting_user'].includes(state.lifecycle_status))) {
        await openPanelStorage(current.signal);
        state = await fetchStorageLifecycle(current.signal);
      }
      if (current.signal.aborted || disposed) return;
      if (state.lifecycle_status === 'ready' && lifecycle.value?.lifecycle_status !== 'ready') {
        void getPreviewSettings(current.signal).catch(() => undefined);
        workflowCache(app)?.resync();
      }
      lifecycle.value = state;
      pollFailure = undefined;
      syncNotifications(state);
      schedule(state.lifecycle_status);
    } catch (error) {
      if (current.signal.aborted || disposed) return;
      const titleKey = lifecycle.value ? 'storageLifecycle.stale' : 'storageLifecycle.error';
      const code = displayError(error).code;
      pollFailure = { titleKey, code };
      notifyFailure(t(titleKey), errorText(code), [errorText(code), code], 'poll', false, code);
      schedule(undefined);
    }
  }

  async function acknowledgeNotices(ids: string[]) {
    try {
      await acknowledgeStorageNotices(ids);
      await poll();
    } catch (error) {
      const code = displayError(error).code;
      notifyFailure(t('storageLifecycle.noticeError'), errorText(code), [code], 'notice:' + code, false, code);
    }
  }

  async function selectDatabase() {
    if (!canRecoverDatabase.value || recoveryBusy.value) return;
    let picked;
    try {
      picked = await nativePicker('file');
    } catch {
      notifyHost('error', t('storageLifecycle.databasePickerError'));
      return;
    }
    if (picked.status === 'cancelled') return;
    if (picked.status !== 'selected' || !picked.path) {
      notifyHost('error', t('storageLifecycle.databasePickerError'));
      return;
    }
    recoveryBusy.value = true;
    clearFailure();
    try {
      await recoverStorageDatabase(picked.path);
      await poll();
    } catch (error) {
      const problem = displayError(error);
      const reason = errorText(problem.code);
      notifyFailure(t('storageLifecycle.databaseRecoveryFailed'), reason,
        [reason, problem.code, problem.message && problem.message !== problem.code ? problem.message : null]
          .filter((line): line is string => typeof line === 'string' && Boolean(line)),
        'database-recovery:' + problem.code, true, problem.code);
    } finally {
      recoveryBusy.value = false;
    }
  }

  async function reset(directory?: string, backupId?: string) {
    if (recoveryBusy.value) return;
    recoveryBusy.value = true;
    clearFailure();
    try {
      await resetStorage(directory, backupId);
      await poll();
      return undefined;
    } catch (error) {
      const code = displayError(error).code;
      notifyFailure(t('storageLifecycle.resetSteps.failed'), errorText(code), [code], 'reset-request:' + code, true, code);
      return code;
    } finally {
      recoveryBusy.value = false;
    }
  }

  function action(label: string, run: () => void, variant: 'primary' | 'secondary' = 'secondary', disabled = false) {
    return h('button', { type: 'button', class: buttonVariants({ variant, size: 'md' }), onClick: run, disabled }, label);
  }

  function backupField(directory: ShallowRef<string>) {
    const picking = shallowRef(false);
    const pickerFailed = shallowRef(false);
    async function browse() {
      if (picking.value) return;
      picking.value = true;
      pickerFailed.value = false;
      try {
        const result = await nativePicker('folder');
        if (result.status === 'selected' && result.path) directory.value = result.path;
        else if (result.status !== 'cancelled') pickerFailed.value = true;
      } catch {
        pickerFailed.value = true;
      } finally {
        picking.value = false;
      }
    }
    return {
      picking,
      render: () => h('div', { class: 'space-y-2' }, [
        h('label', { class: 'block' }, [t('storageLifecycle.backupPath'), h(Input, {
          modelValue: directory.value, disabled: picking.value,
          'onUpdate:modelValue': value => { directory.value = String(value ?? ''); },
        })]),
        action(t('storage.browseDirectories'), browse, 'secondary', picking.value),
        pickerFailed.value && h('p', { role: 'status' }, t('storageLifecycle.backupPickerError')),
      ]),
    };
  }

  function confirmReset(chooseAnother = false, diagnostics: string[] = []) {
    if (confirmingReset.value || recoveryBusy.value || !canReset.value) return;
    confirmingReset.value = true;
    let dialogOpened = false;
    try {
      const pending = lifecycle.value?.reset;
      const needsDirectory = !pending?.pending || chooseAnother;
      const root = lifecycle.value?.data_root.path;
      // The server derives the same default from its data root when backup_directory is omitted.
      const defaultDirectory = root && !pending?.pending
        ? joinHostPath(root.replace(/[\\/][^\\/]+$/, ''), 'AstroPhoto Backups') : '';
      const directory = shallowRef(defaultDirectory);
      const editing = shallowRef(chooseAnother);
      const field = backupField(directory);
      const backupId = shallowRef(needsDirectory ? crypto.randomUUID() : undefined);
      const destination = computed(() => {
        if (!needsDirectory) return pending?.backup_path;
        const path = directory.value.trim();
        if (!path) return undefined;
        return joinHostPath(path, 'AstroPhoto-backup-' + backupId.value);
      });
      const started = shallowRef(false);
      const submissionError = shallowRef<string>();
      let previous = lifecycle.value?.reset;
      const close = showReactiveDialog(t(needsDirectory ? 'storageLifecycle.cleanupTitle' : 'storageLifecycle.resumeReset'), () => {
        if (!started.value) return h('div', { class: 'space-y-3' }, [
          h('p', t('storageLifecycle.resetConfirmation')),
          h('ul', { style: { overflowWrap: 'anywhere' } }, [
            h('li', t('storageLifecycle.resetRemoves')), h('li', t('storageLifecycle.resetKeeps')),
          ]),
          h('p', { style: { overflowWrap: 'anywhere' } }, t('storageLifecycle.backupDestination') + ': ' + (destination.value ?? '')),
          needsDirectory && (editing.value ? field.render()
            : action(t('storageLifecycle.changeBackupLocation'), () => { editing.value = true; })),
          diagnostics.length > 0 && h('details', [
            h('summary', t('storageLifecycle.diagnostics')),
            h('ul', { style: { overflowWrap: 'anywhere' } }, diagnostics.map((line, index) => h('li', { key: index }, line))),
          ]),
          h('div', { class: 'mt-4 flex justify-end gap-2' }, [
            action(t('storageLifecycle.cancelReset'), () => close()),
            action(t(needsDirectory ? 'storageLifecycle.startReset' : 'storageLifecycle.resumeReset'), async () => {
              const path = directory.value.trim();
              if (started.value || disposed || !canReset.value || (needsDirectory && !path)) return;
              started.value = true;
              submissionError.value = await reset(needsDirectory && path !== defaultDirectory ? path : undefined, backupId.value);
            }, 'primary', field.picking.value || (needsDirectory && !directory.value.trim())),
          ]),
        ]);
        const current = lifecycle.value?.reset;
        const receipt = current !== previous && !recoveryBusy.value ? current : null;
        const step = submissionError.value ? 'failed' : receipt?.step ?? 'preparing';
        const title = t('storageLifecycle.resetSteps.' + step, t('storageLifecycle.resetting'));
        const finished = step === 'completed' || step === 'failed';
        const total = receipt?.total_bytes ?? 0;
        const copied = Math.min(receipt?.copied_bytes ?? 0, total);
        const measured = step === 'backing_up' && total > 0;
        return h('div', { class: 'space-y-3' }, [
          h('p', { role: 'status' }, title),
          !finished && h('progress', { class: 'w-full', 'aria-label': title,
            ...(measured ? { value: copied, max: total } : {}) }),
          measured && h('p', `${formatBytes(copied)} / ${formatBytes(total)}`),
          h('p', { style: { overflowWrap: 'anywhere' } }, t('storageLifecycle.backupPath') + ': ' + (receipt?.backup_path ?? destination.value)),
          step === 'failed' && h('p', { role: 'alert' }, submissionError.value ? errorText(submissionError.value)
            : receipt?.error ? errorText(receipt.error.code) : title),
          step === 'failed' && needsDirectory && !receipt?.pending && action(t('storageLifecycle.changeBackupLocation'), () => {
            previous = lifecycle.value?.reset;
            backupId.value = crypto.randomUUID();
            submissionError.value = undefined;
            editing.value = true;
            started.value = false;
          }),
          finished && action(t('storageLifecycle.closeReset'), () => close()),
        ]);
      }, () => { confirmingReset.value = false; });
      dialogOpened = true;
    } catch (error) {
      notifyHost('error', errorText(displayError(error).code));
    } finally {
      if (!dialogOpened) confirmingReset.value = false;
    }
  }
  currentRecovery = confirmReset;

  function pause() {
    suspended = true;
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

  function stop() {
    disposed = true;
    if (currentRecovery === confirmReset) currentRecovery = undefined;
    controller?.abort();
    if (pollTimer) clearTimeout(pollTimer);
    pollTimer = undefined;
    document.removeEventListener('visibilitychange', onVisibilityChange);
    window.removeEventListener('pagehide', onPageHide);
    window.removeEventListener('pageshow', onPageShow);
  }

  document.addEventListener('visibilitychange', onVisibilityChange);
  window.addEventListener('pagehide', onPageHide);
  window.addEventListener('pageshow', onPageShow);
  onScopeDispose(stop);
  if (visible) void poll(true);

  return {
    lifecycle,
    recoveryBusy,
    phase,
    canReset,
    canRecoverDatabase,
    confirmingReset,
    refresh: poll,
    confirmReset,
    stop,
  };
}

export type StorageLifecycleController = ReturnType<typeof useStorageLifecycle>;
