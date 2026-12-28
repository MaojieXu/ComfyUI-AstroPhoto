<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowReactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import RuntimeFeedback from '@/runtime/components/RuntimeFeedback.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import ResourceSortMenu from '@/shared/components/ResourceSortMenu.vue'
import { Button, Checkbox } from '@/shared/ui'
import type { AssetPage, AssetSort, AssetSummary, MediaType, Owner, Sync } from '../model/types'
import { assetService } from '../services/assetService'

const props = defineProps<{ owner: Owner; sync: Sync; single?: boolean; mediaTypes?: MediaType[] }>()
const emit = defineEmits<{ select: [assets: AssetSummary[]]; cancel: [] }>()
const { t, locale } = useI18n()
const zh = computed(() => locale.value === 'zh')
const selectedAssets = shallowReactive(new Map<number, AssetSummary>())
const query = ref('')
const sort = ref<AssetSort>('created')
const direction = ref<'asc' | 'desc'>('desc')
const cursors = ref<string[]>([])
const supported = computed(() => !!props.owner.availableStorageTarget('assets'))
const observer = props.sync.observe<AssetPage>('library', (target, signal) =>
  assetService(props.owner.client, target).list({
    q: query.value.trim(), limit: 50, after: cursors.value.at(-1), sort: sort.value, direction: direction.value,
    media_type: props.mediaTypes,
  }, signal), { capability: 'assets' })
const { state } = observer
const page = computed(() => state.value.phase === 'ready' ? state.value.data : undefined)
const hidden = computed(() => selectedAssets.size - (page.value?.items.filter(asset => selectedAssets.has(asset.id)).length ?? 0))
const media = { sequence: 'imageSequence', image: 'previewImage', video: 'previewVideo' }
let timer: ReturnType<typeof setTimeout> | undefined
function reset(delay = 0) {
  clearTimeout(timer)
  observer.setVisible(false)
  cursors.value = []
  if (delay) timer = setTimeout(() => observer.setVisible(true), delay)
  else observer.setVisible(true)
}
watch(query, () => reset(180))
watch([sort, direction], () => reset())
watch(() => props.owner.state.value.snapshot?.storage.instance_id, () => {
  selectedAssets.clear()
  reset()
}, { flush: 'sync' })
observer.setVisible(true)
onScopeDispose(() => { clearTimeout(timer); observer.dispose() })

function turn(next: boolean) {
  if (next && page.value?.next_cursor) cursors.value.push(page.value.next_cursor)
  else if (!next) cursors.value.pop()
  observer.refresh()
}
function updateAssetSelection(asset: AssetSummary, isSelected: boolean | 'indeterminate') {
  if (isSelected === 'indeterminate') return
  if (!isSelected) {
    selectedAssets.delete(asset.id)
    return
  }
  if (props.single) selectedAssets.clear()
  selectedAssets.set(asset.id, asset)
}
</script>

<template>
  <section class="picker flex min-h-0 flex-1 flex-col gap-2">
    <ResourceToolbar v-model:query="query" :placeholder="t('assetSearchShort')" :disabled="!supported">
      <template #sort>
        <ResourceSortMenu v-model:sort="sort" v-model:direction="direction" :fields="['created', 'captured', 'updated', 'name'] as const" :disabled="!supported" />
      </template>
    </ResourceToolbar>
    <RuntimeFeedback v-if="!supported || state.phase === 'failed'" :runtime="owner.state.value" :offline="owner.offline.value"
      :query="state" capability="assets" :actions="{ retry: observer.refresh, checkStatus: sync.checkIdentity }" />
    <p v-else-if="!page" role="status">{{ t('loadingAssets') }}</p>
    <p v-else-if="!page.items.length">{{ t('noAssets') }}</p>
    <div v-else :key="cursors.length" class="min-h-0 flex-1 overflow-auto">
      <label v-for="asset in page.items" :key="asset.id" class="flex cursor-pointer items-center gap-2 py-1">
        <Checkbox :model-value="selectedAssets.has(asset.id)" :aria-label="asset.name" @update:model-value="updateAssetSelection(asset, $event)" />
        <span class="min-w-0 truncate" :title="asset.name">{{ asset.name }}</span>
        <small class="ml-auto shrink-0 text-muted-foreground">{{ t(media[asset.media_type]) }} · #{{ asset.id }}</small>
      </label>
    </div>
    <div v-if="cursors.length || page?.next_cursor" class="flex items-center justify-between gap-2">
      <Button size="sm" variant="secondary" :disabled="!cursors.length || !supported" @click="turn(false)">{{ zh ? '上一页' : 'Previous' }}</Button>
      <span>{{ cursors.length + 1 }}</span>
      <Button size="sm" variant="secondary" :disabled="!page?.next_cursor" @click="turn(true)">{{ zh ? '下一页' : 'Next' }}</Button>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      <span class="mr-auto" role="status">{{ t('assetSelected', { count: selectedAssets.size }) }}
        <small v-if="hidden" class="block text-muted-foreground">{{ t('assetHidden', { count: hidden }) }}</small>
      </span>
      <Button size="sm" variant="muted-textonly" @click="emit('cancel')">{{ t('cancel') }}</Button>
      <Button size="sm" :disabled="!supported || !selectedAssets.size" @click="emit('select', [...selectedAssets.values()])">{{ zh ? '选择素材' : 'Select assets' }}</Button>
    </div>
  </section>
</template>

<style scoped>
.picker :deep(.ap-toolbar) { padding-inline: 0; }
</style>
