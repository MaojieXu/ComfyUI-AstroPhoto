<script setup lang="ts">
import { computed, onMounted, onScopeDispose, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { PopoverRoot, PopoverTrigger, PopoverContent } from 'reka-ui';
import { useIssueNotice } from '../../shared/IssueNotice';
import { displayError } from '../../api/client';
import { isPartialReceipt, mutate, operationPath, type Receipt } from '../../api/storage';
import { cancelDirectImport } from '../assets/imports/api';
import { confirmAction } from '../../host/dialog';
import { errorText } from '../../i18n/errorText';
import { formatBytes } from '../storage/format';
import { DisclosureChevron } from '../../shared/DisclosureChevron';
import {
  canCancelTask, canRetryTask, hasBindingFailure, notifyTask, refreshTaskNotifications, retryTask, setTaskPanelOpen,
  startTaskTracking, suspendTaskTracking, taskLocalErrors, taskPollError, taskReceipts,
} from './taskState';
import type { StorageLifecycleController } from '../storage/useStorageLifecycle';
import './tasks.css';

type LifecycleTask = { kind: 'opening' | 'reset'; phase: string; progress: { value: number; max: number } | null;
  text: string; error: string; terminal: boolean; dismissKey: string };
type PanelTask = {
  key: string; kind: 'import' | 'opening' | 'reset'; name: string; phase: string;
  status: string; progress: { value: number; max: number } | null; progressText: string;
  errors: string[]; job?: Receipt; lifecycle?: LifecycleTask; terminal: boolean;
  cancellable: boolean; retryable: boolean; resumable: boolean; dismissible: boolean;
};
const props = withDefaults(defineProps<{ lifecycle?: StorageLifecycleController; enabled?: boolean }>(), { enabled: true });
const emit = defineEmits<{ resume: [id: string]; settings: [] }>();
const { t, locale } = useI18n();
watch(locale, refreshTaskNotifications);
useIssueNotice(pollIssue);

// A poll failure caused by an unopened store repeats the storage error the lifecycle
// already presents. Keep it inline in the panel instead of stacking a second notice.
function pollIssue() {
  const error = taskPollError.value;
  if (!error) return undefined;
  const state = props.lifecycle?.lifecycle.value;
  const derived = Boolean(state?.error) && ['waiting_user', 'waiting_retry'].includes(state?.lifecycle_status ?? '')
    && (error.code === 'STORAGE_NOT_OPEN' || error.code === 'STORAGE_UNAVAILABLE');
  if (derived) return undefined;
  const reason = errorText(t, error);
  const storageFacts = error.code === 'STORAGE_NOT_OPEN' || error.code === 'STORAGE_UNAVAILABLE';
  const lines = [reason, storageFacts ? t('taskPanel.diagnosticsUnavailable') : '', error.code,
    error.stage ? `${t('diagnostics.stage')}: ${error.stage}` : '',
    error.reasonCode ? `${t('diagnostics.reasonCode')}: ${error.reasonCode}` : '',
    error.requestId ? `${t('diagnostics.requestId')}: ${error.requestId}` : '',
  ].filter(Boolean);
  return { title: t('taskPanel.updateFailed'), description: t('taskPanel.updateFailedHint', { reason }),
    details: lines, code: error.code, area: 'tasks' as const,
    requestId: error.requestId, stage: error.stage, reasonCode: error.reasonCode };
}
const terminalPhases = new Set(['completed', 'failed', 'cancelled']);
const pending = ref('');
const dismissed = ref(readDismissed());
const expanded = ref(readSession('astrophoto.tasks.expanded') === 'true');
const lifetime = new AbortController();

function readSession(key: string) {
  try { return sessionStorage.getItem(key); } catch { return null; }
}
function writeSession(key: string, value: string) {
  try { sessionStorage.setItem(key, value); } catch { /* The panel remains usable without session storage. */ }
}
function readDismissed(): string[] {
  try {
    const value: unknown = JSON.parse(readSession('astrophoto.tasks.dismissed') || '[]');
    return Array.isArray(value) ? value.filter((id): id is string => typeof id === 'string') : [];
  } catch { return []; }
}
function dismissKey(key: string) {
  dismissed.value = [...new Set([...dismissed.value, key])];
  writeSession('astrophoto.tasks.dismissed', JSON.stringify(dismissed.value));
}
function jobProgress(job: Receipt) {
  const processed = job.receipt.processed;
  const total = job.receipt.total;
  return typeof processed === 'number' && typeof total === 'number' && total > 0
    ? { value: processed, max: total } : null;
}
function jobTask(job: Receipt): PanelTask {
  const local = taskLocalErrors.value[job.operation_id];
  const errorCode = job.error?.code || local;
  const partial = isPartialReceipt(job);
  const terminal = terminalPhases.has(job.phase);
  const progress = jobProgress(job);
  const uncertain = job.uncertain === true;
  const errors = [
    errorCode ? errorText(t, errorCode) : '',
    hasBindingFailure(job) ? t('assetLibrary.bindingFailed') : '',
    ...(Array.isArray(job.receipt.errors) ? job.receipt.errors.map(item =>
      `#${item.entry} · ${errorText(t, item.code)}`) : []),
  ].filter(Boolean);
  return {
    key: job.operation_id, kind: job.kind, name: t('taskPanel.import'), phase: job.phase,
    status: uncertain ? t('taskPanel.unconfirmed')
      : hasBindingFailure(job) ? t('taskPanel.bindingPartial') : t('storage.phases.' + (partial ? 'partial' : job.phase), job.phase),
    progress, progressText: progress ? t('taskPanel.count', { processed: progress.value, total: progress.max }) : '',
    errors, job, terminal,
    cancellable: canCancelTask(job),
    retryable: canRetryTask(job),
    resumable: job.receipt.direct_import === true && job.phase === 'paused',
    dismissible: terminal,
  };
}
function lifecycleTasks(): PanelTask[] {
  const controller = props.lifecycle;
  if (!controller) return [];
  const tasks: PanelTask[] = [];
  const state = controller.lifecycle.value;
  if (state?.lifecycle_status === 'opening') {
    tasks.push({
      key: 'lifecycle-opening', kind: 'opening', name: t('taskPanel.opening'), phase: 'opening',
      status: state.step ? t('storageLifecycle.' + state.step, t('storageLifecycle.opening'))
        : t('storageLifecycle.opening'),
      progress: null, progressText: '', errors: [], terminal: false,
      cancellable: false, retryable: false, resumable: false, dismissible: false,
      lifecycle: { kind: 'opening', phase: 'opening', progress: null, text: '', error: '', terminal: false,
        dismissKey: 'lifecycle-opening' },
    });
  }
  const reset = state?.reset;
  if (reset?.step) {
    const total = reset.total_bytes ?? 0;
    const copied = Math.min(reset.copied_bytes ?? 0, total);
    const progress = reset.step === 'backing_up' && total > 0 ? { value: copied, max: total } : null;
    const terminal = reset.step === 'completed' || reset.step === 'failed';
    tasks.push({
      key: 'lifecycle-reset', kind: 'reset', name: t('taskPanel.reset'), phase: reset.step,
      status: t('storageLifecycle.resetSteps.' + reset.step, t('storageLifecycle.resetting')),
      progress, progressText: progress ? `${formatBytes(copied)} / ${formatBytes(total)}` : '',
      errors: reset.error?.code ? [errorText(t, reset.error.code)] : [],
      terminal, cancellable: false, retryable: false, resumable: false, dismissible: terminal,
      lifecycle: { kind: 'reset', phase: reset.step, progress, text: '', error: reset.error?.code ?? '', terminal,
        dismissKey: 'lifecycle-reset' },
    });
  }
  return tasks;
}
const tasks = computed(() => {
  const operationTasks = taskReceipts.value
    .filter(job => !dismissed.value.includes(job.operation_id))
    .map(jobTask);
  const virtual = lifecycleTasks().filter(task => !dismissed.value.includes(task.key));
  return [...operationTasks.filter(task => !task.terminal), ...virtual, ...operationTasks.filter(task => task.terminal)];
});
const active = computed(() => tasks.value.filter(task => !task.terminal).length);
const waiting = computed(() => tasks.value.filter(task => task.phase === 'paused').length);
const finished = computed(() => tasks.value.filter(task => task.terminal).length);
const hasFinished = computed(() => finished.value > 0);
const summary = computed(() => {
  if (taskPollError.value) return t(tasks.value.length ? 'taskPanel.stale' : 'taskPanel.loadFailed');
  if (!tasks.value.length) return t('taskPanel.noTasks');
  if (active.value) {
    if (waiting.value) return t('taskPanel.waiting');
    return t('taskPanel.active', { count: active.value });
  }
  return t('taskPanel.finished', { count: finished.value });
});
function taskStatus(task: PanelTask) {
  if (task.job?.cancel_requested && !task.terminal) return t('taskPanel.cancelling');
  if (task.lifecycle?.error) return errorText(t, task.lifecycle.error);
  return task.status;
}
function hasMore(task: PanelTask) {
  return Boolean(task.job) || (task.resumable && task.cancellable) || task.dismissible;
}
function toggle() {
  expanded.value = !expanded.value;
  writeSession('astrophoto.tasks.expanded', String(expanded.value));
}
function dismiss(task: PanelTask) {
  if (!task.dismissible) return;
  dismissKey(task.key);
}
function clearFinished() {
  const keys = tasks.value.filter(task => task.dismissible).map(task => task.key);
  if (keys.length) {
    dismissed.value = [...new Set([...dismissed.value, ...keys])];
    writeSession('astrophoto.tasks.dismissed', JSON.stringify(dismissed.value));
  }
}
async function retry(task: PanelTask) {
  if (!task.job || pending.value) return;
  pending.value = task.key;
  try { await retryTask(task.job, lifetime.signal); }
  finally { pending.value = ''; }
}
async function cancel(task: PanelTask) {
  if (!task.job || pending.value || !task.cancellable) return;
  if (!await confirmAction(t('taskPanel.cancelConfirmTitle'), t('taskPanel.cancelConfirmMessage'))) return;
  pending.value = task.key;
  try {
    if (task.job.receipt.direct_import === true) {
      const result = await cancelDirectImport(task.job.operation_id, lifetime.signal);
      if (result.phase !== 'cancelled') {
        notifyTask(task.key, `cancel:unconfirmed:${result.phase}`, 'warning', t('taskPanel.cancelFailed'),
          t('taskPanel.cancelUnconfirmed'));
      }
    } else {
      const result = await mutate(operationPath(task.job) + '/cancel', {}, lifetime.signal);
      if (result.cancel_requested !== true && result.phase !== 'cancelled') {
        notifyTask(task.key, `cancel:unconfirmed:${String(result.phase)}`, 'warning', t('taskPanel.cancelFailed'),
          t('taskPanel.cancelUnconfirmed'));
      }
    }
  } catch (cause) {
    if (!lifetime.signal.aborted) {
      const code = (cause as { code?: string }).code || 'unexpected';
      notifyTask(task.key, `cancel:${code}`, 'error', t('taskPanel.cancelFailed'), errorText(t, displayError(cause)));
    }
  } finally { pending.value = ''; }
}
function diagnostics(task: PanelTask) {
  const id = task.job?.operation_id;
  if (!id) return;
  void import('../diagnostics/open').then(module => module.openDiagnostics({
    selector: { kind: 'operation_id', id },
  }));
}
function openSettings() {
  emit('settings');
}
onMounted(() => {
  setTaskPanelOpen(true);
  watch(() => props.enabled && (props.lifecycle?.ready.value ?? true), enabled => {
    if (enabled) startTaskTracking((key, values, fallback) => t(key, values || {}, fallback ?? ''));
    else suspendTaskTracking();
  }, { immediate: true, flush: 'sync' });
});
onScopeDispose(() => {
  lifetime.abort();
  suspendTaskTracking();
  setTaskPanelOpen(false);
});
</script>

<template>
  <aside class="ap-task-panel" :aria-label="t('taskPanel.title')">
    <button class="ap-task-toggle ap-row" type="button" :aria-expanded="expanded" aria-controls="ap-task-list" @click="toggle">
      <DisclosureChevron />
      <strong>{{ t('taskPanel.title') }}</strong>
      <span class="ap-task-summary">{{ summary }}</span>
    </button>
    <div v-show="expanded" id="ap-task-list" class="ap-task-list">
      <div v-if="hasFinished" class="ap-task-list-actions">
        <Button type="button" variant="textonly" size="sm" @click="clearFinished">{{ t('taskPanel.clearFinished') }}</Button>
      </div>
      <p v-if="!tasks.length" class="ap-task-empty">{{ taskPollError ? t('taskPanel.loadFailed') : t('taskPanel.noTasks') }}</p>
      <article v-for="task in tasks" :key="task.key" class="ap-task-item">
        <div class="ap-task-row">
          <strong>{{ task.name }}</strong>
          <Button v-if="task.dismissible" type="button" class="ap-task-dismiss" variant="muted-textonly" size="icon"
            :aria-label="t('taskPanel.dismiss', { name: task.name })" @click="dismiss(task)">
            <i class="icon-[lucide--x] size-4" aria-hidden="true" />
          </Button>
        </div>
        <span>{{ taskStatus(task) }}</span>
        <template v-if="task.progress">
          <progress :value="task.progress.value" :max="task.progress.max" :aria-label="task.name" />
          <span>{{ task.progressText }}</span>
        </template>
        <span v-else-if="task.progressText" class="ap-task-muted">{{ task.progressText }}</span>
        <p v-for="line in task.errors" :key="line" class="ap-task-error">{{ line }}</p>
        <div class="ap-task-actions">
          <Button v-if="task.resumable" type="button" class="ap-task-primary" variant="secondary" size="md"
            :disabled="!!pending" @click="emit('resume', task.job!.operation_id)">{{ t('taskPanel.openImport') }}</Button>
          <Button v-else-if="task.cancellable" type="button" class="ap-task-primary" variant="secondary" size="md"
            :disabled="!!pending || task.job?.cancel_requested" @click="cancel(task)">{{ t('storage.cancel') }}</Button>
          <Button v-else-if="task.retryable" type="button" class="ap-task-primary" variant="secondary" size="md"
            :disabled="!!pending" @click="retry(task)">{{ t('storage.retry') }}</Button>
          <Button v-else-if="task.kind === 'reset'" type="button"
            class="ap-task-primary" variant="secondary" size="md" @click="openSettings">{{ t('taskPanel.openSettings') }}</Button>
          <PopoverRoot v-if="hasMore(task)">
            <PopoverTrigger as-child>
              <Button type="button" class="ap-task-more" variant="muted-textonly" size="icon"
                :aria-label="t('taskPanel.more')" :title="t('taskPanel.more')">
                <i class="icon-[lucide--ellipsis] size-4" aria-hidden="true" />
              </Button>
            </PopoverTrigger>
            <PopoverContent class="ap-task-more-panel" align="end" :side-offset="4">
              <div class="astrophoto-ui ap-task-more-list">
                <Button v-if="task.job" type="button" variant="textonly" size="md" @click="diagnostics(task)">
                  {{ t('taskPanel.diagnostics') }}
                </Button>
                <Button v-if="task.resumable && task.cancellable" type="button" variant="textonly" size="md" @click="cancel(task)">
                  {{ t('storage.cancel') }}
                </Button>
                <Button v-if="task.dismissible" type="button" variant="textonly" size="md" @click="dismiss(task)">
                  {{ t('taskPanel.dismiss', { name: task.name }) }}
                </Button>
              </div>
            </PopoverContent>
          </PopoverRoot>
        </div>
      </article>
    </div>
  </aside>
</template>
