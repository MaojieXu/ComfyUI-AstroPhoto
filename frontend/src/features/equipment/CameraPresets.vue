<script setup lang="ts">
import { ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import CaptureFields from '../assets/CaptureFields.vue';
import LibraryError from '../assets/LibraryError.vue';
import { DetailAccordion } from '../library/components/DetailAccordion';
import { confirmAction } from '../library/components/useMutation';
import { captureKeys, createCameraPreset, deleteCameraPreset, listCameraPresets, type CameraPreset, type CaptureValues } from './presets';
import { equipmentDeletionImpact } from './api';
import { notifyHost } from '../../host/notify';

const props = defineProps<{ cameraId: string }>();
const { t } = useI18n();
const items = ref<CameraPreset[]>([]);
const draft = ref<Record<string, string | number>>({});
const adding = ref(false);
const busy = ref(false);
const duplicate = ref(false);
const error = shallowRef<unknown>();
const numeric = new Set(['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c']);
async function refresh() {
  busy.value = true; error.value = undefined;
  try { items.value = await listCameraPresets(props.cameraId); }
  catch (cause) { error.value = cause; }
  finally { busy.value = false; }
}
watch(() => props.cameraId, () => { void refresh(); }, { immediate: true });
async function create() {
  if (busy.value) return;
  const values: CaptureValues = {};
  for (const key of captureKeys) {
    const value = draft.value[key];
    if (value !== undefined && String(value).trim() !== '') values[key] = numeric.has(key) ? Number(value) : String(value).trim();
  }
  busy.value = true; error.value = undefined; duplicate.value = false;
  try {
    const result = await createCameraPreset(props.cameraId, values);
    duplicate.value = !result.created;
    notifyHost(result.created ? 'success' : 'info', t(result.created ? 'assetLibrary.presetSaved' : 'assetLibrary.presets.duplicate'));
    if (result.created) { adding.value = false; draft.value = {}; }
    items.value = await listCameraPresets(props.cameraId);
  } catch (cause) { error.value = cause; }
  finally { busy.value = false; }
}
async function remove(preset: CameraPreset) {
  if (busy.value) return;
  busy.value = true; error.value = undefined;
  try {
    const base = `/astrophoto/v1/equipment/${encodeURIComponent(props.cameraId)}/presets/${encodeURIComponent(preset.id)}`;
    const impact = await equipmentDeletionImpact(base);
    if (!await confirmAction(t('assetLibrary.presets.remove'), t('assetLibrary.presets.removeConfirm'), undefined, 'delete')) return;
    await deleteCameraPreset(props.cameraId, preset.id, impact.token); notifyHost('success', t('assetLibrary.presetRemoved')); items.value = await listCameraPresets(props.cameraId);
  }
  catch (cause) { error.value = cause; }
  finally { busy.value = false; }
}
</script>

<template>
  <DetailAccordion :title="t('assetLibrary.presets.title')" :count="String(items.length)">
  <section class="ap-camera-presets" :aria-busy="busy">
    <p v-if="!items.length && !busy">{{ t('assetLibrary.presets.empty') }}</p>
    <ul v-else>
      <li v-for="preset in items" :key="preset.id">
        <span>{{ captureKeys.filter(key => preset[key] != null).map(key => `${t('assetLibrary.catalogFields.' + key)}: ${preset[key]}`).join(' · ') }}</span>
        <Button type="button" variant="textonly" size="sm" :disabled="busy" @click="remove(preset)">{{ t('assetLibrary.presets.remove') }}</Button>
      </li>
    </ul>
    <template v-if="adding">
      <CaptureFields v-model="draft" />
      <p v-if="duplicate">{{ t('assetLibrary.presets.duplicate') }}</p>
      <Button type="button" variant="primary" size="md" :disabled="busy" @click="create">{{ t('equipment.save') }}</Button>
      <Button type="button" variant="textonly" size="md" :disabled="busy" @click="adding = false">{{ t('equipment.cancel') }}</Button>
    </template>
    <Button v-else type="button" variant="secondary" size="md" :disabled="busy" @click="adding = true">{{ t('assetLibrary.presets.add') }}</Button>
    <LibraryError v-if="error" :error="error" />
  </section>
  </DetailAccordion>
</template>
