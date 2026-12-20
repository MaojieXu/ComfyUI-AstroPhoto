<script setup lang="ts">
import { ref, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Dialog from '@comfyorg/design-system/dialog/Dialog';
import DialogContent from '@comfyorg/design-system/dialog/DialogContent';
import DialogDescription from '@comfyorg/design-system/dialog/DialogDescription';
import DialogHeader from '@comfyorg/design-system/dialog/DialogHeader';
import DialogOverlay from '@comfyorg/design-system/dialog/DialogOverlay';
import DialogPortal from '@comfyorg/design-system/dialog/DialogPortal';
import DialogTitle from '@comfyorg/design-system/dialog/DialogTitle';
import {
  downloadSessionLog, type DiagnosticSelector,
} from '../../api/diagnostics';
import { displayError } from '../../api/client';
import { errorText } from '../../i18n/errorText';
import './diagnostics.css';

const props = withDefaults(defineProps<{
  open: boolean;
  selector?: DiagnosticSelector | null;
  title?: string;
}>(), { selector: null, title: '' });
const emit = defineEmits<{ 'update:open': [value: boolean] }>();
const { t } = useI18n();
const id = useId();
const busy = ref(false);
const problem = ref<ReturnType<typeof displayError> | null>(null);
const downloaded = ref(false);

function reset() {
  problem.value = null;
  downloaded.value = false;
  busy.value = false;
}
function close() { emit('update:open', false); }

async function run() {
  if (busy.value) return;
  busy.value = true;
  problem.value = null;
  downloaded.value = false;
  try {
    await downloadSessionLog();
    downloaded.value = true;
  } catch (cause) {
    problem.value = displayError(cause);
  } finally {
    busy.value = false;
  }
}

watch(() => props.open, value => { if (value) reset(); });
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
            <p v-if="selector?.kind === 'operation_id'">{{ t('diagnostics.taskId') }}: <code>{{ selector.id }}</code></p>
            <p v-if="problem" class="ap-task-error" role="alert">{{ errorText(t, problem) }}</p>
            <p v-if="downloaded" class="ap-diagnostics-ok" role="status">{{ t('diagnostics.downloaded') }}</p>
            <div class="ap-diagnostics-actions">
              <Button type="button" variant="textonly" size="md" @click="close">{{ t('diagnostics.cancel') }}</Button>
              <Button type="button" variant="primary" size="md" :disabled="busy" @click="run">
                {{ t('diagnostics.export') }}
              </Button>
            </div>
          </div>
        </div>
      </DialogContent>
    </DialogPortal>
  </Dialog>
</template>
