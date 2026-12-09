<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Checkbox from '@comfyorg/design-system/checkbox/Checkbox';
import Dialog from '@comfyorg/design-system/dialog/Dialog';
import DialogContent from '@comfyorg/design-system/dialog/DialogContent';
import DialogDescription from '@comfyorg/design-system/dialog/DialogDescription';
import DialogHeader from '@comfyorg/design-system/dialog/DialogHeader';
import DialogOverlay from '@comfyorg/design-system/dialog/DialogOverlay';
import DialogPortal from '@comfyorg/design-system/dialog/DialogPortal';
import DialogTitle from '@comfyorg/design-system/dialog/DialogTitle';
import {
  fetchDiagnostics, getDiagnostics, saveArchive,
  type DiagnosticDetail, type DiagnosticSelector,
} from '../../api/diagnostics';
import { displayError } from '../../api/client';
import { confirmAction } from '../../host/dialog';
import { errorText } from '../../i18n/errorText';
import './diagnostics.css';

const props = withDefaults(defineProps<{
  open: boolean;
  selector?: DiagnosticSelector | null;
  since?: string;
  until?: string;
  title?: string;
}>(), { selector: null, since: '', until: '', title: '' });
const emit = defineEmits<{ 'update:open': [value: boolean] }>();
const { t, locale } = useI18n();
const id = useId();
const detail = ref<DiagnosticDetail | null>(null);
const raw = ref(false);
const busy = ref(false);
const problem = ref<ReturnType<typeof displayError> | null>(null);
const queryProblem = ref<string>('');
const downloaded = ref(false);
let controller: AbortController | null = null;

const selectorText = computed(() => props.selector ? `${props.selector.kind}: ${props.selector.id}` : '');
const statusText = computed(() => {
  const status = detail.value?.status;
  return status ? t(`diagnostics.status.${status}`) : '';
});
const eventLines = computed(() => (detail.value?.events ?? []).slice(0, 8).map(event => ({
  id: event.event_id,
  when: new Date(event.occurred_at_ms).toLocaleString(locale.value === 'zh' ? 'zh-CN' : 'en-US'),
  text: [event.event_name, event.stage, event.error_code, event.reason_code].filter(Boolean).join(' · '),
})));
const noteText = computed(() => (detail.value?.evidence_notes ?? []).map(note => note.code));

function reset() {
  raw.value = false;
  problem.value = null;
  queryProblem.value = '';
  downloaded.value = false;
  busy.value = false;
  detail.value = null;
  controller?.abort();
  controller = null;
}
function close() { emit('update:open', false); }

async function load() {
  if (!props.selector) return;
  controller?.abort();
  controller = new AbortController();
  queryProblem.value = '';
  try {
    detail.value = await getDiagnostics(props.selector, controller.signal);
  } catch (cause) {
    if (controller.signal.aborted) return;
    const failure = displayError(cause);
    queryProblem.value = errorText(t, failure);
  }
}

async function run() {
  if (busy.value || !props.selector) return;
  if (raw.value) {
    const confirmed = await confirmAction(t('diagnostics.rawConfirmTitle'), t('diagnostics.rawConfirmMessage'));
    if (!confirmed) return;
  }
  busy.value = true;
  problem.value = null;
  downloaded.value = false;
  try {
    const body: Record<string, unknown> = {
      selector: props.selector,
      include_raw_output: raw.value,
      raw_acknowledged: raw.value,
    };
    if (props.since) body.since = props.since;
    if (props.until) body.until = props.until;
    const archive = await fetchDiagnostics(body);
    saveArchive(archive);
    downloaded.value = true;
  } catch (cause) {
    problem.value = displayError(cause);
  } finally {
    busy.value = false;
  }
}

watch(() => props.open, value => { if (value) { reset(); void load(); } }, { immediate: true });
onBeforeUnmount(() => controller?.abort());
</script>

<template>
  <Dialog :open="open" @update:open="value => { if (!value) close(); }">
    <DialogPortal>
      <DialogOverlay />
      <DialogContent size="sm" :aria-describedby="id + '-description'">
        <div class="astrophoto-ui ap-dialog-scope ap-diagnostics-dialog">
          <DialogHeader class="ap-diagnostics-header">
            <DialogTitle>{{ title || t('diagnostics.title') }}</DialogTitle>
            <Button type="button" variant="muted-textonly" size="icon" icon="icon-[lucide--x]"
              :aria-label="t('diagnostics.close')" @click="close" />
          </DialogHeader>
          <div class="ap-diagnostics-body">
            <DialogDescription :id="id + '-description'">{{ t('diagnostics.description') }}</DialogDescription>
            <p v-if="selectorText" class="ap-diagnostics-summary"><code>{{ selectorText }}</code></p>
            <p v-if="queryProblem" class="ap-task-error" role="alert">{{ t('diagnostics.queryFailed') }} {{ queryProblem }}</p>
            <p v-else-if="statusText" class="ap-diagnostics-summary" role="status">{{ statusText }}</p>
            <p v-if="noteText.length" class="ap-diagnostics-warning">{{ t('diagnostics.evidence') }}: {{ noteText.join(', ') }}</p>
            <ul v-if="eventLines.length" class="ap-diagnostics-events">
              <li v-for="line in eventLines" :key="line.id">
                <span class="ap-diagnostics-time">{{ line.when }}</span>
                <span>{{ line.text }}</span>
              </li>
            </ul>
            <label class="ap-diagnostics-raw">
              <Checkbox v-model="raw" />
              <span>{{ t('diagnostics.raw') }}</span>
            </label>
            <p v-if="raw" class="ap-diagnostics-warning" role="warning">{{ t('diagnostics.rawWarning') }}</p>
            <p v-if="problem" class="ap-task-error" role="alert">{{ errorText(t, problem) }}</p>
            <p v-if="downloaded" class="ap-diagnostics-ok" role="status">{{ t('diagnostics.downloaded') }}</p>
            <div class="ap-diagnostics-actions">
              <Button type="button" variant="textonly" size="md" @click="close">{{ t('diagnostics.cancel') }}</Button>
              <Button type="button" variant="primary" size="md" :disabled="busy || !selector" @click="run">
                {{ t(raw ? 'diagnostics.exportRaw' : 'diagnostics.export') }}
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </DialogPortal>
  </Dialog>
</template>
