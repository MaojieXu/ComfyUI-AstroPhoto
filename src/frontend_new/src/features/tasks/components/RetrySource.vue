<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import { ApiError } from '@/api/errors'
import { mediaService } from '@/api/media/mediaService'
import type { ImportPlan, MediaType } from '@/api/media/mediaTypes'
import { Button, Input, SingleSelect, Textarea } from '@/shared/ui'
import type { StorageTarget } from '../model/task'

const props = defineProps<{
  client: ApiClient
  target: StorageTarget
  units: number[]
  appendTarget?: { asset_id: number; expected_version: number }
  busy: boolean
}>()
const emit = defineEmits<{ retry: [source: { unit: number; previewId: string }] }>()
const { t } = useI18n()
const unit = ref(props.units[0])
const media: MediaType[] = ['image', 'sequence', 'video']
const mediaType = ref<MediaType>(props.appendTarget ? 'sequence' : 'image')
const name = ref('')
const paths = ref('')
const files = computed(() => paths.value.split(/\r?\n/).map(path => path.trim()).filter(Boolean))
const valid = computed(() => mediaType.value === 'sequence' ? files.value.length > 0 : files.value.length === 1)
const plan = shallowRef<ImportPlan>()
const failure = ref('')
const checking = ref(false)
const disabled = computed(() => props.busy || checking.value)
const ready = computed(() => plan.value?.state === 'ready' && plan.value.allowed && !plan.value.blockers.length
  && (props.appendTarget ? plan.value.append_to?.asset_id === props.appendTarget.asset_id
    && plan.value.append_to.expected_version === props.appendTarget.expected_version : plan.value.planned_asset_count === 1)
  && !plan.value.ignored_count && plan.value.input_file_count === files.value.length)
let controller: AbortController | undefined
const api = mediaService(props.client, props.target)

function discardPreview() {
  const id = plan.value?.preview_id
  plan.value = undefined
  if (id) void api.cancelPreview(id).catch(() => { /* A disconnected runtime expires the preview. */ })
}

watch(unit, () => {
  paths.value = ''
  name.value = ''
})
watch([unit, mediaType, name, paths], () => {
  discardPreview()
  failure.value = ''
}, { flush: 'sync' })
onUnmounted(() => {
  controller?.abort()
  discardPreview()
})

async function inspect() {
  if (disabled.value || !valid.value) return
  controller = new AbortController()
  const signal = controller.signal
  const previous = plan.value
  checking.value = true
  failure.value = ''
  if (previous?.state !== 'checking') discardPreview()
  try {
    const result = previous?.state === 'checking'
      ? await api.readPlan(previous.preview_id, undefined, signal)
      : await api.preview({
          media_type: mediaType.value, source: { kind: 'host_paths', paths: files.value }, order: 'explicit',
          ...(props.appendTarget ? { append_to: props.appendTarget } : {}),
          ...(name.value.trim() ? { name: name.value.trim() } : {}),
        }, signal)
    if (signal.aborted) {
      if (previous?.state !== 'checking') await api.cancelPreview(result.preview_id)
      return
    }
    if (result.media_type !== mediaType.value || (previous?.state === 'checking' && result.preview_id !== previous.preview_id))
      throw new TypeError('Unexpected retry preview')
    plan.value = result
  } catch (error) {
    if (!signal.aborted) failure.value = error instanceof ApiError ? error.code : t('assetRequestFailed')
  } finally {
    checking.value = false
  }
}

function retry() {
  if (disabled.value || !ready.value || !plan.value || unit.value === undefined) return
  const previewId = plan.value.preview_id
  // After dispatch, the operation can own this preview even if its response is lost.
  plan.value = undefined
  emit('retry', { unit: unit.value, previewId })
}
</script>

<template>
  <section class="retry-source">
    <p>{{ t('retrySourceHelp') }}</p>
    <label>{{ t('retryUnit') }}
      <SingleSelect :accessible-label="t('retryUnit')" :model-value="String(unit)" :disabled="disabled"
        :options="units.map(value => ({ value: String(value), name: '#' + value }))"
        @update:model-value="unit = units.find(value => String(value) === $event) ?? unit" />
    </label>
    <p v-if="appendTarget">{{ t('retryAppend', { id: appendTarget.asset_id }) }}</p>
    <label v-else>{{ t('mediaType') }}
      <SingleSelect :accessible-label="t('mediaType')" :model-value="mediaType" :disabled="disabled"
        :options="media.map(value => ({ value, name: t(value === 'image' ? 'singleImage' : value === 'sequence' ? 'imageSequence' : 'video') }))"
        @update:model-value="mediaType = media.find(value => value === $event) ?? mediaType" />
    </label>
    <label>{{ t('hostPaths') }}
      <Textarea v-model="paths" :disabled="disabled" rows="3" :placeholder="t('onePathPerLine')" />
    </label>
    <label v-if="!appendTarget">{{ t('assetName') }}
      <Input v-model="name" :disabled="disabled" />
    </label>
    <Button type="button" size="sm" variant="secondary" :disabled="disabled || !valid" @click="inspect">
      {{ t(plan?.state === 'checking' ? 'refreshCheck' : 'startCheck') }}
    </Button>
    <p v-if="failure" role="alert">{{ failure }}</p>
    <p v-else-if="checking || plan?.state === 'checking'" role="status">{{ t('assetImportChecking') }}</p>
    <template v-else-if="plan">
      <p role="status">{{ t('assetImportPlanCounts', { files: plan.input_file_count, assets: plan.planned_asset_count, ignored: plan.ignored_count }) }}</p>
      <p v-if="!ready" role="alert">{{ plan.blockers.join(', ') || t('assetRequestFailed') }}</p>
      <p v-if="plan.warnings.length">{{ plan.warnings.join(', ') }}</p>
      <p v-if="plan.items.length">{{ plan.items[0]?.asset_name }}</p>
      <Button v-if="ready" type="button" size="sm" :disabled="disabled" @click="retry">{{ t('retryFailedItems', { count: 1 }) }}</Button>
    </template>
  </section>
</template>

<style scoped>
.retry-source, label { display: grid; min-width: 0; gap: .375rem; }
.retry-source { gap: .75rem; }
</style>
