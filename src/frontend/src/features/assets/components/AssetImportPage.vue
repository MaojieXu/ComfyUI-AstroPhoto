<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import FormActions from '@/shared/components/FormActions.vue'
import { mediaReason, operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import AssetImportDetails from './AssetImportDetails.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import AssetImportSource from './AssetImportSource.vue'
import AssetImportLocations from './AssetImportLocations.vue'
import AssetImportReview from './AssetImportReview.vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { Button } from '@/shared/ui'
import type { Owner, Sync, MediaType } from '../model/types'
import { useAssetImport } from '../composables/useAssetImport'
import { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import type { ImportInput } from '@/api/media/mediaTypes'

const props = defineProps<{
  owner: Owner
  sync: Sync
  appendTarget?: ImportInput['append_to']
  sourceOverride?: ImportInput['source']
  initialMediaType?: MediaType
  sourceSummary?: string
}>()
const emit = defineEmits<{ close: []; accepted: [operationId: number, isCreatingSequence: boolean] }>()
const { t, te } = useI18n({ useScope: 'global' })
const flow = reactive(useAssetImport(
  props.owner, props.sync, () => emit('close'), id => emit('accepted', id, flow.creatingSequence),
  props.appendTarget, props.sourceOverride, props.initialMediaType,
))
const isDraftVisible = computed(() => !flow.draftExpired && !flow.pendingCommit)
const canCheck = computed(() => flow.canInspect)
const equipmentRequested = ref(false)
const isEditingMetadata = ref(false)
const equipmentOptions = useAssetEquipmentOptions(props.owner, props.sync,
  computed(() => equipmentRequested.value && isDraftVisible.value && flow.phase === 'details' && !props.appendTarget))
const isCombiningImages = props.sourceOverride?.kind === 'images'
const title = computed(() => t(flow.pendingCommit ? 'checkOperationStatus' : isCombiningImages ? 'assetCreateSequence' : 'importAssets'))
const stepKeys = { selecting: 'importSelect', review: 'importOrganize', details: 'importFill' }
const steps: (keyof typeof stepKeys)[] = isCombiningImages ? ['review', 'details'] : props.appendTarget ? ['selecting', 'review'] : ['selecting', 'review', 'details']
const step = computed(() => Math.max(0, steps.findIndex(name => name === flow.phase)))
const importPhaseKey = computed(() => flow.phase)
const isSelecting = computed(() => flow.phase === 'selecting')
const isEditingDetails = computed(() => flow.phase === 'details')
const isFinalStep = computed(() => isEditingDetails.value || !!props.appendTarget && !isSelecting.value)
const count = computed(() => flow.activeItems.length)
const summary = computed(() => t(flow.mediaType === 'sequence' ? 'importFrames' : flow.mediaType === 'video'
  ? 'importVideoCount' : 'importImageCount', { count: count.value }))
const submitLabel = computed(() => t(isCombiningImages ? 'assetCreateSequence' : props.appendTarget ? 'importAddGo'
  : flow.mediaType === 'sequence' ? 'importSequenceGo' : flow.mediaType === 'video' ? 'importVideoGo' : 'importImageGo',
{ count: count.value }))
const body = ref<HTMLElement>()
const outputSize = computed(() => {
  if (!flow.activeItems.length || flow.selectionEdited || checking.value) return
  let bytes = 0
  for (const importItem of flow.activeItems) {
    if (importItem.estimated_output_bytes == null || importItem.blockers.length) return
    bytes += importItem.estimated_output_bytes
  }
  return formatBytes(bytes)
})
onMounted(() => {
  if (flow.pendingCommit) return
  if (props.sourceOverride) void flow.inspect()
  else void flow.loadCapabilities()
})
watch([() => flow.phase, isEditingMetadata], () => {
  body.value?.scrollTo(0, 0)
}, { flush: 'post' })
watch(() => flow.mediaType, mediaType => {
  if (mediaType !== 'image' && flow.role === 'master') flow.role = 'capture'
})
const checking = computed(() => flow.plan?.state === 'checking' || !!flow.plan?.next_cursor)
const tasksAvailable = computed(() => !!props.owner.availableStorageTarget('tasks'))
const supported = computed(() => !!props.sourceOverride || flow.isMediaTypeSupported(flow.mediaType))
const errorMessage = computed(() => {
  if (!(flow.importError instanceof ApiError)) return t('assetRequestFailed')
  if (flow.importError.code === 'STORAGE_LOCATION_UNAVAILABLE') return t('storageUnavailable')
  if (flow.importError.details?.reason === 'import_settings_changed') return t('envRecheck')
  if (isCombiningImages && ['RESOURCE_NOT_FOUND', 'REVISION_CONFLICT'].includes(flow.importError.code)) return t('assetSourceChanged')
  return t(operationMessage(flow.importError))
})
const suggestion = computed(() => {
  const conflictDetails = flow.importError instanceof ApiError ? flow.importError.details : undefined
  if (conflictDetails?.reason === 'import_name_conflict' && typeof conflictDetails.suggested_name === 'string' && typeof conflictDetails.source_index === 'number')
    return { name: conflictDetails.suggested_name, index: conflictDetails.source_index }
  return undefined
})
function applySuggestion() {
  if (!suggestion.value) return
  if (flow.mediaType === 'sequence') {
    const conflictUnit = flow.activeItems.find(importEntry => importEntry.source_index === suggestion.value?.index)?.unit_index
    if (conflictUnit === undefined || conflictUnit === flow.activeItems[0]?.unit_index) flow.name = suggestion.value.name
    else flow.setItemName(conflictUnit, suggestion.value.name)
  } else flow.setItemName(suggestion.value.index, suggestion.value.name)
  flow.importError = undefined
}
function formatBytes(bytes: number) {
  if (bytes < 1024) return bytes + ' B'
  const unitIndex = Math.min(4, Math.floor(Math.log2(bytes) / 10))
  return (bytes / 1024 ** unitIndex).toFixed(1) + ' ' + ['B', 'KiB', 'MiB', 'GiB', 'TiB'][unitIndex]
}
function formatMediaReason(code: string) { return t(mediaReason(code, te)) }

function back() {
  if (!props.sourceOverride || !isDraftVisible.value || isSelecting.value || isCombiningImages && !isEditingDetails.value) return flow.cancel()
  if (flow.busy) return
  if (props.appendTarget) flow.returnToSelection()
  else if (isEditingDetails.value) flow.returnToPlan()
  else flow.returnToSelection()
}

async function proceed() {
  if (checking.value) return flow.refreshPlan()
  if (!flow.canReview) return
  if (!isEditingDetails.value && (flow.selectionEdited || !flow.plan?.allowed || props.appendTarget && flow.needsRecheck)) {
    await flow.refreshEditedPlan()
    return
  }
  if (props.appendTarget) return flow.commitImportPlan()
  if (!isEditingDetails.value) return flow.editPlanDetails()
  await flow.confirmImport()
}
const reviewNeeded = computed(() => !isEditingDetails.value && (flow.selectionEdited || !flow.plan?.allowed || props.appendTarget && flow.needsRecheck))
watch(() => flow.importError, error => { if (error) body.value?.scrollTo(0, 0) }, { flush: 'post' })
const actionLabel = computed(() => {
  if (flow.busy) return t(flow.needsRecheck ? 'assetImportChecking' : 'importSubmit')
  if (checking.value) return t('refreshCheck')
  if (reviewNeeded.value) return t('checkAgain')
  return isFinalStep.value ? submitLabel.value : t(isCombiningImages ? 'assetNext' : 'importFill')
})
</script>

<template>
  <section class="import-page" :aria-label="title" @keydown.esc="!$event.defaultPrevented && back()">
    <ResourceDetailHeader v-if="!isEditingMetadata" :key="importPhaseKey" :title @back="back">
      <template v-if="props.sourceOverride && isDraftVisible && flow.phase !== 'accepted'" #actions>
        <ol class="import-steps" :aria-label="title">
          <li v-for="(name, i) in steps" :key="name" :aria-current="i === step ? 'step' : undefined" :aria-label="t(stepKeys[name])"
            :class="{ done: i < step }">
            <span class="marker" aria-hidden="true">
              <i v-if="i < step" class="icon-[lucide--check] size-3.5" />
              <template v-else>{{ i + 1 }}</template>
            </span>
            <span v-if="i === step">{{ t(stepKeys[name]) }}</span>
          </li>
        </ol>
      </template>
    </ResourceDetailHeader>
    <div ref="body" class="ap-scroll-body import-body" data-tree-scroll>
      <p v-if="flow.draftExpired && !flow.pendingCommit" role="alert">{{ t('importDraftExpired') }}</p>
      <p v-if="flow.pendingCommit && flow.busy" role="status">{{ t('loading') }}</p>
      <p v-else-if="flow.pendingCommit" role="alert">
        {{ t('operationResultUnknown') }} <span v-if="!flow.canLookupImportReceipt">{{ t('importReconnectLibrary') }}</span>
      </p>
      <p v-if="!tasksAvailable" role="status">{{ t('mediaTasksUnavailable') }}</p>
      <p v-if="isDraftVisible && flow.otherImportPending" role="alert">{{ t('importPendingElsewhere') }}</p>
      <InlineFeedback v-if="flow.importError && isDraftVisible" severity="error" :message="suggestion ? t('importNameConflict') : errorMessage">
        <Button v-if="suggestion" size="sm" variant="secondary" @click="applySuggestion">{{ t('importUseSuggestedName', { name: suggestion.name }) }}</Button> <RequestReference :error="flow.importError" />
        <Button v-if="!props.sourceOverride && !flow.capabilities" size="sm" variant="secondary" @click="flow.loadCapabilities()">{{ t('retry') }}</Button>
      </InlineFeedback>
      <template v-if="isDraftVisible">
        <template v-if="!props.sourceOverride">
          <p v-if="props.appendTarget" class="hint">{{ t('appendSequence', { id: props.appendTarget.asset_id }) }}</p>
          <AssetImportSource v-show="!isEditingMetadata" :flow :is-appending="!!props.appendTarget" :selected-size="formatBytes(flow.plan?.selected_bytes ?? 0)"
            :disabled="!supported || !tasksAvailable" @select-media-type="flow.mediaType = $event" />
          <template v-if="flow.plan">
            <p v-for="code in flow.plan.blockers" :key="code" role="alert">{{ formatMediaReason(code) }}</p>
            <p v-for="code in flow.plan.warnings" :key="code" class="hint">{{ formatMediaReason(code) }}</p>
            <p v-if="flow.plan.append_to">{{ t('assetAppendReady', { added: count, total: flow.plan.append_to.before_count + count }) }}</p>
            <AssetImportDetails v-else-if="flow.plan.allowed" :flow :equipment-options="equipmentOptions" v-model:editing="isEditingMetadata"
              @request-equipment="equipmentRequested = true" :planned-asset-count="flow.plan.planned_asset_count" :checking />
            <AssetImportLocations v-if="!isEditingMetadata" :flow />
          </template>
        </template>
        <p v-else-if="isSelecting" role="status">{{ flow.busy ? t('assetImportChecking') : props.sourceSummary }}</p>
        <template v-else-if="flow.plan">
          <div v-if="!isEditingMetadata" class="ap-line summary" role="status">
            <strong>{{ flow.plan.append_to ? t('assetAppendReady', { added: count, total: flow.plan.append_to.before_count + count }) : summary }}</strong>
            <span v-if="outputSize">{{ outputSize }}</span>
          </div>
          <p v-if="checking" role="status">{{ t('assetImportChecking') }}</p>
          <AssetImportReview v-else-if="!isEditingDetails" :flow :format-media-reason="formatMediaReason" :format-bytes="formatBytes" :is-combining-images="isCombiningImages" />
          <template v-else>
            <AssetImportDetails v-if="!props.appendTarget" v-model:editing="isEditingMetadata" :flow :equipment-options="equipmentOptions" @request-equipment="equipmentRequested = true"
              :planned-asset-count="flow.plan.planned_asset_count" :checking="checking" />
            <AssetImportLocations v-if="!isEditingMetadata" :flow />
            <p v-if="isCombiningImages && !isEditingMetadata" class="hint">{{ t('assetCopyNotice', { count }) }}</p>
          </template>
        </template>
      </template>
    </div>
    <FormActions v-if="!isEditingMetadata" wizard :cancel-label="t(!isDraftVisible ? 'close' : !props.sourceOverride || step === 0 ? 'cancel' : 'back')"
      :cancel-disabled="isDraftVisible && !isSelecting && (flow.busy)"
      @cancel="isSelecting || !isDraftVisible || step === 0 ? flow.cancel() : back()">
      <Button size="md" type="button" v-if="flow.canDismissImportLookup" variant="secondary" @click="flow.dismissImportLookup()">{{ t('dismissReceipt') }}</Button>
      <Button size="md" type="button" v-if="flow.pendingCommit" :disabled="!flow.canLookupImportReceipt" @click="flow.refreshImportReceipt()">{{ t('checkOperationStatus') }}</Button>
      <Button size="md" type="button" v-else-if="isDraftVisible && !props.sourceOverride && flow.plan" :disabled="!supported || !flow.canCommit"
        @click="props.appendTarget ? flow.commitImportPlan() : flow.confirmImport()">{{ count ? submitLabel : t('importConfirm') }}</Button>
      <Button size="md" type="button" v-else-if="props.sourceOverride && isDraftVisible && isSelecting && !flow.busy" :disabled="!canCheck || !supported" @click="flow.inspect()">
        {{ t(isCombiningImages ? 'retry' : 'importChecking') }}
      </Button>
      <Button size="md" type="button" v-else-if="props.sourceOverride && isDraftVisible && !isSelecting" :disabled="flow.busy || (checking ? !canCheck : !flow.canReview)
        || (isFinalStep && !reviewNeeded && flow.otherImportPending)" @click="proceed">{{ actionLabel }}</Button>
    </FormActions>
  </section>
</template>

<style scoped>
.import-page { flex: 1; display: flex; flex-direction: column; min-height: 0; min-width: 0; container-type: inline-size; }
.import-page :deep(.ap-sticky-heading) { margin-bottom: 0; }
.hint, .summary span { color: var(--muted-foreground); font-size: .875rem; }
.import-steps, .import-steps li { display: flex; align-items: center; gap: .375rem; }
.import-steps { margin: 0 0 0 auto; padding: 0; list-style: none; color: var(--muted-foreground); font-size: .8125rem; }
.import-steps li + li::before { content: ""; width: clamp(.5rem, 4cqi, 1.25rem); height: 1px; background: var(--border); }
.marker { display: grid; place-items: center; width: 1.25rem; height: 1.25rem; border-radius: 50%; border: 1px solid var(--border); font-size: .75rem; }
.done .marker { color: var(--primary, var(--foreground)); background: var(--secondary); border: none; }
.import-steps [aria-current] { color: var(--foreground); font-weight: 500; }
[aria-current] .marker { background: var(--primary, var(--foreground)); color: var(--primary-foreground, var(--background)); border: none; }
@container (width < 22rem) {
  .import-steps, .import-steps li { gap: .25rem; }
  .import-steps li + li::before { width: .5rem; }
}
.import-body { flex: 1; min-height: 0; overflow-y: auto; padding-block: 1rem; overflow-wrap: anywhere; }
.import-body > :is(p, .summary) { margin-bottom: .875rem; }
.summary strong { color: var(--foreground); font-weight: 500; }
[role=alert] { color: var(--destructive); }
</style>
