<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import type { AssetDetail, AssetFile, FilePage, Owner, Sync } from '../model/types'
import { assetService } from '../services/assetService'
import { extraFields } from '../model/captureFields'
import { formatSize } from '../model/formatSize'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import AssetFileList from './AssetFileList.vue'
import MediaPreviewPlaceholder from './MediaPreviewPlaceholder.vue'

const props = defineProps<{ owner: Owner; sync: Sync; asset: AssetDetail; files?: FilePage; library: ReturnType<typeof useAssetLibrary> }>()
defineEmits<{ append: []; copy: [file: AssetFile]; deleted: [cleanupPending: boolean]; operationAccepted: [id: number]; navigate: [id: number] }>()
const { t, locale } = useI18n()
const library = props.library
const selected = computed(() => props.asset.id)
const currentReferences = computed(() => library.references.value.phase === 'ready' && library.references.value.data.asset_id === selected.value
  ? library.references.value.data : undefined)
const currentProvenance = computed(() => library.provenance.value.phase === 'ready' && library.provenance.value.data.asset_id === selected.value
  ? library.provenance.value.data : undefined)
const pendingRelation = ref<'references' | 'provenance'>()
const failedRelation = ref<'references' | 'provenance'>()
async function moreRelations(kind: 'references' | 'provenance') {
  const target = props.owner.availableStorageTarget('asset_relations')
  const previous = library[kind].value
  if (pendingRelation.value || !target || previous.phase !== 'ready' || !previous.data.next_cursor) return
  const { asset_id, next_cursor } = previous.data
  const api = assetService(props.owner.client, target)
  pendingRelation.value = kind
  failedRelation.value = undefined
  try {
    const next = await api[kind](asset_id, undefined, next_cursor)
    if (library[kind].value !== previous || props.owner.availableStorageTarget('asset_relations') !== target) return
    if (next.next_cursor === next_cursor) throw new Error('Repeated relation cursor')
    if ('counts' in next && 'counts' in previous.data) {
      if (previous.data.row_version !== next.row_version) { library.referencesObserver.refresh(); return }
      library.referencesObserver.accept({ ...next, items: [...previous.data.items, ...next.items] })
    } else if (!('counts' in next) && !('counts' in previous.data)) {
      library.provenanceObserver.accept({ ...next, items: [...previous.data.items, ...next.items] })
    }
  } catch {
    if (library[kind].value === previous) failedRelation.value = kind
  } finally {
    pendingRelation.value = undefined
  }
}

const basic = computed(() => {
  const a = props.asset
  return [
    { label: t('mediaType'), value: t(a.media_type === 'sequence' ? 'imageSequence' : a.media_type === 'image' ? 'previewImage' : 'previewVideo') },
    { label: t('frameType'), value: a.frame_type && t('frame_' + a.frame_type) },
    { label: t('assetRole'), value: t('role_' + a.role) },
    { label: t('calibrationState'), value: t(a.is_calibrated === null ? 'calibration_undeclared' : a.is_calibrated ? 'calibration_calibrated' : 'calibration_uncalibrated') },
  ]
})
const capture = computed(() => {
  const a = props.asset
  return [
    { label: t('target'), value: a.target },
    { label: t('capturedAt'), value: a.captured_at && new Date(a.captured_at).toLocaleString(locale.value) },
    { label: t('exposure'), value: a.exposure_s },
    ...extraFields.map(([key, label]) => ({ label: t(label), value: a.capture_fields[key] })),
  ].filter(item => item.value != null && item.value !== '')
})
const devices = computed(() => {
  const snapshot = props.asset.equipment_snapshot
  if (snapshot) return [
    { label: t('equipmentSetup'), value: snapshot.setup?.name },
    ...snapshot.members.map(member => ({ label: t(member.equipment_type), value: member.name })),
  ].filter(item => item.value)
  return [{ label: t('camera'), value: props.asset.camera_name }, { label: t('filter'), value: props.asset.filter_name }].filter(item => item.value)
})
const relations = computed(() => !!props.owner.availableStorageTarget('asset_relations'))
</script>

<template>
  <MediaPreviewPlaceholder class="detail-placeholder" :media-type="asset.media_type" />
  <SettingGroup :title="t('basicInfo')"><ResourceDetailFields :items="basic" /></SettingGroup>
  <SettingGroup v-if="asset.media_type === 'sequence'" :title="t('assetSequenceInfo')">
    <ResourceDetailFields :items="[
      { label: t('assetFrameCount'), value: asset.file_count },
      { label: t('frameIncluded'), value: asset.file_count - asset.excluded_count },
      { label: t('excluded'), value: asset.excluded_count },
      { label: t('assetLibrarySize'), value: formatSize(asset.size_bytes) },
      { label: t('assetExposureTotal'), value: asset.total_exposure_s == null ? null : asset.total_exposure_s + ' s' },
      { label: t('assetExposureUsed'), value: asset.unexcluded_exposure_s == null ? null : asset.unexcluded_exposure_s + ' s' },
    ]" />
  </SettingGroup>
  <SettingGroup v-if="capture.length" :title="t('assetCapture')"><ResourceDetailFields :items="capture" /></SettingGroup>
  <SettingGroup v-if="devices.length" :title="t('equipmentSnapshot')"><ResourceDetailFields :items="devices" /></SettingGroup>
  <AssetFileList :asset :page="files" :library :owner :sync @append="$emit('append')" @copy="$emit('copy', $event)"
    @deleted="$emit('deleted', $event)" @operation-accepted="$emit('operationAccepted', $event)" />
  <SettingGroup v-if="relations" :title="t('assetReferences')">
    <template v-if="currentReferences">
      <p v-if="!currentReferences.total">{{ t('noUsage') }}</p>
      <button v-for="item in currentReferences.items" :key="item.relation + item.id" type="button" class="link" @click="$emit('navigate', item.id)">
        <span>{{ item.name }}</span><i class="icon-[lucide--chevron-right] size-4 shrink-0" />
      </button>
      <Button v-if="currentReferences.next_cursor" size="sm" variant="secondary" :disabled="!!pendingRelation" @click="moreRelations('references')">{{ t(failedRelation === 'references' ? 'retry' : 'loadMore') }}</Button>
    </template>
    <Button v-else-if="library.references.value.phase === 'failed'" variant="secondary" @click="library.referencesObserver.refresh()">{{ t('retry') }}</Button>
    <p v-else>{{ t('loadingAssets') }}</p>
  </SettingGroup>
  <SettingGroup v-if="relations" :title="t('assetSources')">
    <template v-if="currentProvenance">
      <p v-if="!currentProvenance.total">{{ t(asset.origin === 'imported' ? 'assetDirectImport' : 'assetNoSource') }}</p>
      <template v-for="item in currentProvenance.items" :key="item.position">
        <p v-if="item.source_deleted || !item.source_asset_id">{{ item.name }} · {{ t(item.source_deleted ? 'sourceDeleted' : 'assetNoSource') }}</p>
        <button v-else type="button" class="link" @click="$emit('navigate', item.source_asset_id)">
          <span>{{ item.name }}</span><i class="icon-[lucide--chevron-right] size-4 shrink-0" />
        </button>
      </template>
      <Button v-if="currentProvenance.next_cursor" size="sm" variant="secondary" :disabled="!!pendingRelation" @click="moreRelations('provenance')">{{ t(failedRelation === 'provenance' ? 'retry' : 'loadMore') }}</Button>
    </template>
    <Button v-else-if="library.provenance.value.phase === 'failed'" variant="secondary" @click="library.provenanceObserver.refresh()">{{ t('retry') }}</Button>
    <p v-else>{{ t('loadingAssets') }}</p>
  </SettingGroup>
  <SettingGroup v-if="asset.notes" :title="t('assetNotes')"><p class="notes">{{ asset.notes }}</p></SettingGroup>
</template>

<style scoped>
.detail-placeholder { max-height: 180px; margin: 0 auto 1rem; }
.detail-placeholder :deep(i) { width: 32px; height: 32px; }
.link { display: flex; align-items: center; justify-content: space-between; gap: .5rem; width: 100%; min-height: 2rem; padding: .375rem; border-radius: .5rem; text-align: start; cursor: pointer; }
.link:hover, .link:focus-visible { background: var(--secondary); }
.link span, p { overflow-wrap: anywhere; }
p { margin: 0; color: var(--muted-foreground); }
.notes { white-space: pre-wrap; color: var(--foreground); }
</style>
