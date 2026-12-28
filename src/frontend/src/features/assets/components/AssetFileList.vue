<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { useI18n } from 'vue-i18n'
import { computed } from 'vue'
import RequestReference from '@/runtime/components/RequestReference.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button } from '@/shared/ui'
import type { AssetDetail, AssetFile, FilePage, Owner, Sync } from '../model/types'
import { formatSize } from '@/shared/formatSize'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import AssetFrameActions from './AssetFrameActions.vue'

const props = defineProps<{
  asset: AssetDetail; assetFilePage?: FilePage; owner: Owner; sync: Sync; library: ReturnType<typeof useAssetLibrary>
}>()
defineEmits<{ append: []; deleted: [cleanupPending: boolean]; copy: [file: AssetFile]; operationAccepted: [id: number] }>()
const { t } = useI18n()
const isSequence = computed(() => props.asset.media_type === 'sequence')
const filesFailure = computed(() => props.library.files.value.phase === 'failed' ? props.library.files.value.error : undefined)
const single = computed(() => !isSequence.value ? props.assetFilePage?.items[0] : undefined)
const fields = computed(() => {
  const file = single.value
  const mediaProperties = file?.media_properties
  return [
    { label: t('assetFilename'), value: file?.name },
    { label: t('frameFormat'), value: file?.file_format.toUpperCase() },
    { label: t('frameResolution'), value: mediaProperties?.width && mediaProperties.height ? mediaProperties.width + ' × ' + mediaProperties.height : null },
    { label: t('frameDepth'), value: mediaProperties?.bit_depth ? mediaProperties.bit_depth + ' bit' : null },
    { label: t('frameSize'), value: file && formatSize(file.size_bytes) },
    { label: t('readState'), value: file && t('read_' + file.read_state) },
  ]
})
</script>

<template>
  <SettingGroup :title="t(isSequence ? 'assetSequenceFiles' : asset.media_type === 'video' ? 'assetVideoInfo' : 'assetFileInfo')">
    <template v-if="isSequence" #actions>
      <Button size="md" variant="secondary" icon="icon-[lucide--plus]" :disabled="!owner.availableStorageTarget('asset_append') || !owner.availableStorageTarget('tasks')" @click="$emit('append')">{{ t('appendFrames') }}</Button>
    </template>
    <InlineFeedback v-if="filesFailure" severity="error" :message="t('assetFileFailure')">
      <Button variant="secondary" size="sm" @click="library.retryFiles()">{{ t('retry') }}</Button>
      <RequestReference :error="filesFailure" />
    </InlineFeedback>
    <p v-else-if="!assetFilePage" role="status">{{ t('loadingAssets') }}</p>
    <ResourceDetailFields v-else-if="single" :items="fields" />
    <template v-else-if="isSequence">
      <p v-if="library.matchMissing.value" role="alert">{{ t('assetMatchMissing') }}</p>
      <Button v-if="library.matchMissing.value || library.matchedFileId.value" size="sm" variant="secondary" @click="library.showAllFiles">{{ t('assetShowAllFiles') }}</Button>
      <ul>
        <li v-for="(file, index) in assetFilePage.items" :key="file.file_id" :class="{ matched: file.file_id === library.matchedFileId.value }">
          <div class="file">
            <strong v-if="file.file_id === library.matchedFileId.value">{{ t('assetFrameHit') }} · </strong>
            <span v-if="!library.matchedFileId.value && !library.matchMissing.value">{{ index + 1 }} · </span>{{ file.name }}
            <small>{{ file.file_format.toUpperCase() }} · {{ formatSize(file.size_bytes) }} · {{ t('read_' + file.read_state) }}<template v-if="file.excluded"> · {{ t('excluded') }}</template></small>
          </div>
          <AssetFrameActions :asset :file :owner :sync :is-frame-update-pending="library.saving.value || library.frameBusyId.value !== undefined"
            @exclude="library.setExcluded(file.file_id, !file.excluded)" @copy="$emit('copy', file)"
            @deleted="$emit('deleted', $event)" @operation-accepted="$emit('operationAccepted', $event)" />
        </li>
      </ul>
      <Button v-if="library.filePageError.value" size="sm" variant="secondary" @click="library.retryFilePage">{{ t('retry') }}</Button>
      <Button v-else-if="assetFilePage.next_cursor" :disabled="library.filePageBusy.value" size="sm" variant="secondary" @click="library.loadFilePage(assetFilePage.next_cursor)">{{ t('loadMore') }}</Button>
    </template>
    <p v-else>{{ t('assetMissingFile') }}</p>
  </SettingGroup>
</template>

<style scoped>
ul { list-style: none; padding: 0; margin: 0; }
li { display: flex; align-items: center; gap: .5rem; flex-wrap: wrap; padding: .5rem 0; }
.file { flex: 1; min-width: 0; overflow-wrap: anywhere; }
small { display: block; color: var(--muted-foreground); }
.matched { background: var(--secondary); border-radius: .5rem; padding-inline: .5rem; }
summary { cursor: pointer; color: var(--muted-foreground); }
</style>
