<script setup lang="ts">
import { computed, inject, onUnmounted, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { createBackupService, type BackupHistoryResponse, type BackupImpactResponse, type BackupReviewInput } from '@/api/storage/backups'
import type { OperationDetailResponse } from '@/api/media/mediaTypes'
import { confirmKey } from '@/host/types'
import { useHostNotifications } from '@/host/notifications'
import RequestReference from '@/runtime/components/RequestReference.vue'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { formatStorageCapacity } from '@/shared/storageCapacity'
import { Button, NumberField, NumberFieldInput, Switch } from '@/shared/ui'
import StorageDirectoryPath from './StorageDirectoryPath.vue'
import ResourceNavigationRow from '@/shared/components/ResourceNavigationRow.vue'
import FormItem from '@/shared/components/FormItem.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import ProgressBar from '@/shared/components/ProgressBar.vue'
import { path, parseDetails, parseSettings } from '../environment'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; initialHistory?: BackupHistoryResponse; assetVolumeIds: ReadonlySet<number> }>()
const emit = defineEmits<{ historyChanged: [history: BackupHistoryResponse] }>()
const { t, locale } = useI18n()
const notify = useHostNotifications()
const confirmLibraryChange = inject(confirmKey)
const backupController = new AbortController()
const backupTarget = props.owner.availableStorageTarget('storage_management') ?? props.owner.runtimeTarget()
const isRecoveryOnly = backupTarget.scope === 'runtime'
const backupService = createBackupService(props.owner.client, backupTarget, backupController.signal)
const backupHistory = shallowRef<BackupHistoryResponse>()
const recoveryGrant = shallowRef<BackupReviewInput['source']>()
const backupReview = shallowRef<{ selection: BackupReviewInput; impact: BackupImpactResponse; requestKey: string }>()
const shouldIncludeFiles = ref(true)
const shouldAutoClean = ref(false)
const retainedVersionCount = ref(10)
const backupFailure = shallowRef<unknown>()
const isBackupBusy = ref(false)
const activeTask = shallowRef<OperationDetailResponse>()
const isRunning = computed(() => activeTask.value?.status === 'queued' || activeTask.value?.status === 'running')
const isRetentionCountValid = computed(() => Number.isSafeInteger(retainedVersionCount.value) && retainedVersionCount.value >= 1)
const isBackupOnAssetVolume = computed(() => backupHistory.value?.volume_id != null && props.assetVolumeIds.has(backupHistory.value.volume_id))
const hasRetentionChanges = computed(() => !!backupHistory.value && (backupHistory.value.keep !== retainedVersionCount.value
  || backupHistory.value.automatic_cleanup !== shouldAutoClean.value))
defineExpose({ hasRetentionChanges, isBackupBusy })
const restoredPath = computed(() => {
  const taskResult = activeTask.value?.result
  return activeTask.value?.status === 'completed' && taskResult?.verified === true && typeof taskResult.restored_path === 'string'
    ? taskResult.restored_path : undefined
})
const isSwitchLocked = ref(false)
const switchSaved = ref(false)
let backupPollTimer: ReturnType<typeof setTimeout> | undefined
function cancelBackupRequests() {
  backupController.abort()
  clearTimeout(backupPollTimer)
}
onUnmounted(cancelBackupRequests)
watch(() => props.owner.state.value, runtimeStatus => {
  if (runtimeStatus.phase !== 'loading' && (runtimeStatus.phase !== 'ready'
    || (props.owner.availableStorageTarget('storage_management') ?? props.owner.runtimeTarget()) !== backupTarget)) {
    cancelBackupRequests()
    backupReview.value = undefined
    backupHistory.value = undefined
    activeTask.value = undefined
  }
})
async function runBackupRequest(backupRequest: () => Promise<void>) {
  if (backupController.signal.aborted || isBackupBusy.value) return
  backupFailure.value = undefined
  isBackupBusy.value = true
  try {
    await backupRequest()
  } catch (backupRequestError) {
    if (!backupController.signal.aborted) backupFailure.value = backupRequestError
  } finally {
    isBackupBusy.value = false
  }
}
function applyBackupHistory(historyResponse: BackupHistoryResponse) {
  if (backupController.signal.aborted) return
  backupHistory.value = historyResponse
  retainedVersionCount.value = historyResponse.keep
  shouldAutoClean.value = historyResponse.automatic_cleanup
  if (!isRecoveryOnly && historyResponse !== props.initialHistory) emit('historyChanged', historyResponse)
}
async function reloadBackupHistory() {
  if (!isRecoveryOnly) applyBackupHistory(await backupService.readBackupHistory())
  else if (recoveryGrant.value) applyBackupHistory(await backupService.openRecoveryHistory(recoveryGrant.value))
}
async function selectBackupDirectoryGrant(directoryPurpose: 'backup' | 'restore') {
  const directorySelection = await backupService.selectBackupDirectory(directoryPurpose, locale.value.startsWith('zh') ? 'zh' : 'en')
  if (backupController.signal.aborted || directorySelection.selectionStatus === 'cancelled') return
  if (directorySelection.selectionStatus !== 'selected') throw new Error('Backup or restore directory unavailable')
  return { path: directorySelection.path, token: directorySelection.token }
}
async function saveBackupPreferences(directoryGrant?: BackupReviewInput['directory']) {
  applyBackupHistory(await backupService.saveBackupSettings({
    directory: directoryGrant, expected_version: backupHistory.value?.version ?? 0,
    keep: retainedVersionCount.value, automatic_cleanup: shouldAutoClean.value,
  }))
}
function saveBackupRetention() {
  if (isRecoveryOnly || !hasRetentionChanges.value || !isRetentionCountValid.value) return
  void runBackupRequest(() => saveBackupPreferences())
}
function selectBackupDirectory() {
  void runBackupRequest(async () => {
    const directoryGrant = await selectBackupDirectoryGrant('backup')
    if (!directoryGrant) return
    if (isRecoveryOnly) {
      recoveryGrant.value = directoryGrant
      await reloadBackupHistory()
    } else await saveBackupPreferences(directoryGrant)
  })
}
function inspectBackupAction(backupSelection: BackupReviewInput) {
  void runBackupRequest(async () => {
    let reviewSelection = backupSelection
    if (backupSelection.action === 'restore') {
      const restoreDirectory = await selectBackupDirectoryGrant('restore')
      if (!restoreDirectory) return
      reviewSelection = { ...backupSelection, directory: restoreDirectory, source: recoveryGrant.value }
    }
    const backupImpact = await backupService.inspectBackup(reviewSelection)
    if (!backupController.signal.aborted) backupReview.value = { selection: reviewSelection, impact: backupImpact, requestKey: crypto.randomUUID() }
  })
}
function refreshBackupStatus() {
  const backupOperationId = activeTask.value?.operation_id
  void runBackupRequest(isRunning.value && backupOperationId != null
    ? () => refreshBackupTask(backupOperationId) : reloadBackupHistory)
}
async function refreshBackupTask(backupOperationId: number) {
  clearTimeout(backupPollTimer)
  if (backupController.signal.aborted) return
  const taskReceipt = await backupService.readBackupTask(backupOperationId)
  if (backupController.signal.aborted || taskReceipt.operation_id !== backupOperationId) return
  activeTask.value = taskReceipt
  if (isRunning.value) {
    backupPollTimer = setTimeout(refreshBackupStatus, 1200)
  } else if (restoredPath.value) {
    const hostPreferences = await props.owner.client.json(path, { target: props.owner.runtimeTarget(), signal: backupController.signal, parse: parseDetails })
    isSwitchLocked.value = hostPreferences.sources.data_home === 'external'
  } else if (taskReceipt.kind === 'backup') await reloadBackupHistory()
}
function confirmBackupAction() {
  const reviewedBackup = backupReview.value
  const confirmationToken = reviewedBackup?.impact.confirmation
  if (!reviewedBackup || !confirmationToken) return
  void runBackupRequest(async () => {
    if (reviewedBackup.selection.action === 'backup_delete') {
      const cleanupReceipt = await backupService.deleteBackupVersion(reviewedBackup.selection, confirmationToken)
      backupReview.value = undefined
      notify?.(cleanupReceipt.cleanupPending ? 'warning' : 'success', t(cleanupReceipt.cleanupPending ? 'backupPending' : 'backupRemoved', { count: cleanupReceipt.sharedCount }))
      await reloadBackupHistory()
    } else {
      const acceptedBackupTask = await backupService.submitBackupTask(reviewedBackup.selection, confirmationToken, reviewedBackup.requestKey)
      backupReview.value = undefined
      switchSaved.value = false
      activeTask.value = undefined
      isSwitchLocked.value = true
      if (!isRecoveryOnly) notify?.('success', t('assetSeeTask', { id: acceptedBackupTask.operation_id }))
      await refreshBackupTask(acceptedBackupTask.operation_id)
    }
  })
}
function switchToRestoredLibrary() {
  void runBackupRequest(async () => {
    const restoredLibraryPath = restoredPath.value
    if (!restoredLibraryPath || isSwitchLocked.value) return
    const requestOptions = { target: props.owner.runtimeTarget(), signal: backupController.signal }
    const switchPreferences = await props.owner.client.json(path, { ...requestOptions, parse: parseDetails })
    if (switchPreferences.sources.data_home === 'external') {
      isSwitchLocked.value = true
      return
    }
    if (!await confirmLibraryChange?.(t('envSwitch'), t('envConfirm', { from: switchPreferences.effective.data_home, to: restoredLibraryPath }))) return
    await props.owner.client.json(path, { ...requestOptions, method: 'PATCH',
      body: { expected_revision: switchPreferences.revision, changes: { data_home: restoredLibraryPath } }, parse: parseSettings })
    switchSaved.value = true
  })
}
watch(() => props.initialHistory, initialHistory => {
  if (initialHistory && !backupHistory.value && !isRecoveryOnly) applyBackupHistory(initialHistory)
}, { immediate: true })

async function choosePreviousBackupFolder() {
  if (await confirmLibraryChange?.(t('backupOther'), t('backupSwitchHelp'))) selectBackupDirectory()
}
</script>

<template>
  <FormLayout>
    <p v-if="isRecoveryOnly">{{ t('backupOfflineHelp') }}</p>
    <InlineFeedback v-if="backupFailure" severity="error" :message="t('storageRequestFailed')"><RequestReference :error="backupFailure" /></InlineFeedback>
    <div v-if="activeTask" role="status" class="result">
      <span>{{ t('operation_' + activeTask.kind) }} · {{ t('operationStatus_' + activeTask.status) }}</span>
      <ProgressBar v-if="activeTask.status === 'running'" :total-count="activeTask.total" :completed-count="activeTask.processed"
        :progress-label="t('operation_' + activeTask.kind)" />
      <Button v-if="isRecoveryOnly && activeTask.cancellable" variant="secondary" @click="backupService.cancelRecovery(activeTask.operation_id)">{{ t('cancel') }}</Button>
      <template v-if="restoredPath">
        <small>{{ restoredPath }}</small>
        <small v-if="activeTask.result?.missing_count">{{ t('backupMissingCount', { count: activeTask.result.missing_count }) }}</small>
        <small v-if="isSwitchLocked">{{ t('envExternal') }}</small>
        <small v-else-if="switchSaved">{{ t('envRestart') }}</small>
        <Button v-else variant="secondary" :disabled="isBackupBusy" @click="switchToRestoredLibrary">{{ t('envSwitch') }}</Button>
      </template>
    </div>
    <section v-if="backupReview" class="result">
      <strong>{{ t('backupAction_' + backupReview.selection.action) }} · {{ t('backupMode_' + backupReview.impact.mode) }}</strong>
      <small>{{ backupReview.selection.directory?.path ?? backupHistory?.path }}</small>
      <p v-if="backupReview.selection.mode === 'incremental' && backupReview.impact.mode === 'full'">{{ t('backupFirstCopy') }}</p>
      <p v-if="backupReview.impact.recheck">{{ t('backupRecheckHint') }}</p>
      <p v-else-if="backupReview.selection.action === 'restore'">{{ t('backupNewRoot') }}</p>
      <p v-if="backupReview.impact.mode === 'database'">{{ t('backupMetadataOnly') }}</p>
      <p v-if="backupReview.impact.asset_count || backupReview.impact.file_count || backupReview.impact.total_bytes">
        {{ t('storageScope', { count: backupReview.impact.asset_count, files: backupReview.impact.file_count, size: formatStorageCapacity(backupReview.impact.total_bytes) }) }}
      </p>
      <p v-if="backupReview.impact.shared_count">{{ t('backupShared', { count: backupReview.impact.shared_count }) }}</p>
      <p v-for="blockerKey in backupReview.impact.blockers" :key="blockerKey" role="alert">{{ t('storageBlock_' + blockerKey) }}</p>
      <small v-for="missingFileName in backupReview.impact.missing" :key="missingFileName">{{ missingFileName }}</small>
      <Button :disabled="isBackupBusy || !backupReview.impact.confirmation" :variant="backupReview.selection.action === 'backup_delete' ? 'destructive' : 'primary'"
        @click="confirmBackupAction">{{ backupReview.impact.recheck ? t('backupRecheck') : t('backupAction_' + backupReview.selection.action) }}</Button>
      <Button variant="secondary" :disabled="isBackupBusy" @click="backupReview = undefined">{{ t('cancel') }}</Button>
    </section>
    <template v-else>
      <SettingGroup :title="t('backupLocation')">
        <p v-if="isRecoveryOnly">{{ t('backupRecoveryHint') }}</p>
        <template #actions>
          <Button size="sm" variant="secondary" :disabled="isBackupBusy || isRunning || hasRetentionChanges || (!isRecoveryOnly && !backupHistory)" @click="selectBackupDirectory">{{ t(backupHistory?.path ? 'storageChange' : 'importChooseFolder') }}</Button>
        </template>
        <template v-if="backupHistory?.path">
          <StorageDirectoryPath :directory-path="backupHistory.path" />
          <small v-if="!backupHistory.online" role="alert">{{ t('storageStatus_offline') }}</small>
          <small v-else-if="isBackupOnAssetVolume">{{ t('backupSameVolume') }}</small>
          <small v-if="backupHistory.versions.length">{{ t('storageLatestBackup', { date: new Date(backupHistory.versions[0].created_at_utc).toLocaleString(locale) }) }}</small>
          <div v-if="backupHistory.file_bytes != null" class="ap-line">{{ t('backupFileUsage') }}<output>{{ formatStorageCapacity(backupHistory.file_bytes) }}</output></div>
        </template>
        <small v-else>{{ t('backupDirectoryHelp') }}</small>
      </SettingGroup>
      <template v-if="backupHistory?.online && !isRecoveryOnly">
        <FormItem id="backup-includes-files" v-slot="{ control: filesControl }" size="compact" :label="t('backupFiles')">
          <Switch v-bind="filesControl" v-model="shouldIncludeFiles" />
        </FormItem>
        <small v-if="!shouldIncludeFiles">{{ t('backupMetadataOnly') }}</small>
        <Button :disabled="isBackupBusy || isRunning || hasRetentionChanges" @click="inspectBackupAction({ action: 'backup', mode: shouldIncludeFiles ? 'incremental' : 'database' })">{{ t('backupNow') }}</Button>
        <SettingGroup :title="t('backupRetention')">
          <FormItem id="backup-clean" v-slot="{ control: cleanupControl }" size="compact" :tooltip="t('backupCleanHelp')" :label="t('backupAutoClean')">
            <Switch v-bind="cleanupControl" v-model="shouldAutoClean" :disabled="isBackupBusy || isRunning" />
          </FormItem>
          <FormItem v-if="shouldAutoClean" id="backup-keep" v-slot="{ control: keepControl }" :label="t('backupKeep')">
            <NumberField v-model="retainedVersionCount" :min="1" :max="2147483647" :disabled="isBackupBusy || isRunning"><NumberFieldInput v-bind="keepControl" /></NumberField>
          </FormItem>
          <Button v-if="hasRetentionChanges" variant="secondary" :disabled="!isRetentionCountValid || isBackupBusy || isRunning"
            @click="saveBackupRetention">{{ t('save') }}</Button>
        </SettingGroup>
      </template>
      <SettingGroup :title="t('backupHistory')">
        <template #actions>
          <Button size="icon" variant="muted-textonly" :aria-label="t('refresh')" icon="icon-[lucide--refresh-cw]" :disabled="isBackupBusy || hasRetentionChanges"
            @click="refreshBackupStatus" />
        </template>
        <p v-if="backupHistory && !backupHistory.versions.length">{{ t('backupEmpty') }}</p>
        <article v-for="version in backupHistory?.versions" :key="version.id">
          <span>{{ new Date(version.created_at_utc).toLocaleString(locale) }}</span>
          <small>{{ t('backupMode_' + version.mode) }} · {{ formatStorageCapacity(version.copied_bytes) }}</small>
          <div>
            <Button size="sm" variant="secondary" :disabled="!backupHistory?.online || isBackupBusy || isRunning || hasRetentionChanges"
              @click="inspectBackupAction({ action: 'restore', version_id: version.id })">{{ t('backupRestoreTo') }}</Button>
            <Button v-if="!isRecoveryOnly" size="sm" variant="muted-textonly" :disabled="!backupHistory?.online || isBackupBusy || isRunning || hasRetentionChanges"
              @click="inspectBackupAction({ action: 'backup_delete', version_id: version.id })">{{ t('backupAction_backup_delete') }}</Button>
          </div>
        </article>
      </SettingGroup>
      <ResourceNavigationRow v-if="!isRecoveryOnly && backupHistory && !isRunning && !hasRetentionChanges" :title="t('backupOther')" @click="choosePreviousBackupFolder" />
    </template>
  </FormLayout>
</template>

<style scoped>
article, .result { display: grid; gap: .5rem; padding-block: .625rem; }
article + article, .result { border-top: 1px solid var(--border); }
small { color: var(--muted-foreground); }
p, small { overflow-wrap: anywhere; user-select: text; }
[role="alert"] { color: var(--destructive); }
</style>
