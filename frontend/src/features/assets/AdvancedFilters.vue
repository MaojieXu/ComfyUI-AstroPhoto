<script setup lang="ts">
import { ref, shallowRef, toRef } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Input from '@comfyorg/design-system/input/Input';
import Checkbox from '@comfyorg/design-system/checkbox/Checkbox';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { DetailAccordion } from '../../shared/DetailAccordion';
import { listProjects } from './projects/api';
import { fetchEquipmentList, type Device } from '../equipment/api';
import LibraryError from './LibraryError.vue';
import { advancedAssetIds } from './advancedQuery';

const emit = defineEmits<{ result: [ids: string[] | null, query: Record<string, string> | null] }>();
const props = defineProps<{ state: { project: string; camera: string; values: Record<string, string | number>; unknown: string[] } }>();
const { t } = useI18n();
const { resource: projects } = useResource(listProjects);
const { resource: cameras } = useResource(async signal => {
  const rows: Device[] = []; let after: string | undefined;
  do { const page = await fetchEquipmentList({ type: 'camera', after }, signal); rows.push(...page.items); after = page.next || undefined; } while (after);
  return rows;
});
const project = toRef(props.state, 'project'), camera = toRef(props.state, 'camera');
const fields = ['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c', 'binning', 'readout_mode'];
const numeric = new Set(['exposure_seconds', 'iso', 'gain', 'offset', 'temperature_c']);
const values = toRef(props.state, 'values'), unknown = toRef(props.state, 'unknown');
const busy = ref(false), error = shallowRef<unknown>();
let generation = 0;
async function apply() {
  const current = ++generation;
  busy.value = true; error.value = undefined;
  try {
    const query = new URLSearchParams();
    if (project.value) query.set('project_id', project.value);
    if (camera.value) query.set('camera_id', camera.value);
    for (const key of fields) {
      const value = String(values.value[key] ?? '').trim();
      if (value && !unknown.value.includes(key)) query.set(key, value);
    }
    if (unknown.value.length) query.set('unknown', unknown.value.join(','));
    if (!query.size) { emit('result', null, null); return; }
    const filters = Object.fromEntries(query.entries());
    const ids = await advancedAssetIds(filters);
    // A clear or another apply while the ranges were resolving owns the result now.
    if (current === generation) emit('result', ids, filters);
  } catch (cause) { if (current === generation) error.value = cause; } finally { if (current === generation) busy.value = false; }
}
function clear() { generation += 1; busy.value = false; project.value = ''; camera.value = ''; values.value = {}; unknown.value = []; error.value = undefined; emit('result', null, null); }
defineExpose({ clear });
</script>

<template>
  <DetailAccordion :title="t('assetLibrary.advancedFilters.title')">
    <div class="ap-assets-form">
      <ComfySingleSelect v-if="projects.state === 'ready'" id="ap-filter-project" :label="t('assetLibrary.advancedFilters.project')" :value="project" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...projects.data.map(item => ({ value: item.id, label: item.name }))]" @change="project = $event" />
      <LibraryError v-else-if="projects.state === 'error'" :error="projects.error" />
      <ComfySingleSelect v-if="cameras.state === 'ready'" id="ap-filter-camera" :label="t('assetLibrary.catalogFields.camera_id')" :value="camera" :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...cameras.data.map(item => ({ value: item.id, label: item.name }))]" @change="camera = $event" />
      <LibraryError v-else-if="cameras.state === 'error'" :error="cameras.error" />
      <div v-for="key in fields" :key="key">
        <label>{{ t('assetLibrary.catalogFields.' + key) }}<Input v-model="values[key]" class="ap-native-input" :disabled="unknown.includes(key)" :type="numeric.has(key) ? 'number' : 'text'" /></label>
        <label><Checkbox :model-value="unknown.includes(key)" @update:model-value="unknown = $event === true ? [...unknown, key] : unknown.filter(item => item !== key)" /> {{ t('assetLibrary.advancedFilters.unknown') }}</label>
      </div>
      <Button type="button" variant="primary" size="md" :disabled="busy" @click="apply">{{ t('assetLibrary.advancedFilters.apply') }}</Button>
      <Button type="button" variant="textonly" size="md" :disabled="busy" @click="clear">{{ t('assetLibrary.clearFilters') }}</Button>
      <LibraryError v-if="error" :error="error" />
    </div>
  </DetailAccordion>
</template>
