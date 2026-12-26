<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { OperationSummaryResponse } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import AssetsListItem from './comfyui/AssetsListItem.vue'

const { operation, busy, canDismiss } = defineProps<{ operation: OperationSummaryResponse; busy: boolean; canDismiss?: boolean }>()
const emit = defineEmits<{ open: []; cancel: []; dismiss: [] }>()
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
  if (!isActive.value || !operation.total) return
  const completedCount = operation.kind === 'import' ? operation.prepared ?? operation.processed : operation.processed
  return { done: completedCount, total: operation.total }
})
const taskSummary = computed(() => {
  if (operation.kind === 'import') {
    if (taskProgress.value) {
      const preparedCount = t(operation.media_type === 'sequence' ? 'taskPreparedFrames' : 'taskPreparedFiles', taskProgress.value)
      return operation.status === 'running' && operation.phase !== 'publishing' && !operation.cancel_requested
        ? preparedCount : taskStatus.value + ' · ' + preparedCount
    }
    if (operation.status === 'completed' && operation.media_type === 'sequence' && operation.imported === 1 && operation.total != null)
      return t('taskImportedSequence', { total: operation.total })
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
      <Button v-else-if="operation.cancellable && operation.kind === 'import'"
        type="button" class="relative mr-2" size="sm" variant="muted-textonly" :disabled="busy || operation.cancel_requested"
        @click="emit('cancel')">{{ t('cancel') }}</Button>
    </template>
  </AssetsListItem>
</template>
