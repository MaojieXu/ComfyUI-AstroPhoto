<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Input } from '@/shared/ui'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import type { AssetSummary, Owner, Sync } from '../model/types'
import AssetPicker from './AssetPicker.vue'
import { assetService } from '../services/assetService'
import { assetSource, readAssetSource } from '../model/nodeSource'

const props = defineProps<{ owner: Owner; sync: Sync; matrixOnly?: boolean; folder: boolean; value: unknown; disabled: boolean }>()
const emit = defineEmits<{ select: [value: string] }>()
const { t } = useI18n()
const text = ref('')
const error = ref('')
watch([() => props.value, () => props.owner.state.value.snapshot?.storage.instance_id], ([sourceValue], _, cleanup) => {
  const raw = String(sourceValue ?? '')
  const source = readAssetSource(raw)
  const member = source?.fileId === undefined ? '' : ` · #${source.fileId}`
  error.value = ''
  text.value = source ? '#' + source.id + member : raw
  if (!raw.startsWith('asset:')) return
  if (!source) {
    error.value = t('nodeSourceUnavailable')
    return
  }
  const controller = new AbortController()
  cleanup(() => controller.abort())
  void (async () => {
    try {
      if (props.owner.state.value.phase !== 'ready') await props.owner.refresh()
      const target = props.owner.availableStorageTarget('assets')
      if (target && !controller.signal.aborted) {
        if (target.instanceId !== source.instanceId) throw new Error('SOURCE_UNAVAILABLE')
        const asset = await assetService(props.owner.client, target).detail(source.id, controller.signal)
        if (!controller.signal.aborted) text.value = asset.name + member
      }
    } catch {
      if (!controller.signal.aborted) error.value = t('nodeSourceUnavailable')
    }
  })()
}, { immediate: true })
const selecting = ref(false)
async function open() {
  if (props.disabled) return
  try {
    if (props.owner.state.value.phase !== 'ready') await props.owner.refresh()
    selecting.value = !props.disabled
  } catch { error.value = t('nodeSourceUnavailable') }
}
function select(assets: AssetSummary[]) {
  const asset = assets[0]
  const target = props.owner.availableStorageTarget('assets')
  if (asset && target && !props.disabled) {
    error.value = ''
    emit('select', assetSource(target.instanceId, asset.id))
  }
  selecting.value = false
}
</script>

<template>
  <div class="resource-stack">
    <div class="resource-actions source-line">
      <Input class="source-value" :model-value="text" :title="text" :aria-label="t(folder ? 'nodeFolderSource' : 'nodeFileSource')" readonly />
      <Button size="sm" :disabled="disabled" @click="open">{{ t('nodeChooseAsset') }}</Button>
    </div>
    <InlineFeedback v-if="error" severity="error" :message="error" />
    <ResourceDialog :open="selecting" :title="t('nodeChooseAsset')" @close="selecting = false">
      <AssetPicker :owner :sync single :media-types="folder ? ['sequence'] : ['image']" @select="select" @cancel="selecting = false" />
    </ResourceDialog>
  </div>
</template>

<style scoped>
.source-line { display: flex; flex-wrap: nowrap; }
.source-value { min-width: 0; flex: 1; }
</style>
