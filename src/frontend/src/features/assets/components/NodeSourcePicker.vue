<script setup lang="ts">
import { onScopeDispose, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Input } from '@/shared/ui'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import { isRecord } from '@/api/errors'
import type { AssetSummary, Owner, Sync } from '../model/types'
import AssetPicker from './AssetPicker.vue'
import { assetService } from '../services/assetService'
import { assetSource, readAssetSource } from '../model/nodeSource'

const props = defineProps<{ owner: Owner; sync: Sync; matrixOnly?: boolean; folder: boolean; value: unknown; disabled: boolean }>()
const emit = defineEmits<{ select: [value: string] }>()
const { t, locale } = useI18n()
const library = ref(props.matrixOnly || /^asset:/.test(String(props.value)))
const text = ref('')
const busy = ref(false)
const error = ref('')
let native: AbortController | undefined
watch([() => props.value, () => props.owner.state.value.snapshot?.storage.instance_id], ([value], _, cleanup) => {
  const raw = String(value ?? '')
  const source = readAssetSource(raw)
  const member = source?.fileId === undefined ? '' : ` · #${source.fileId}`
  error.value = ''
  text.value = source ? '#' + source.id + member : raw
  if (!raw.startsWith('asset:')) return
  library.value = true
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
onScopeDispose(() => native?.abort())

async function browse() {
  if (busy.value || props.disabled) return
  const request = native = new AbortController()
  busy.value = true
  error.value = ''
  try {
    if (props.owner.state.value.phase !== 'ready') await props.owner.refresh()
    const target = props.owner.availableStorageTarget('canvas_cache')
    if (!target) throw new Error('SOURCE_UNAVAILABLE')
    const response = await props.owner.client.json('/nodes/pick-source', { method: 'POST', target, signal: request.signal, timeoutMs: null,
      body: { language: locale.value === 'zh' ? 'zh' : 'en', kind: props.folder ? 'folder' : 'file' } })
    if (request.signal.aborted || props.disabled) return
    if (!isRecord(response)) throw new TypeError('Invalid picker response')
    if (response.status === 'selected' && typeof response.path === 'string') emit('select', response.path)
    else if (response.status !== 'cancelled') error.value = t('nodeSourceUnavailable')
  } catch {
    if (!request.signal.aborted) error.value = t('nodeSourceUnavailable')
  } finally {
    busy.value = false
    if (native === request) native = undefined
  }
}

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
    <div v-if="!matrixOnly" class="resource-actions">
      <Button size="sm" :variant="library ? 'secondary' : 'primary'" :disabled="disabled || busy" @click="library = false">{{ t('nodeLocalSource') }}</Button>
      <Button size="sm" :variant="library ? 'primary' : 'secondary'" :disabled="disabled || busy" @click="library = true">{{ t('assetLibrary') }}</Button>
    </div>
    <div class="resource-actions source-line">
      <Input class="source-value" :model-value="text" :title="text" :aria-label="t(folder ? 'nodeFolderSource' : 'nodeFileSource')" readonly />
      <Button v-if="library" size="sm" :disabled="disabled" @click="open">{{ t('nodeChooseAsset') }}</Button>
      <Button v-else size="sm" :disabled="disabled || busy" @click="browse">{{ t(folder ? 'nodeBrowseFolder' : 'nodeBrowseFile') }}</Button>
    </div>
    <small v-if="error" role="alert">{{ error }}</small>
    <ResourceDialog :open="selecting" :title="t('nodeChooseAsset')" @close="selecting = false">
      <AssetPicker :owner :sync single :media-types="matrixOnly ? ['image'] : folder ? ['sequence'] : ['image', 'video']" @select="select" @cancel="selecting = false" />
    </ResourceDialog>
  </div>
</template>

<style scoped>
.source-line { display: flex; flex-wrap: nowrap; }
.source-value { min-width: 0; flex: 1; }
</style>
