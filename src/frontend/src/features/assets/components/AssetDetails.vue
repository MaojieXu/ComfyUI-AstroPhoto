<script setup lang="ts">
import { computed, onScopeDispose, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import type { AssetDetail, AssetFile, FilePage, Owner, Sync } from '../model/types'
import { assetService } from '../services/assetService'
import { extraFields } from '../model/captureFields'
import { formatSize } from '@/shared/formatSize'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import AssetFileList from './AssetFileList.vue'
import AssetImagePreview from './AssetImagePreview.vue'

const props = defineProps<{ owner: Owner; sync: Sync; asset: AssetDetail; files?: FilePage; library: ReturnType<typeof useAssetLibrary> }>()
defineEmits<{ append: []; copy: [file: AssetFile]; deleted: [cleanupPending: boolean]; operationAccepted: [id: number]; navigate: [id: number] }>()
const { t, locale } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({
  useScope: 'local',
  messages: {
    en: {
      derived_result: 'Derived assets',
    },
    zh: {
      derived_result: '派生素材',
    },
  },
})
const library = props.library
const selected = computed(() => props.asset.id)
const groups = [
  { kind: 'references', relation: 'derived_result', observer: library.referencesObserver },
] as const
type RelationKind = typeof groups[number]['kind'] | 'provenance'
const usage = computed(() => groups.map(group => {
  const state = group.observer.state.value
  const page = state.phase === 'ready' && state.data.asset_id === selected.value ? state.data : undefined
  return { ...group, page, failed: state.phase === 'failed' }
}))
const currentProvenance = computed(() => library.provenance.value.phase === 'ready' && library.provenance.value.data.asset_id === selected.value
  ? library.provenance.value.data : undefined)
const pendingRelation = ref<RelationKind>()
const failedRelation = ref<RelationKind>()
let relatedAssetsController: AbortController | undefined
onScopeDispose(() => relatedAssetsController?.abort())
async function moreRelations(kind: RelationKind) {
  const target = props.owner.availableStorageTarget('asset_relations')
  const previous = library[kind].value
  if (pendingRelation.value || !target || previous.phase !== 'ready' || !previous.data.next_cursor) return
  const { asset_id, next_cursor } = previous.data
  const api = assetService(props.owner.client, target)
  const controller = new AbortController()
  relatedAssetsController = controller
  const valid = () => !controller.signal.aborted && library[kind].value === previous && props.owner.availableStorageTarget('asset_relations') === target
  pendingRelation.value = kind
  failedRelation.value = undefined
  try {
    const group = groups.find(group => group.kind === kind)
    const next = group ? await api.references(asset_id, group.relation, controller.signal, next_cursor)
      : await api.provenance(asset_id, controller.signal, next_cursor)
    if (!valid()) return
    if (next.next_cursor === next_cursor) throw new Error('Repeated relation cursor')
    if (group && 'counts' in next && 'counts' in previous.data) {
      if (previous.data.row_version !== next.row_version || previous.data.total !== next.total) { group.observer.refresh(); return }
      group.observer.accept({ ...next, items: [...previous.data.items, ...next.items] })
    } else if (!('counts' in next) && !('counts' in previous.data)) {
      library.provenanceObserver.accept({ ...next, items: [...previous.data.items, ...next.items] })
    }
  } catch {
    if (valid()) failedRelation.value = kind
  } finally {
    relatedAssetsController = undefined
    pendingRelation.value = undefined
  }
}

const basicAssetFields = computed(() => {
  const a = props.asset
  return [
    { label: t('mediaType'), value: t(a.media_type === 'sequence' ? 'imageSequence' : a.media_type === 'image' ? 'previewImage' : 'previewVideo') },
    { label: t('storageImportTarget'), value: a.storage_location_name },
    { label: t('readState'), value: a.read_state === 'unchecked' ? null : t('read_' + a.read_state) },
    { label: t('storageTab_compression'), value: a.media_type === 'video' || a.archived_frame_count === undefined ? null :
      !a.archived_frame_count ? t('storageFast') : a.archived_frame_count === a.file_count ? t('storageArchived')
        : t('storagePartArchived', { count: a.archived_frame_count, total: a.file_count }) },
    { label: t('frameType'), value: a.frame_type && t('frame_' + a.frame_type) },
    { label: t('assetRole'), value: t('role_' + a.role) },
    { label: t('calibrationState'), value: t(a.is_calibrated === null ? 'calibration_undeclared' : a.is_calibrated ? 'calibration_calibrated' : 'calibration_uncalibrated') },
  ]
})
const captureFields = computed(() => {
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
  <AssetImagePreview class="detail-placeholder" :owner :asset :file-id="library.selectedMatch.value?.file_id" />
  <SettingGroup :title="t('basicInfo')"><ResourceDetailFields :items="basicAssetFields" /></SettingGroup>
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
  <SettingGroup v-if="captureFields.length" :title="t('assetCapture')"><ResourceDetailFields :items="captureFields" /></SettingGroup>
  <SettingGroup v-if="devices.length" :title="t('equipmentSnapshot')"><ResourceDetailFields :items="devices" /></SettingGroup>
  <AssetFileList :asset :asset-file-page="files" :library :owner :sync @append="$emit('append')" @copy="$emit('copy', $event)"
    @deleted="$emit('deleted', $event)" @operation-accepted="$emit('operationAccepted', $event)" />
  <SettingGroup v-if="relations" :title="t('assetReferences')">
    <section v-for="group in usage" :key="group.kind" class="usage">
      <strong>{{ label(group.relation) }}<template v-if="group.page"> ({{ group.page.total }})</template></strong>
      <template v-if="group.page">
        <template v-for="relatedAsset in group.page.items" :key="relatedAsset.id">
          <button type="button" class="link" @click="$emit('navigate', relatedAsset.id)">
            <span>{{ relatedAsset.name }}</span><i class="icon-[lucide--chevron-right] size-4 shrink-0" />
          </button>
        </template>
        <Button v-if="group.page.next_cursor" size="sm" variant="secondary" :disabled="!!pendingRelation" @click="moreRelations(group.kind)">{{ t(failedRelation === group.kind ? 'retry' : 'loadMore') }}</Button>
      </template>
      <Button v-else-if="group.failed" variant="secondary" @click="group.observer.refresh()">{{ t('retry') }}</Button>
      <p v-else>{{ t('loadingAssets') }}</p>
    </section>
  </SettingGroup>
  <SettingGroup v-if="relations" :title="t('assetSources')">
    <template v-if="currentProvenance">
      <p v-if="!currentProvenance.total">{{ t(asset.origin === 'imported' ? 'assetDirectImport' : 'assetNoSource') }}</p>
      <template v-for="sourceRecord in currentProvenance.items" :key="sourceRecord.position">
        <p v-if="sourceRecord.source_deleted || !sourceRecord.source_asset_id">{{ sourceRecord.name }} · {{ t(sourceRecord.source_deleted ? 'sourceDeleted' : 'assetNoSource') }}</p>
        <button v-else type="button" class="link" @click="$emit('navigate', sourceRecord.source_asset_id)">
          <span>{{ sourceRecord.name }}</span><i class="icon-[lucide--chevron-right] size-4 shrink-0" />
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
.usage { display: grid; gap: .5rem; grid-template-columns: minmax(0, 1fr); }
.usage + .usage { margin-top: .75rem; }
.action-row { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; justify-content: space-between; overflow-wrap: anywhere; }
</style>
