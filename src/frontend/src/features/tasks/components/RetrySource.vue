<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { computed, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import { mediaReason, operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { createMediaService } from '@/api/media/mediaService'
import type { ImportInput, ImportPlanResponse, MediaType } from '@/api/media/mediaTypes'
import { Button, SingleSelect, Textarea } from '@/shared/ui'
import type { StorageTarget } from '../model/task'

const props = defineProps<{
  apiClient: ApiClient
  target: StorageTarget
  operationId: number
  units: number[]
  appendTarget?: ImportInput['append_to']
  busy: boolean
}>()
const emit = defineEmits<{ retry: [replacementPlan: { unit: number; previewId: string }] }>()
const { t, te } = useI18n()
const formatMediaReason = (code: string) => t(mediaReason(code, te))
const unit = ref(props.units[0])
const mediaTypes: MediaType[] = ['image', 'sequence', 'video']
const mediaType = ref<MediaType>(props.appendTarget ? 'sequence' : 'image')
const paths = ref('')
const files = computed(() => paths.value.split(/\r?\n/).map(path => path.trim()).filter(Boolean))
const valid = computed(() => mediaType.value === 'sequence' ? files.value.length > 0 : files.value.length === 1)
const plan = shallowRef<ImportPlanResponse>()
const previewError = shallowRef<unknown>()
const checking = ref(false)
const disabled = computed(() => props.busy || checking.value)
const ready = computed(() => plan.value?.state !== 'checking' && plan.value?.allowed
  && (props.appendTarget ? plan.value.append_to?.asset_id === props.appendTarget.asset_id
    && plan.value.append_to.expected_version === props.appendTarget.expected_version : !plan.value.append_to))
let previewController: AbortController | undefined
const api = createMediaService(props.apiClient, props.target)

function discardPreview() {
  const id = plan.value?.preview_id
  plan.value = undefined
  if (id) void api.cancelPreview(id).catch(() => { /* A disconnected runtime expires the preview. */ })
}

watch(unit, () => {
  paths.value = ''
})
watch([unit, mediaType, paths], () => {
  discardPreview()
  previewError.value = undefined
}, { flush: 'sync' })
onUnmounted(() => {
  previewController?.abort()
  discardPreview()
})

async function inspect() {
  if (disabled.value || !valid.value || unit.value === undefined) return
  previewController = new AbortController()
  const signal = previewController.signal
  const previous = plan.value
  checking.value = true
  previewError.value = undefined
  if (previous?.state !== 'checking') discardPreview()
  try {
    const previewPlan = previous?.state === 'checking'
      ? await api.readPlan(previous.preview_id, undefined, signal)
      : await api.preview({
          retry_for: { operation_id: props.operationId, unit_index: unit.value },
          media_type: mediaType.value, source: { kind: 'host_paths', paths: files.value }, order: 'explicit',
          ...(props.appendTarget ? { append_to: props.appendTarget } : {}),
        }, signal)
    if (signal.aborted) {
      if (previous?.state !== 'checking') await api.cancelPreview(previewPlan.preview_id)
      return
    }
    if (previewPlan.media_type !== mediaType.value || (previous?.state === 'checking' && previewPlan.preview_id !== previous.preview_id))
      throw new TypeError('Unexpected retry preview')
    plan.value = previewPlan
  } catch (error) {
    if (!signal.aborted) previewError.value = error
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
        :options="mediaTypes.map(value => ({ value, name: t(value === 'image' ? 'singleImage' : value === 'sequence' ? 'imageSequence' : 'video') }))"
        @update:model-value="mediaType = mediaTypes.find(value => value === $event) ?? mediaType" />
    </label>
    <label>{{ t('hostPaths') }}
      <Textarea v-model="paths" :disabled="disabled" rows="3" :placeholder="t('onePathPerLine')" />
    </label>
    <Button type="button" size="sm" variant="secondary" :disabled="disabled || !valid" @click="inspect">
      {{ t(plan?.state === 'checking' ? 'refreshCheck' : 'startCheck') }}
    </Button>
    <InlineFeedback v-if="previewError" severity="error" :message="t(operationMessage(previewError))"><RequestReference :error="previewError" /></InlineFeedback>
    <p v-else-if="checking || plan?.state === 'checking'" role="status">{{ t('assetImportChecking') }}</p>
    <template v-else-if="plan">
      <p role="status">{{ t('assetImportPlanCounts', { files: plan.input_file_count, assets: plan.planned_asset_count, ignored: plan.ignored_count }) }}</p>
      <p v-if="!ready" role="alert">{{ plan.blockers.map(formatMediaReason).join(', ') || t('mediaReviewNeeded') }}</p>
      <p v-if="plan.warnings.length">{{ plan.warnings.map(formatMediaReason).join(', ') }}</p>
      <p v-if="mediaType !== 'video'">{{ t('imageSelectionHelp') }}</p>
      <ul>
        <li v-for="replacementFile in plan.items" :key="replacementFile.source_index">
          {{ replacementFile.name }} → {{ replacementFile.asset_name }} {{ [...replacementFile.blockers, ...replacementFile.warnings].map(formatMediaReason).join(', ') }}
        </li>
      </ul>
      <template v-if="ready">
        <p>{{ t('retryReplacement', { id: operationId, unit, paths: files.join(', ') }) }}</p>
        <Button type="button" size="sm" :disabled="disabled" @click="retry">{{ t('confirmReplacement') }}</Button>
      </template>
    </template>
  </section>
</template>

<style scoped>
.retry-source, label { display: grid; min-width: 0; gap: .375rem; }
.retry-source { gap: .75rem; }
.retry-source p, .retry-source li { overflow-wrap: anywhere; }
</style>
