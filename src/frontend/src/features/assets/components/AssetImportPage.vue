<script setup lang="ts">
import FormActions from '@/shared/components/FormActions.vue'
import { mediaReason, operationMessage } from '@/runtime/feedback'
import RequestReference from '@/runtime/components/RequestReference.vue'
import AssetImportDetails from './AssetImportDetails.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import AssetImportSource from './AssetImportSource.vue'
import AssetImportReview from './AssetImportReview.vue'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { Button } from '@/shared/ui'
import type { Owner, Sync, MediaType } from '../model/types'
import { useAssetImport } from '../composables/useAssetImport'
import { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import type { ImportInput, ProjectDestination } from '@/api/media/mediaTypes'

const props = defineProps<{
  owner: Owner
  sync: Sync
  appendTarget?: { asset_id: number; expected_version: number }
  sourceOverride?: ImportInput['source']
  initialMediaType?: MediaType
  destination?: ProjectDestination
  sourceSummary?: string
}>()
const emit = defineEmits<{ close: []; accepted: [operationId: number, creatingSequence: boolean] }>()
const { t, te } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({
  useScope: 'local',
  messages: {
    en: {
      expired: 'The library changed or the host restarted. Go back and select the media again.',
      original: 'Reconnect to the original library to check this submission.',
      otherImport: 'Another import is awaiting confirmation. Return to the tab where you submitted it and check its status. Reopen Import there if needed. This draft will stay open.',
    },
    zh: {
      expired: '素材库已切换或ComfyUI 已重启。请关闭导入页后重新选择素材。',
      original: '请连接原素材库，再核对本次提交。',
      otherImport: '另一次导入结果待确认。请回到提交该导入的页签核对结果。若已关闭导入页，请在那里重新打开导入。当前草稿会保留。',
    },
  },
})
const flow = reactive(useAssetImport(
  props.owner, props.sync, () => emit('close'), id => emit('accepted', id, flow.creatingSequence),
  props.appendTarget, props.sourceOverride, props.initialMediaType,
  props.destination && { project_id: props.destination.project_id, folder_id: props.destination.folder_id },
))
const showDraft = computed(() => !flow.draftExpired && !flow.pendingCommit)
const canCheck = computed(() => flow.canInspect)
const equipmentOptions = useAssetEquipmentOptions(props.owner, props.sync,
  computed(() => showDraft.value && flow.phase === 'details' && !props.appendTarget))
const combining = props.sourceOverride?.kind === 'images'
const title = computed(() => t(flow.pendingCommit ? 'checkOperationStatus' : combining ? 'assetCreateSequence' : 'importAssets'))
const stepKeys = { selecting: 'importSelect', review: 'importOrganize', details: 'importFill' }
const steps: (keyof typeof stepKeys)[] = combining ? ['review', 'details'] : props.appendTarget ? ['selecting', 'review'] : ['selecting', 'review', 'details']
const step = computed(() => Math.max(0, steps.findIndex(name => name === flow.phase)))
const selecting = computed(() => flow.phase === 'selecting')
const details = computed(() => flow.phase === 'details')
const final = computed(() => details.value || !!props.appendTarget && !selecting.value)
const count = computed(() => flow.activeItems.length)
const summary = computed(() => t(flow.mediaType === 'sequence' ? 'importFrames' : flow.mediaType === 'video'
  ? 'importVideoCount' : 'importImageCount', { count: count.value }))
const submitLabel = computed(() => t(combining ? 'assetCreateSequence' : props.appendTarget ? 'importAddGo'
  : flow.mediaType === 'sequence' ? 'importSequenceGo' : flow.mediaType === 'video' ? 'importVideoGo' : 'importImageGo',
{ count: count.value }))
const body = ref<HTMLElement>()
const outputSize = computed(() => {
  if (!flow.activeItems.length || flow.selectionEdited || checking.value) return
  let bytes = 0
  for (const item of flow.activeItems) {
    if (item.estimated_output_bytes == null || item.blockers.length) return
    bytes += item.estimated_output_bytes
  }
  return size(bytes)
})
onMounted(() => {
  if (flow.pendingCommit) return
  if (combining) void flow.inspect()
  else void flow.loadCapabilities()
})
watch(() => flow.phase, () => {
  body.value?.scrollTo(0, 0)
}, { flush: 'post' })
watch(() => flow.mediaType, mediaType => {
  if (mediaType !== 'image' && flow.role === 'master') flow.role = 'capture'
})
const checking = computed(() => flow.plan?.state === 'checking' || !!flow.plan?.next_cursor)
const tasksAvailable = computed(() => !!props.owner.availableStorageTarget('tasks'))
const supported = computed(() => !!props.sourceOverride || flow.supportedFor(flow.mediaType))
const errorMessage = computed(() => {
  if (!(flow.error instanceof ApiError)) return t('assetRequestFailed')
  if (flow.error.details?.reason === 'import_settings_changed') return t('envRecheck')
  if (combining && ['RESOURCE_NOT_FOUND', 'REVISION_CONFLICT'].includes(flow.error.code)) return t('assetSourceChanged')
  return t(operationMessage(flow.error))
})
const selectedBytes = computed(() => flow.files.reduce((sum, file) => sum + file.size, 0))
function size(bytes: number) {
  if (bytes < 1024) return bytes + ' B'
  const index = Math.min(4, Math.floor(Math.log2(bytes) / 10))
  return (bytes / 1024 ** index).toFixed(1) + ' ' + ['B', 'KiB', 'MiB', 'GiB', 'TiB'][index]
}
function reason(code: string) { return t(mediaReason(code, te)) }

function back() {
  if (!showDraft.value || selecting.value || combining && !details.value) return flow.cancel()
  if (flow.busy) return
  if (props.appendTarget) flow.returnToSelection()
  else if (details.value) flow.returnToPlan()
  else flow.returnToSelection()
}

async function proceed() {
  if (checking.value) return flow.refreshPlan()
  if (!flow.canReview) return
  if (!details.value && (flow.selectionEdited || !flow.plan?.allowed || props.appendTarget && flow.needsRecheck)) {
    await flow.rerecheck()
    return
  }
  if (props.appendTarget) return flow.commit()
  if (!details.value) return flow.editPlanDetails()
  await flow.confirmImport()
}
const reviewNeeded = computed(() => !details.value && (flow.selectionEdited || !flow.plan?.allowed || props.appendTarget && flow.needsRecheck))
watch(() => flow.error, error => { if (error) body.value?.scrollTo(0, 0) }, { flush: 'post' })
const action = computed(() => {
  if (flow.busy) return t(flow.needsRecheck ? 'assetImportChecking' : 'importSubmit')
  if (checking.value) return t('refreshCheck')
  if (reviewNeeded.value) return t('checkAgain')
  return final.value ? submitLabel.value : t(combining ? 'assetNext' : 'importFill')
})
</script>

<template>
  <section class="import-page" :aria-label="title" @keydown.esc="!$event.defaultPrevented && back()">
    <ResourceDetailHeader :key="flow.phase" :title @back="back">
      <template v-if="showDraft && flow.phase !== 'accepted'" #actions>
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
      <p v-if="flow.draftExpired && !flow.pendingCommit" role="alert">{{ label('expired') }}</p>
      <p v-if="flow.pendingCommit && flow.busy" role="status">{{ t('loading') }}</p>
      <p v-else-if="flow.pendingCommit" role="alert">
        {{ t('operationResultUnknown') }} <span v-if="!flow.canVerify">{{ label('original') }}</span>
      </p>
      <p v-if="!tasksAvailable" role="status">{{ t('mediaTasksUnavailable') }}</p>
      <p v-if="showDraft && flow.otherImportPending" role="alert">{{ label('otherImport') }}</p>
      <p v-if="flow.error && showDraft" role="alert">
        {{ errorMessage }} <RequestReference :error="flow.error" />
        <Button v-if="!props.sourceOverride && !flow.capabilities" size="sm" variant="secondary" @click="flow.loadCapabilities()">{{ t('retry') }}</Button>
      </p>
      <p v-if="destination" class="text-muted-foreground">{{ t('projectDestination', { path: destination.path }) }}</p>
      <template v-if="showDraft">
        <p v-if="props.appendTarget && selecting" class="hint">{{ t('appendSequence', { id: props.appendTarget.asset_id }) }}</p>
        <AssetImportSource v-if="selecting && !props.sourceOverride" :flow :append="!!props.appendTarget" :selected-size="size(selectedBytes)" />
        <p v-else-if="selecting" role="status">{{ flow.busy ? t('assetImportChecking') : props.sourceSummary }}</p>
        <template v-else-if="flow.plan">
          <div class="ap-line summary" role="status">
            <strong>{{ flow.plan.append_to ? t('assetAppendReady', { added: count, total: flow.plan.append_to.before_count + count }) : summary }}</strong>
            <span v-if="outputSize">{{ outputSize }}</span>
          </div>
          <p v-if="checking" role="status">{{ t('assetImportChecking') }}</p>
          <AssetImportReview v-else-if="!details" :flow :reason :size :combining />
          <template v-else>
            <AssetImportDetails v-if="!props.appendTarget" :flow :equipment-options="equipmentOptions"
              :planned-asset-count="flow.plan.planned_asset_count" :checking="checking" />
            <p v-if="combining" class="hint">{{ t('assetCopyNotice', { count }) }}</p>
            <p v-else-if="!props.sourceOverride" class="hint">{{ t(flow.mediaType === 'video' ? 'importVideoNote' : 'importOriginals') }}</p>
          </template>
        </template>
      </template>
    </div>
    <FormActions wizard :cancel-label="t(!showDraft ? 'close' : step === 0 ? 'cancel' : 'back')"
      :cancel-disabled="showDraft && !selecting && (flow.busy)"
      @cancel="selecting || !showDraft || step === 0 ? flow.cancel() : back()">
      <Button size="md" type="button" v-if="flow.canDismiss" variant="secondary" @click="flow.dismissCheck()">{{ t('dismissReceipt') }}</Button>
      <Button size="md" type="button" v-if="flow.pendingCommit" :disabled="!flow.canVerify" @click="flow.verifyCommit()">{{ t('checkOperationStatus') }}</Button>
      <Button size="md" type="button" v-else-if="showDraft && selecting && !flow.busy" :disabled="!canCheck || !supported" @click="flow.inspect()">
        {{ t(combining ? 'retry' : 'importChecking') }}
      </Button>
      <Button size="md" type="button" v-else-if="showDraft && !selecting" :disabled="flow.busy || (checking ? !canCheck : !flow.canReview)
        || (final && !reviewNeeded && flow.otherImportPending)" @click="proceed">{{ action }}</Button>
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
