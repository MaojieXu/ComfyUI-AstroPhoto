<script setup lang="ts">
import { ref, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { ApiError, isRecord, requestJson } from '../../api/client';
import LibraryError from './LibraryError.vue';
import { confirmAction } from '../../host/dialog';

const props = defineProps<{ collectionId: string; masterIds: string[]; newBinding?: boolean }>();
const emit = defineEmits<{ changed: []; busyChange: [busy: boolean] }>();
const { t } = useI18n();
const busy = ref(false);
const done = ref(false);
const error = shallowRef<unknown>();
async function retry() {
  if (busy.value) return;
  busy.value = true;
  emit('busyChange', true);
  error.value = undefined;
  const path = '/astrophoto/v1/catalog/subframe_collection/' + encodeURIComponent(props.collectionId) + '/bindings';
  const masterIds = props.masterIds;
  try {
    const preview = await requestJson(path, 'POST', { master_ids: masterIds, preview: true });
    if (!isRecord(preview) || typeof preview.confirmation_token !== 'string' || !Array.isArray(preview.items)) throw new ApiError('schema');
    const replacements = preview.items.filter(item => isRecord(item) && typeof item.previous_master_name === 'string')
      .map(item => item.previous_master_name as string);
    if (replacements.length && !await confirmAction(t('assetLibrary.replaceCalibrationTitle'),
      t('assetLibrary.replaceCalibrationMessage', { name: replacements.join(', ') }))) return;
    await requestJson(path, 'POST', { master_ids: masterIds, preview: false, confirmation_token: preview.confirmation_token });
    done.value = true;
    emit('changed');
  } catch (cause) {
    error.value = cause;
  } finally {
    busy.value = false;
    emit('busyChange', false);
  }
}
</script>

<template>
  <div v-if="!done || newBinding" role="status">
    <p v-if="!newBinding">{{ t('assetLibrary.bindingFailed') }}</p>
    <LibraryError v-if="error" :error="error" />
    <Button type="button" class="ap-native-button" variant="secondary" size="md" :disabled="busy || !masterIds.length" @click="retry">
      {{ t(newBinding ? 'assetLibrary.bindCalibration' : 'assetLibrary.retryBinding') }}
    </Button>
  </div>
</template>
