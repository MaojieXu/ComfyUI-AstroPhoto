<script setup lang="ts">
import AssetImportDetails from './AssetImportDetails.vue'
import AssetImportReview from './AssetImportReview.vue'
import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import { Button, Input, SingleSelect, Textarea } from '@/shared/ui'
import type { Owner, Sync, MediaType } from '../model/types'
import { useAssetImport } from '../composables/useAssetImport'
import { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import type { ImportInput } from '@/api/media/mediaTypes'

const props = defineProps<{
  owner: Owner
  sync: Sync
  appendTarget?: { asset_id: number; expected_version: number }
  sourceOverride?: ImportInput['source']
  initialMediaType?: MediaType
  sourceSummary?: string
}>()
const emit = defineEmits<{ close: []; accepted: [operationId: number, creatingSequence: boolean] }>()
const { t, te } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({
  useScope: 'local',
  messages: {
    en: {
      selecting: 'Choose media', review: 'Review plan', details: 'Confirm details',
      expired: 'The library changed or the host restarted. Close this dialog and select the media again.',
      original: 'Reconnect to the original library to check this submission.',
      changed: 'The selection or details changed. Check again before importing.',
      retained: '{count} files selected', shared: 'These details apply to all {count} assets.',
      originals: 'Originals stay unchanged. For non-FITS images, only the converted FITS files are stored.',
      upload: 'Uploaded {done} of {total}', copy: 'Copy', to_fits: 'Convert to FITS',
      blocked: 'Blocked', checking: 'Checking', peak: 'Peak space', available: 'Available',
    },
    zh: {
      selecting: '选择素材', review: '检查文件', details: '确认资料',
      expired: '素材库已切换或ComfyUI 已重启。请关闭弹窗后重新选择素材。',
      original: '请连接原素材库，再核对本次提交。',
      changed: '清单或资料已变更，请重新检查后再导入。',
      retained: '已选 {count} 个文件', shared: '以下资料将应用到全部 {count} 份素材。',
      originals: '原件不变，非 FITS 图像只保存转换后的 FITS。',
      upload: '已上传 {done} / {total}', copy: '原样复制', to_fits: '转换为 FITS',
      blocked: '受阻', checking: '检查中', peak: '操作时预计需要', available: '可用空间',
    },
  },
})
const flow = reactive(useAssetImport(
  props.owner, props.sync, () => emit('close'), id => emit('accepted', id, flow.creatingSequence),
  props.appendTarget, props.sourceOverride, props.initialMediaType,
))
const showDraft = computed(() => !flow.draftExpired && !flow.pendingCommit)
const equipmentOptions = useAssetEquipmentOptions(props.owner, props.sync,
  computed(() => showDraft.value && flow.phase === 'details' && !props.appendTarget))
const combining = props.sourceOverride?.kind === 'images'
const title = computed(() => t(flow.pendingCommit ? 'checkOperationStatus' : combining ? 'assetCreateSequence' : 'importAssets'))
const steps = combining ? ['review', 'details'] as const : ['selecting', 'review', 'details'] as const
const outputSize = computed(() => {
  if (!flow.activeItems.length || flow.needsRecheck || checking.value) return
  let bytes = 0
  for (const item of flow.activeItems) {
    if (item.estimated_output_bytes == null || item.blockers.length) return
    bytes += item.estimated_output_bytes
  }
  return size(bytes)
})
const media = ['image', 'sequence', 'video'] as const
const sources = ['browser', 'host_paths', 'host_directory'] as const
const heading = ref<HTMLElement>()
const trigger = document.activeElement
onMounted(() => {
  heading.value?.focus()
  if (flow.pendingCommit) return
  if (combining) void flow.inspect()
  else void flow.loadCapabilities()
})
onUnmounted(() => {
  if (trigger instanceof HTMLElement && trigger.isConnected) trigger.focus()
})
watch(() => flow.phase, () => heading.value?.focus(), { flush: 'post' })
watch(() => flow.mediaType, mediaType => {
  if (mediaType !== 'image' && flow.role === 'master') flow.role = 'capture'
})
const checking = computed(() => flow.plan?.state === 'checking' || !!flow.plan?.next_cursor)
const tasksAvailable = computed(() => !!props.owner.availableStorageTarget('tasks'))
const supported = computed(() => !!props.sourceOverride || flow.supportedFor(flow.mediaType))
const statusMessage = computed(() => {
  const plan = flow.plan
  if (!plan) return ''
  if (checking.value) return t('assetImportChecking')
  if (combining && !flow.selectionEdited && flow.needsRecheck) return t('assetCheckDetails')
  if (flow.needsRecheck) return label('changed')
  if (!plan.allowed || plan.blockers.length) return t('assetImportBlocked', { count: plan.blockers.length })
  if (plan.append_to) return t('assetAppendReady', { added: plan.append_to.added_count, total: plan.append_to.after_count })
  if (combining) return t('assetCopyReady', { count: plan.input_file_count })
  return t('assetImportReady', { files: plan.input_file_count, assets: plan.planned_asset_count })
})
const selectedBytes = computed(() => flow.files.reduce((sum, file) => sum + file.size, 0))
function size(bytes: number) {
  if (bytes < 1024) return bytes + ' B'
  const index = Math.min(4, Math.floor(Math.log2(bytes) / 10))
  return (bytes / 1024 ** index).toFixed(1) + ' ' + ['B', 'KiB', 'MiB', 'GiB', 'TiB'][index]
}
function fileSelected(event: Event) {
  if (event.target instanceof HTMLInputElement) flow.setFiles(event.target.files)
}
function reason(code: string) {
  return te('mediaReason_' + code) ? t('mediaReason_' + code) : code
}
</script>

<template>
  <div class="asset-import-backdrop" @pointerdown.self="flow.cancel()" @keydown.esc.stop="flow.cancel()">
    <section class="asset-import-dialog" role="dialog" aria-modal="true" :aria-label="title">
      <header class="asset-import-header">
        <h2 ref="heading" tabindex="-1">{{ title }}</h2>
        <Button type="button" size="icon" variant="muted-textonly" :aria-label="t('close')" @click="flow.cancel()">×</Button>
      </header>
      <p v-if="flow.draftExpired && !flow.pendingCommit" role="alert">{{ label('expired') }}</p>
      <p v-if="flow.pendingCommit && flow.busy" role="status">{{ t('loading') }}</p>
      <p v-else-if="flow.pendingCommit" role="alert">
        {{ t('operationResultUnknown') }}
        <span v-if="!flow.canVerify">{{ label('original') }}</span>
      </p>
      <ol v-if="showDraft" class="steps">
        <li v-for="(step, i) in steps" :key="step" :aria-current="flow.phase === step ? 'step' : undefined">
          <span>{{ i + 1 }}</span>{{ label(step) }}
        </li>
      </ol>
      <p v-if="props.sourceOverride && showDraft && !flow.plan" class="hint">{{ props.sourceSummary }}</p>
      <p v-if="props.appendTarget && showDraft" class="hint">{{ t('appendSequence', { id: props.appendTarget.asset_id }) }}</p>
      <p v-if="!tasksAvailable" class="hint" role="status">{{ t('mediaTasksUnavailable') }}</p>
      <fieldset v-if="flow.phase === 'selecting' && showDraft" class="asset-import-fields" :disabled="flow.busy">
        <template v-if="!props.sourceOverride">
          <label>
            {{ t('mediaType') }}
            <SingleSelect :accessible-label="t('mediaType')" :model-value="flow.mediaType"
              :disabled="!!props.appendTarget || flow.busy"
              :options="media.map(value => ({ value, name: t(value === 'image' ? 'singleImage' : value === 'sequence' ? 'imageSequence' : 'video') }))"
              @update:model-value="flow.mediaType = media.find(item => item === $event) ?? flow.mediaType" />
          </label>
          <p v-if="!flow.capabilities && !flow.error" role="status">{{ t('loadingMediaCapabilities') }}</p>
          <p v-else-if="flow.capabilities && !supported" role="status" class="hint">{{ t('mediaTypeUnsupported') }}</p>
          <p v-else-if="flow.capabilityFor(flow.mediaType).some(item => item.import === 'conditional')" class="hint">
            {{ t('mediaTypeConditional') }}
          </p>
          <label>
            {{ t('source') }}
            <SingleSelect :accessible-label="t('source')" :model-value="flow.sourceKind" :disabled="flow.busy"
              :options="sources.map(value => ({ value, name: t(value === 'browser' ? 'selectFiles' : value === 'host_paths' ? 'hostPaths' : 'hostDirectory') }))"
              @update:model-value="flow.sourceKind = sources.find(item => item === $event) ?? flow.sourceKind" />
          </label>
          <p v-if="flow.sourceKind !== 'browser'" class="hint">{{ t('assetPathHelp') }}</p>
          <div v-if="flow.sourceKind === 'browser'">
            <label>{{ t('sourceFiles') }}<input type="file" multiple @change="fileSelected"></label>
            <p class="hint">{{ t('sourceFileCount', { count: flow.files.length }) }} · {{ size(selectedBytes) }}</p>
            <ol v-if="flow.files.length" class="files">
              <li v-for="(file, i) in flow.files" :key="i">{{ file.name }}</li>
            </ol>
            <p v-if="flow.busy" role="status">{{ label('upload', { done: flow.uploadedCount, total: flow.files.length }) }}</p>
          </div>
          <label v-else-if="flow.sourceKind === 'host_paths'">
            {{ t('hostPaths') }}
            <Textarea v-model="flow.hostPaths" rows="3" :placeholder="t('onePathPerLine')" />
          </label>
          <label v-else>
            {{ t('hostDirectory') }}
            <Input v-model="flow.hostDirectory" :placeholder="t('absoluteLocalDirectory')" />
          </label>
        </template>
      </fieldset>
      <section v-else-if="flow.plan && showDraft" :key="flow.phase" class="asset-import-plan">
        <p role="status">{{ statusMessage }}</p>
        <p v-if="flow.selectionEdited">{{ label('retained', { count: flow.activeItems.length }) }}</p>
        <p v-else-if="flow.plan.append_to">
          {{ t('assetAppendPlanCounts', { before: flow.plan.append_to.before_count, added: flow.plan.append_to.added_count, after: flow.plan.append_to.after_count }) }}
        </p>
        <p v-else>{{ t('assetImportPlanCounts', { files: flow.plan.input_file_count, assets: flow.plan.planned_asset_count, ignored: flow.plan.ignored_count }) }}</p>
        <p v-if="!flow.needsRecheck" class="hint space-estimate">
          <span v-if="flow.plan.estimated_peak_bytes != null">{{ label('peak') }} {{ size(flow.plan.estimated_peak_bytes) }} </span>
          <span v-if="flow.plan.available_bytes != null">{{ label('available') }} {{ size(flow.plan.available_bytes) }}</span>
        </p>
        <section v-if="flow.plan.prefill_sources?.length" class="asset-import-prefill" :aria-label="t('copiedValues')">
          <p class="hint">{{ t('copiedValuesFrom', { count: flow.plan.prefill_sources.length }) }}</p>
          <ul>
            <li v-for="source in flow.plan.prefill_sources" :key="source.asset_id">
              {{ source.name || t('assetNumber', { id: source.asset_id }) }} · {{ t('rowVersion', { version: source.row_version }) }}
            </li>
          </ul>
        </section>
        <ul v-if="flow.plan.blockers.length" class="error" role="alert">
          <li v-for="blocker in flow.plan.blockers" :key="blocker">{{ reason(blocker) }}</li>
        </ul>
        <Button v-if="flow.plan.blockers.some(code => ['confirm_calibrated', 'confirm_uncalibrated'].includes(code))"
          type="button" size="sm" variant="secondary" :disabled="!flow.canReview"
          @click="flow.isCalibrated = flow.plan.blockers.includes('confirm_calibrated'); flow.rerecheck()">
          {{ t('confirmSharedCalibration') }}
        </Button>
        <p v-if="flow.plan.warnings.length" class="hint">{{ flow.plan.warnings.map(reason).join(', ') }}</p>
        <AssetImportReview v-if="flow.phase === 'review'" :flow="flow" :checking="checking" :combining="combining" :reason="reason" />
        <template v-else-if="flow.phase === 'details'">
          <AssetImportDetails v-if="!props.appendTarget" :flow="flow" :equipment-options="equipmentOptions"
            :planned-asset-count="flow.plan.planned_asset_count" :checking="checking" :combining="combining" />
          <div v-if="combining" class="copy-notice">
            <strong>{{ t('assetSizeEstimate') }} · {{ flow.needsRecheck ? t('assetSizePending') : outputSize ?? t('assetUnknownSize') }}</strong>
            <p>{{ t('assetCopyNotice', { count: flow.activeItems.length }) }}</p>
          </div>
          <p v-else class="hint">{{ label('originals') }}</p>
        </template>
      </section>
      <p v-if="flow.error && showDraft" class="error" role="alert">
        {{ combining && flow.error instanceof ApiError && ['RESOURCE_NOT_FOUND', 'REVISION_CONFLICT'].includes(flow.error.code)
          ? t('assetSourceChanged') : flow.error instanceof ApiError ? flow.error.code : t('assetRequestFailed') }}
        <Button v-if="!props.sourceOverride && !flow.capabilities" type="button" size="sm" variant="muted-textonly"
          @click="flow.loadCapabilities()">{{ t('retry') }}</Button>
      </p>
      <footer class="asset-import-actions">
        <Button type="button" variant="muted-textonly" @click="flow.cancel()">{{ t(flow.pendingCommit ? 'close' : 'cancel') }}</Button>
        <Button v-if="flow.canDismiss" type="button" variant="secondary" @click="flow.dismissCheck()">{{ t('dismissReceipt') }}</Button>
        <Button v-if="flow.phase === 'selecting' && showDraft" type="button" :disabled="!flow.canInspect || !supported || flow.busy" @click="flow.inspect()">
          {{ flow.busy ? t('assetImportChecking') : combining ? t('retry') : flow.plan ? label('review') : t('startCheck') }}
        </Button>
        <Button v-else-if="flow.pendingCommit" type="button" :disabled="!flow.canVerify" @click="flow.verifyCommit()">
          {{ t('checkOperationStatus') }}
        </Button>
        <template v-else-if="!flow.draftExpired">
          <Button type="button" variant="secondary" :disabled="flow.busy"
            @click="flow.phase === 'review' ? (combining ? flow.cancel() : flow.returnToSelection()) : flow.returnToPlan()">
            {{ flow.phase === 'review' ? t(combining ? 'assetBackSelection' : 'back') : t('returnToPlan') }}
          </Button>
          <Button v-if="checking" type="button" :disabled="flow.busy || !flow.canInspect" @click="flow.refreshPlan()">
            {{ t('refreshCheck') }}
          </Button>
          <Button v-else-if="flow.needsRecheck || !flow.plan?.allowed" type="button" :disabled="!flow.canReview || !flow.canInspect" @click="flow.rerecheck()">
            {{ flow.busy ? t('assetImportChecking') : t('checkAgain') }}
          </Button>
          <Button v-if="flow.phase === 'review' && !flow.selectionEdited" type="button" :disabled="!flow.canReview" @click="flow.editPlanDetails()">
            {{ combining ? t('assetNext') : props.sourceOverride ? t('editCopiedDetails') : label('details') }}
          </Button>
          <Button v-else-if="flow.phase === 'details'" type="button" :disabled="!flow.canCommit" @click="flow.commit()">
            {{ t(combining ? 'assetCreateSequence' : 'confirmImport') }}
          </Button>
        </template>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.space-estimate { display: flex; gap: .25rem 1rem; flex-wrap: wrap; }
.copy-notice { padding: .75rem; border-radius: .5rem; background: var(--secondary); overflow-wrap: anywhere; }
.asset-import-backdrop { position: absolute; inset: 0; z-index: 40; display: grid; place-items: center; padding: 0.75rem; background: color-mix(in srgb, var(--background) 58%, transparent); }
.asset-import-dialog { display: flex; flex-direction: column; width: min(100%, 36rem); max-height: 100%; min-width: 0; overflow: auto; gap: 0.75rem; padding: 1rem; border: 1px solid var(--border); border-radius: 0.75rem; background: var(--background); box-shadow: 0 1rem 3rem rgb(0 0 0 / 0.28); overflow-wrap: anywhere; }
.asset-import-header, .asset-import-actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.5rem; }
.asset-import-header h2 { margin: 0; outline: none; }
.asset-import-actions { justify-content: flex-end; }
.asset-import-actions > :first-child { margin-inline-end: auto; }
.steps { display: flex; gap: 0.5rem; margin: 0; padding: 0; list-style: none; font-size: var(--text-xs, 0.75rem); }
.steps li { display: flex; flex: 1; gap: 0.375rem; align-items: center; color: var(--muted-foreground); padding-block: 0.375rem; border-bottom: 2px solid var(--border); }
.steps li[aria-current] { color: var(--foreground); border-color: var(--primary); font-weight: 600; }
.steps span { font-variant-numeric: tabular-nums; }
fieldset { border: none; margin: 0; padding: 0; min-width: 0; }
.asset-import-fields, .asset-import-plan { display: grid; gap: 0.75rem; grid-template-columns: minmax(0, 1fr); }
.asset-import-fields label { display: grid; gap: 0.25rem; min-width: 0; }
.asset-import-fields input { max-width: 100%; }
.asset-import-plan, fieldset.asset-import-fields { min-height: 0; overflow: auto; }
.asset-import-plan fieldset { overflow: visible; }
.asset-import-prefill { display: grid; gap: 0.25rem; padding: 0.5rem; border: 1px solid var(--border); border-radius: 0.5rem; }
.files, .asset-import-prefill ul { margin: 0; padding-inline-start: 1.25rem; color: var(--muted-foreground); font-size: var(--text-xs, 0.75rem); }
.hint { color: var(--muted-foreground); font-size: var(--text-xs, 0.75rem); }
.error { color: var(--destructive); }
</style>
