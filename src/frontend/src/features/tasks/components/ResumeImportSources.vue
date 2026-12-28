<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { onUnmounted, ref, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import { createMediaService } from '@/api/media/mediaService'
import type { ImportPlanResponse, MediaType } from '@/api/media/mediaTypes'
import { operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button } from '@/shared/ui'
import type { StorageTarget } from '../model/task'

const props = defineProps<{ apiClient: ApiClient; target: StorageTarget; mediaType: MediaType; busy: boolean }>()
const emit = defineEmits<{ resume: [previewId: string]; close: [] }>()
const { t, locale } = useI18n()
const importService = createMediaService(props.apiClient, props.target)
const selectionController = new AbortController()
const selectedPlan = shallowRef<ImportPlanResponse>()
const selectionError = shallowRef<unknown>()
const isSelecting = ref(false)
let isPreviewTransferred = false

onUnmounted(() => {
  selectionController.abort()
  if (selectedPlan.value && !isPreviewTransferred)
    void importService.cancelPreview(selectedPlan.value.preview_id).catch(() => {})
})

async function addImportSources(sourceKind: 'files' | 'folder') {
  if (isSelecting.value || props.busy) return
  isSelecting.value = true
  selectionError.value = undefined
  const previousPlan = selectedPlan.value
  try {
    const pickerResponse = await importService.pickImportSources(
      sourceKind, props.mediaType, locale.value.startsWith('zh') ? 'zh' : 'en',
      selectionController.signal, undefined, previousPlan?.preview_id,
    )
    if (pickerResponse.status === 'cancelled') return
    if (pickerResponse.status !== 'selected') throw new Error('Source selection unavailable')
    selectedPlan.value = pickerResponse.plan
    if (previousPlan) void importService.cancelPreview(previousPlan.preview_id).catch(() => {})
  } catch (selectionFailure) {
    if (!selectionController.signal.aborted) selectionError.value = selectionFailure
  } finally {
    isSelecting.value = false
  }
}

function submitImportSources() {
  if (!selectedPlan.value?.allowed || isSelecting.value || props.busy) return
  isPreviewTransferred = true
  emit('resume', selectedPlan.value.preview_id)
}
</script>

<template>
  <section class="resume-sources">
    <p>{{ t('storageReselectHelp') }}</p>
    <div class="actions">
      <Button size="sm" variant="secondary" :disabled="busy || isSelecting" @click="addImportSources('files')">{{ t('importAddFiles') }}</Button>
      <Button size="sm" variant="secondary" :disabled="busy || isSelecting" @click="addImportSources('folder')">{{ t('importAddFolder') }}</Button>
    </div>
    <p v-if="selectedPlan" role="status">{{ t('sourceFileCount', { count: selectedPlan.input_file_count - selectedPlan.ignored_count }) }}</p>
    <p v-if="selectedPlan && !selectedPlan.allowed" role="alert">{{ t('mediaReviewNeeded') }}</p>
    <InlineFeedback v-if="selectionError" severity="error" :message="t(operationMessage(selectionError))"><RequestReference :error="selectionError" /></InlineFeedback>
    <div class="actions">
      <Button size="sm" variant="secondary" :disabled="busy || isSelecting" @click="emit('close')">{{ t('cancel') }}</Button>
      <Button size="sm" :disabled="busy || isSelecting || !selectedPlan?.allowed" @click="submitImportSources">{{ t('storageContinue') }}</Button>
    </div>
  </section>
</template>

<style scoped>
.resume-sources { display: grid; gap: .5rem; padding: .75rem 1rem; }
.actions { display: flex; flex-wrap: wrap; gap: .5rem; }
p { margin: 0; }
</style>
