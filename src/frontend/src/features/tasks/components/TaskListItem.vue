<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { OperationSummaryResponse } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import { formatSize } from '@/shared/formatSize'
import AssetsListItem from './comfyui/AssetsListItem.vue'
import { getTaskProgressCount } from '../model/task'

const { operation, busy, canDismiss } = defineProps<{ operation: OperationSummaryResponse; busy: boolean; canDismiss?: boolean }>()
const emit = defineEmits<{ open: []; cancel: []; dismiss: []; continueImport: []; openStorage: [] }>()
const { t } = useI18n({ useScope: 'global' })
const isActive = computed(() => operation.status === 'queued' || operation.status === 'running')
const taskTitle = computed(() => operation.asset_name || t('operation_' + operation.kind))
const dismissLabel = computed(() => t('taskDismiss', { name: taskTitle.value, id: operation.operation_id }))
const taskStatus = computed(() => {
  if (isActive.value && operation.cancel_requested) return t('taskCancelling')
  if (operation.kind === 'import') {
    if (operation.status === 'unconfirmed') return t('taskVerifying')
    if (operation.status === 'running') return t(operation.phase === 'publishing' ? 'taskRegisteringAssets' : 'taskPreparing')
  }
  return t('operationStatus_' + operation.status)
})
// Follow ComfyUI's job-state icons in src/platform/queue/presentation/queueDisplay.ts.
const taskIcon = computed(() => {
  switch (operation.status) {
    case 'queued': return 'icon-[lucide--loader-circle] animate-spin'
    case 'running': return 'icon-[lucide--zap]'
    case 'completed': return 'icon-[lucide--check-check]'
    case 'paused': return 'icon-[lucide--circle-pause]'
    case 'cancelled': return 'icon-[lucide--circle-slash]'
    default: return 'icon-[lucide--alert-circle]'
  }
})
const taskProgress = computed(() => {
  if ((!isActive.value && operation.status !== 'paused') || !operation.total) return
  return { done: getTaskProgressCount(operation), total: operation.total }
})
const taskSummary = computed(() => {
  if (operation.wait_reason && !operation.cancel_requested) {
    const taskWaitReason = t('resourcesWait_' + operation.wait_reason)
    return operation.memory_deficit_bytes ? taskWaitReason + ' · ' + t('resourcesShortfall', { size: formatSize(operation.memory_deficit_bytes) }) : taskWaitReason
  }
  if (operation.kind === 'import') {
    if (taskProgress.value) {
      const preparedCount = t(operation.media_type === 'sequence' ? 'taskPreparedFrames' : 'taskPreparedFiles', taskProgress.value)
      return operation.status === 'running' && operation.phase !== 'publishing' && !operation.cancel_requested
        ? preparedCount : taskStatus.value + ' · ' + preparedCount
    }
    if (operation.status === 'completed' && operation.media_type === 'sequence' && operation.imported === 1 && operation.total != null)
      return t('taskImportedSequence', { total: operation.total })
    if (['completed', 'partial', 'failed'].includes(operation.status) && operation.media_type === 'sequence' && operation.imported != null)
      return t('taskImportedSequences', { done: operation.imported, failed: operation.unsuccessful ?? 0 })
    if (['completed', 'partial', 'failed'].includes(operation.status) && operation.media_type === 'image' && operation.imported != null)
      return t('taskImportedImages', { done: operation.imported, failed: operation.unsuccessful ?? 0 })
    if (operation.imported != null) return taskStatus.value
  }
  return operation.total ? taskStatus.value + ' · ' + operation.processed + ' / ' + operation.total : taskStatus.value
})
</script>

<template>
  <AssetsListItem :icon-name="taskIcon" :primary-text="taskTitle" :secondary-text="taskSummary"
    :operation-id="operation.operation_id" :is-running="operation.status === 'running'" :progress="taskProgress"
    :has-error="!!operation.error || operation.status === 'failed'" @open="emit('open')">
    <template #actions>
      <Button v-if="canDismiss" type="button" class="relative mr-2" size="icon" variant="muted-textonly"
        icon="icon-[lucide--x]" :aria-label="dismissLabel" :title="dismissLabel" :disabled="busy" @click="emit('dismiss')" />
      <Button v-else-if="operation.cancellable && operation.kind !== 'export' && !operation.can_resume"
        type="button" class="relative mr-2" size="sm" variant="muted-textonly" :disabled="busy || operation.cancel_requested"
        @click="emit('cancel')">{{ t('cancel') }}</Button>
    </template>
  </AssetsListItem>
  <li v-if="operation.can_resume" class="paused-actions">
    <small>{{ t('storagePaused', { name: operation.location_name }) }}</small>
    <Button size="sm" variant="muted-textonly" @click="emit('openStorage')">{{ t('storageTitle') }}</Button>
    <Button size="sm" variant="muted-textonly" :disabled="busy" @click="emit('cancel')">{{ t('cancel') }}</Button>
    <Button size="sm" variant="secondary" :disabled="busy" @click="emit('continueImport')">
      {{ t(operation.requires_selection ? 'storageReselect' : 'storageContinue') }}
    </Button>
  </li>
</template>

<style scoped>
.paused-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: .25rem; padding: .25rem .5rem .5rem; }
small { flex-basis: 100%; overflow-wrap: anywhere; color: var(--muted-foreground); }
</style>
