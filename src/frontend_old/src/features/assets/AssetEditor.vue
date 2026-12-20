<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { ApiError } from '../../api/client';
import { readDocument, writeDocument, type Asset, type Attributes } from './api';
import { deleteAsset } from './deleteAsset';
import { confirmAction } from '../../host/dialog';
import { useMutation } from '../../shared/useMutation';
import { formatBytes } from '../storage/format';
import AssetAttributes from './AssetAttributes.vue';
import LibraryError from './LibraryError.vue';

const props = defineProps<{ asset: Asset }>();
const emit = defineEmits<{ changed: []; close: []; notice: [message: string, key: string] }>();
const { t } = useI18n();
const current = shallowRef(props.asset);
const attributes = ref<Attributes>({ ...props.asset?.attributes });
const changed = computed(() => JSON.stringify(attributes.value) !== JSON.stringify(current.value?.attributes ?? {}));
const { pending, run, error } = useMutation();
const saved = (message?: string, key?: string) => {
  emit('changed');
  if (message && key) emit('notice', message, key);
  emit('close');
};

function save() {
  void run(async signal => {
    if (!current.value) return;
    const result = await writeDocument('assets', { attributes: attributes.value }, signal, current.value);
    if (signal.aborted) return;
    if (result.warnings?.length) {
      emit('changed');
      emit('notice', t('assetLibrary.collectionWarning', { fields: [...new Set(result.warnings.flatMap(row => row.conflicts))]
        .map(field => t('assetLibrary.fields.' + field, field)).join(', ') }), 'collection-warning');
      emit('close');
    } else saved();
  });
}

function remove() {
  void run(async signal => {
    if (!current.value) return;
    const url = '/astrophoto/v1/library/assets/' + encodeURIComponent(current.value.id);
    const result = await deleteAsset(url, t, undefined, signal);
    if (result && !signal.aborted) saved(result.cleanupPending ? t('assetLibrary.deletionCleanupPending') : undefined,
      result.cleanupPending ? 'deletion-cleanup-pending' : undefined);
  });
}

async function discardDraft() {
  if (pending.value) return;
  if (!changed.value || await confirmAction(t('assetLibrary.discard'), t('assetLibrary.discardConfirm'))) emit('close');
}
function reload() {
  void run(async signal => {
    if (!current.value || !await confirmAction(t('actions.refresh'), t('assetLibrary.discardConfirm'))) return;
    const latest = await readDocument('assets', current.value.id, signal);
    if (signal.aborted) return;
    current.value = latest;
    attributes.value = { ...latest.attributes };
  });
}
defineExpose({ discardDraft });
</script>

<template>
  <section class="ap-assets-dialog-content ap-asset-settings">
    <section v-if="current" class="ap-asset-section">
      <h3>{{ t('assetLibrary.basicInformation') }}</h3>
      <dl class="ap-catalog-facts">
        <div><dt>{{ t('assetLibrary.fileSize') }}</dt><dd>{{ formatBytes(current.size_bytes) }}</dd></div>
        <div><dt>{{ t('assetLibrary.availability') }}</dt><dd>{{ t('assetLibrary.values.' + (current.available ? 'online' : 'offline')) }}</dd></div>
      </dl>
    </section>
    <form class="ap-assets-form" @submit.prevent="save">
      <AssetAttributes id="ap-edit-asset" v-model="attributes" :saving="pending" />
      <LibraryError v-if="error" :error="error" :retry="current && error instanceof ApiError && error.code === 'REVISION_CONFLICT' ? reload : undefined" />
      <div class="ap-assets-toolbar ap-asset-settings-actions">
        <Button type="button" variant="textonly" size="md" :disabled="pending" @click="discardDraft">{{ t('storage.cancel') }}</Button>
        <Button type="submit" variant="primary" size="md" :disabled="pending || !changed">{{ t('assetLibrary.save') }}</Button>
      </div>
    </form>
    <div v-if="current" class="ap-assets-toolbar">
      <Button type="button" variant="destructive-textonly" size="md" :disabled="pending" @click="remove()">{{ t('assetLibrary.deleteMaterial') }}</Button>
    </div>
  </section>
</template>
