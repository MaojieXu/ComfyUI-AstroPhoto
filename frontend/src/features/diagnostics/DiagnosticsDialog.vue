<script setup lang="ts">
import { computed, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Checkbox from '@comfyorg/design-system/checkbox/Checkbox';
import RadioGroup from '@comfyorg/design-system/radio-group/RadioGroup';
import RadioGroupItem from '@comfyorg/design-system/radio-group/RadioGroupItem';
import Dialog from '@comfyorg/design-system/dialog/Dialog';
import DialogContent from '@comfyorg/design-system/dialog/DialogContent';
import DialogDescription from '@comfyorg/design-system/dialog/DialogDescription';
import DialogHeader from '@comfyorg/design-system/dialog/DialogHeader';
import DialogOverlay from '@comfyorg/design-system/dialog/DialogOverlay';
import DialogPortal from '@comfyorg/design-system/dialog/DialogPortal';
import DialogTitle from '@comfyorg/design-system/dialog/DialogTitle';
import { fetchDiagnostics, saveArchive } from '../../api/diagnostics';
import { displayError } from '../../api/client';
import { confirmAction } from '../../host/dialog';
import { errorText } from '../../i18n/errorText';
import './diagnostics.css';

const props = withDefaults(defineProps<{
  open: boolean; operationId?: string; runId?: string; since?: string; until?: string; title?: string;
}>(), { operationId: '', runId: '', since: '', until: '', title: '' });
const emit = defineEmits<{ 'update:open': [value: boolean] }>();
const { t, locale } = useI18n();
const id = useId();
const scope = ref<'error' | 'task' | 'recent'>(props.operationId ? 'task' : props.runId || props.since ? 'error' : 'recent');
const raw = ref(false);
const busy = ref(false);
const problem = ref<ReturnType<typeof displayError> | null>(null);
const downloaded = ref(false);
const hasErrorScope = computed(() => Boolean(props.operationId || props.runId || props.since || props.until));
const hasTaskScope = computed(() => Boolean(props.operationId));
const scopeLabel = computed(() => t(scope.value === 'error' ? 'diagnostics.scopeError'
  : scope.value === 'task' ? 'diagnostics.scopeTask' : 'diagnostics.scopeRecent'));
const canExport = computed(() => !busy.value && (scope.value === 'recent' || scope.value === 'task' && hasTaskScope.value
  || scope.value === 'error' && hasErrorScope.value));
const windowText = computed(() => {
  if (!props.since || !props.until) return '';
  const format = (value: string) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat(locale.value === 'zh' ? 'zh-CN' : 'en-US', {
      dateStyle: 'short', timeStyle: 'medium',
    }).format(date);
  };
  return t('diagnostics.window', { since: format(props.since), until: format(props.until) });
});

function reset() {
  scope.value = hasTaskScope.value ? 'task' : hasErrorScope.value ? 'error' : 'recent';
  raw.value = false;
  problem.value = null;
  downloaded.value = false;
  busy.value = false;
}
function close() { emit('update:open', false); }
async function run() {
  if (!canExport.value) return;
  if (raw.value) {
    const confirmed = await confirmAction(t('diagnostics.rawConfirmTitle'), t('diagnostics.rawConfirmMessage'));
    if (!confirmed) return;
  }
  busy.value = true;
  problem.value = null;
  downloaded.value = false;
  try {
    const body: Record<string, unknown> = { include_raw_output: raw.value, raw_acknowledged: raw.value };
    if (scope.value === 'task' && props.operationId) body.operation_id = props.operationId;
    if (scope.value === 'error') {
      if (props.runId) body.run_id = props.runId;
      else if (props.operationId) body.operation_id = props.operationId;
      if (props.since) body.since = props.since;
      if (props.until) body.until = props.until;
    }
    if (scope.value === 'recent') body.since = new Date(Date.now() - 30 * 60 * 1000).toISOString();
    const archive = await fetchDiagnostics(body);
    saveArchive(archive);
    downloaded.value = true;
  } catch (cause) {
    problem.value = displayError(cause);
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <Dialog :open="open" @update:open="value => { if (!value) close(); else { reset(); } }">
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
            <fieldset v-if="hasErrorScope || hasTaskScope" class="ap-diagnostics-scope">
              <legend>{{ t('diagnostics.scope') }}</legend>
              <RadioGroup v-model="scope" class="ap-diagnostics-scope-options">
                <label v-if="hasErrorScope" class="ap-diagnostics-scope-option">
                  <RadioGroupItem value="error" />
                  <span>{{ t('diagnostics.scopeError') }}</span>
                </label>
                <label v-if="hasTaskScope" class="ap-diagnostics-scope-option">
                  <RadioGroupItem value="task" />
                  <span>{{ t('diagnostics.scopeTask') }}</span>
                </label>
                <label class="ap-diagnostics-scope-option">
                  <RadioGroupItem value="recent" />
                  <span>{{ t('diagnostics.scopeRecent') }}</span>
                </label>
              </RadioGroup>
            </fieldset>
            <p class="ap-diagnostics-summary">{{ t('diagnostics.includes', { scope: scopeLabel }) }}</p>
            <p v-if="windowText" class="ap-diagnostics-summary">{{ windowText }}</p>
            <label class="ap-diagnostics-raw">
              <Checkbox v-model="raw" />
              <span>{{ t('diagnostics.raw') }}</span>
            </label>
            <p v-if="raw" class="ap-diagnostics-warning" role="warning">{{ t('diagnostics.rawWarning') }}</p>
            <p v-if="problem" class="ap-task-error" role="alert">{{ errorText(t, problem) }}</p>
            <p v-if="downloaded" class="ap-diagnostics-ok" role="status">{{ t('diagnostics.downloaded') }}</p>
            <div class="ap-diagnostics-actions">
              <Button type="button" variant="textonly" size="md" @click="close">{{ t('diagnostics.cancel') }}</Button>
              <Button type="button" variant="primary" size="md" :disabled="!canExport" @click="run">
                {{ t(raw ? 'diagnostics.exportRaw' : 'diagnostics.export') }}
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </DialogPortal>
  </Dialog>
</template>
