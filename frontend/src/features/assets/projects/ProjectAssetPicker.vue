<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import Checkbox from '@comfyorg/design-system/checkbox/Checkbox';
import { useResource } from '../../../shared/useResource';
import { SearchField } from '../../../shared/SearchField';
import { fetchStorage } from '../../../api/storage';
import { listCatalogAssets } from '../api';
import { facetGroups, matchesFacet, validFacetRecord, type FacetFilters, type FacetRecord } from '../assetFacets';
import AssetFilterPopover from '../AssetFilterPopover.vue';
import LibraryError from '../LibraryError.vue';

const props = defineProps<{
  projectName: string;
  parentId: string | null;
  parentPath: string;
  alreadyAdded: Set<string>;
  busy: boolean;
  refreshToken: number;
}>();
const emit = defineEmits<{ add: [rows: { id: string; asset_type: string }[]]; close: [] }>();
const { t } = useI18n();
const query = ref('');
const text = ref('');
const filters = ref<FacetFilters>({});
const checked = ref<string[]>([]);
const { resource: choices, refresh: refreshChoices } = useResource(
  (signal: AbortSignal) => listCatalogAssets<FacetRecord>(signal, validFacetRecord),
);
const { resource: storage } = useResource(fetchStorage);
watch(() => props.refreshToken, () => refreshChoices());
// Another client can delete a selected asset; only offer what the loaded list still contains.
watch(choices, resource => {
  if (resource.state !== 'ready') return;
  const available = new Set(resource.data.map(row => row.id));
  const kept = checked.value.filter(id => available.has(id));
  if (kept.length !== checked.value.length) checked.value = kept;
});
const rows = computed(() => choices.value.state === 'ready' ? choices.value.data : []);
const workspaces = computed(() => storage.value.state === 'ready' ? storage.value.data.workspaces : []);
const groups = computed(() => facetGroups(rows.value, query.value, filters.value, t, workspaces.value));
const results = computed(() => rows.value.filter(row => matchesFacet(row, query.value, filters.value, t, workspaces.value))
  .sort((a, b) => a.name.localeCompare(b.name)));
function changeFilter(key: string, value: string) {
  const current = filters.value[key] || [];
  filters.value = { ...filters.value, [key]: current.includes(value) ? current.filter(item => item !== value) : [...current, value] };
}
function toggle(id: string, selected: boolean | 'indeterminate') {
  checked.value = selected === true ? [...checked.value, id] : checked.value.filter(value => value !== id);
}
function add() {
  emit('add', checked.value.flatMap(id => {
    const row = rows.value.find(item => item.id === id);
    return row ? [{ id: row.id, asset_type: row.asset_type }] : [];
  }));
}</script>

<template>
  <div class="ap-project-picker">
    <div class="ap-project-picker-head">
      <strong>{{ t('assetLibrary.addExistingAssets') }}</strong>
      <Button type="button" class="ap-native-button" variant="muted-textonly" size="icon"
        icon="icon-[lucide--x]" :aria-label="t('storage.cancel')" @click="emit('close')" />
    </div>
    <p class="ap-project-picker-target">{{ t('assetLibrary.projectPickerDestination') }}: {{ projectName }}{{ parentPath === '/' ? ' /' : parentPath.replaceAll('/', ' / ') }}</p>
    <div class="ap-assets-search-row ap-project-picker-search">
      <SearchField :label="t('assetLibrary.searchAssets')" :clear-label="t('browse.clear')" :value="text"
        @value-change="text = $event" @search="query = $event" />
      <AssetFilterPopover :filters="filters" :groups="groups" :pending="choices.state === 'loading'"
        :error="choices.state === 'error' ? choices.error : undefined"
        @open="value => { if (value && choices.state === 'error') refreshChoices(); }"
        @change="changeFilter" @clear="filters = {}" />
    </div>
    <LibraryError v-if="choices.state === 'error'" :error="choices.error" :retry="refreshChoices" />
    <p v-if="choices.state === 'loading'" role="status">{{ t('states.loading') }}</p>
    <p v-else-if="choices.state === 'ready' && !results.length" class="ap-project-empty">{{ t('assetLibrary.noMatches') }}</p>
    <div class="ap-project-choices">
      <label v-for="row in results" :key="row.id" :title="row.name">
        <Checkbox class="ap-native-button" :model-value="checked.includes(row.id)"
          :disabled="alreadyAdded.has(row.id) || (checked.length >= 100 && !checked.includes(row.id))"
          @update:model-value="toggle(row.id, $event)" />
        <span>{{ row.name }}</span>
        <small>{{ t('assetLibrary.importTypes.' + row.asset_type) }}</small>
        <small v-if="alreadyAdded.has(row.id)">{{ t('assetLibrary.projectUi.added') }}</small>
      </label>
    </div>
    <p v-if="checked.length >= 100" class="ap-project-picker-target">{{ t('assetLibrary.projectPickerLimit') }}</p>
    <div class="ap-project-actions">
      <Button type="button" class="ap-native-button" variant="textonly" size="md" @click="emit('close')">{{ t('storage.cancel') }}</Button>
      <Button type="button" class="ap-native-button" variant="primary" size="md"
        :disabled="busy || choices.state !== 'ready' || !checked.length" @click="add">
        {{ t('assetLibrary.projectUi.addSelected', { count: checked.length }) }}
      </Button>
    </div>
  </div>
</template>

<style scoped>
.ap-project-picker { display:grid; gap:7px; max-width:310px; margin-top:8px; padding:8px; border:1px solid var(--border); border-radius:6px; }
.ap-project-picker-head { display:flex; align-items:center; justify-content:space-between; gap:6px; }
.ap-project-picker-target { margin:0; color:var(--muted-foreground); font-size:12px; overflow-wrap:anywhere; }
.ap-project-picker-search { position:static; padding:0; margin:0; }
.ap-project-picker-search .ap-search-field { flex:1; min-width:0; }
.ap-project-choices { max-height:180px; overflow:auto; }
.ap-project-choices label { display:flex; align-items:center; gap:6px; min-height:28px; }
.ap-project-choices label > span { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; flex:1; }
.ap-project-choices small, .ap-project-empty { color:var(--muted-foreground); }
.ap-project-actions { display:flex; justify-content:flex-end; gap:6px; align-items:center; }
</style>
