<script setup lang="ts">
import { computed, useId, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { useResource } from '../../shared/useResource';
import { applyCapturePreset, captureKeys, listCameraPresets } from '../equipment/presets';

const props = defineProps<{ cameraId: string | null; values: Record<string, string | number> }>();
const emit = defineEmits<{ binningConfirmed: [] }>();
const { t } = useI18n();
const selectId = useId();
const { resource, refresh } = useResource(async signal => props.cameraId ? listCameraPresets(props.cameraId, signal) : []);
watch(() => props.cameraId, () => refresh(), { immediate: true });
const options = computed(() => [{ value: '', label: t('assetLibrary.presets.select') },
  ...(resource.value.state === 'ready' ? resource.value.data : []).map(preset => ({
    value: preset.id,
    label: captureKeys.filter(key => preset[key] !== null && preset[key] !== undefined)
      .map(key => `${t('assetLibrary.catalogFields.' + key)}: ${preset[key]}`).join(' · '),
  }))]);
function apply(id: string) {
  if (!id || resource.value.state !== 'ready') return;
  const preset = resource.value.data.find(item => item.id === id);
  if (preset) {
    applyCapturePreset(props.values, preset);
    if (preset.binning != null) emit('binningConfirmed');
  }
}
</script>

<template>
  <div v-if="cameraId" class="ap-assets-form ap-asset-fields">
    <label :for="selectId">{{ t('assetLibrary.presets.title') }}
      <ComfySingleSelect :id="selectId" :label="t('assetLibrary.presets.title')" value="" :options="options" @change="apply" />
    </label>
    <small v-if="resource.state === 'loading'">{{ t('states.loading') }}</small>
    <small v-else-if="resource.state === 'error'">{{ t('assetLibrary.presets.loadFailed') }}</small>
  </div>
</template>
