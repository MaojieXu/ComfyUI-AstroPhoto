<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import { useIssueNotice } from '../../shared/IssueNotice';
import { ApiError, displayError } from '../../api/client';
import type { Storage } from '../../api/storage';
import { preflightDataRoot, moveDataRoot, type DataRootPreflight } from '../../api/status';
import { confirmAction } from '../../host/dialog';
import { nativePicker } from './nativePicker';
import { formatBytes } from './format';
import { useErrorText } from '../../i18n/errorText';

const props = defineProps<{ storage: Storage; onStarted?: () => void }>();
const { t } = useI18n();
const target = ref('');
const plan = shallowRef<DataRootPreflight>();
const error = shallowRef<ApiError>();
const checking = ref(false);
const starting = ref(false);
const picked = ref('');
let controller: AbortController | undefined;

const source = computed(() => props.storage.data_root.path);
const receipt = computed(() => props.storage.data_root_receipt);
const blockers = computed(() => {
  const operations = error.value?.details?.active_operations;
  return Array.isArray(operations) ? operations.filter((row): row is Record<string, unknown> => typeof row === 'object' && row !== null && !Array.isArray(row)) : [];
});
const entries = computed(() => {
  const values = error.value?.details?.entries;
  return Array.isArray(values) ? values.filter((value): value is string => typeof value === 'string') : [];
});
const external = computed(() => plan.value?.external_workspaces ?? []);
const errorText = useErrorText();

useIssueNotice(() => error.value ? {
  title: errorText(error.value.code),
  details: [
    error.value.code,
    ...(error.value.code === 'STORAGE_BUSY' ? [t('storage.dataRoot.blockHelp')] : []),
    ...blockers.value.map(row => [row.kind, row.phase, row.id].join(' · ')),
    ...entries.value,
  ],
  retry: target.value.trim() ? check : undefined,
  detailsFirst: true,
} : undefined);

watch(target, () => {
  plan.value = undefined;
  error.value = undefined;
  if (checking.value) {
    controller?.abort();
    checking.value = false;
  }
});
onScopeDispose(() => controller?.abort());

function begin() {
  controller?.abort();
  controller = new AbortController();
  return controller.signal;
}

async function choose() {
  picked.value = '';
  error.value = undefined;
  try {
    const result = await nativePicker('folder');
    if (result.status === 'selected' && result.path) target.value = result.path;
    else if (result.status === 'busy') error.value = new ApiError('STORAGE_BUSY');
    else if (result.status !== 'cancelled') picked.value = t('storage.dataRoot.pickerUnavailable');
  } catch (cause) {
    error.value = displayError(cause);
  }
}

async function check() {
  const path = target.value.trim();
  if (!path || checking.value) return;
  checking.value = true;
  plan.value = undefined;
  error.value = undefined;
  const signal = begin();
  try {
    const result = await preflightDataRoot(path, signal);
    if (!signal.aborted) plan.value = result;
  } catch (cause) {
    if (!signal.aborted) error.value = displayError(cause);
  } finally {
    if (!signal.aborted) checking.value = false;
  }
}

async function start() {
  const current = plan.value;
  if (!current || starting.value) return;
  const confirmed = await confirmAction(t('storage.dataRoot.confirmTitle'), t('storage.dataRoot.confirmMessage'),
    external.value.length ? [t('storage.dataRoot.externalStays'), ...external.value] : undefined);
  if (!confirmed || starting.value) return;
  starting.value = true;
  error.value = undefined;
  const signal = begin();
  try {
    await moveDataRoot(current.target, signal);
    if (!signal.aborted) {
      plan.value = undefined;
      target.value = '';
      props.onStarted?.();
    }
  } catch (cause) {
    if (!signal.aborted) error.value = displayError(cause);
  } finally {
    if (!signal.aborted) starting.value = false;
  }
}
</script>

<template>
  <section class="ap-storage-group ap-data-root">
    <h3>{{ t('storage.dataRoot.title') }}</h3>
    <p>{{ t('storage.dataRoot.current') }}: <code class="ap-storage-path">{{ source }}</code></p>
    <p>{{ t('storage.dataRoot.source') }}: <code>{{ storage.data_root.source }}</code></p>
    <p v-if="receipt" role="status">
      {{ t('storage.dataRoot.oldCopy') }}: <code class="ap-storage-path">{{ receipt.source }}</code>
      · {{ t('storage.dataRoot.oldCopySize', { size: formatBytes(receipt.copy_bytes) }) }}
      <br />{{ t('storage.dataRoot.oldCopyHelp') }}
    </p>
    <p v-if="!storage.capabilities.write" role="status">{{ t('storage.dataRoot.readOnly') }}</p>
    <div class="ap-storage-actions">
      <Button type="button" class="ap-native-button" variant="secondary" size="md" :disabled="!storage.capabilities.write || checking || starting"
        :aria-expanded="!!target || !!plan" @click="choose">{{ t('storage.dataRoot.move') }}</Button>
    </div>
    <p v-if="picked" role="status">{{ picked }}</p>
    <div v-if="target || picked" class="ap-storage-fields ap-data-root-form">
      <label>{{ t('storage.dataRoot.target') }}
        <Input v-model="target" class="ap-native-input" :aria-label="t('storage.dataRoot.target')" />
      </label>
      <div class="ap-storage-actions">
        <Button type="button" class="ap-native-button" variant="secondary" size="md" :disabled="checking || starting || !target.trim()"
          @click="check">{{ t(checking ? 'storage.dataRoot.checking' : 'storage.dataRoot.check') }}</Button>
        <Button type="button" class="ap-native-button" variant="primary" size="md" :disabled="!plan || starting"
          @click="start">{{ t(starting ? 'storage.dataRoot.starting' : 'storage.dataRoot.start') }}</Button>
      </div>
    </div>
    <div v-if="plan" class="ap-data-root-plan" role="status">
      <p>{{ t('storage.dataRoot.ready') }}</p>
      <dl>
        <div><dt>{{ t('storage.dataRoot.sourcePath') }}</dt><dd><code>{{ plan.source }}</code></dd></div>
        <div><dt>{{ t('storage.dataRoot.targetPath') }}</dt><dd><code>{{ plan.target }}</code></dd></div>
        <div><dt>{{ t('storage.dataRoot.copySize') }}</dt><dd>{{ formatBytes(plan.copy_bytes) }} · {{ t('storage.dataRoot.fileCount', { count: plan.files }) }}</dd></div>
        <div><dt>{{ t('storage.dataRoot.freeSpace') }}</dt><dd>{{ formatBytes(plan.free_bytes) }}</dd></div>
      </dl>
      <p>{{ t('storage.dataRoot.managedStays') }}</p>
      <p v-if="external.length">{{ t('storage.dataRoot.externalStays') }}</p>
      <ul v-if="external.length"><li v-for="path in external" :key="path"><code>{{ path }}</code></li></ul>
    </div>
  </section>
</template>
