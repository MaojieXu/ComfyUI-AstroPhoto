<script setup lang="ts">
import { computed, onScopeDispose, ref, watch, type Component } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Field } from '@/contracts/nodeEditor'
import { isRecord } from '@/api/errors'
import { createMediaService } from '@/api/media/mediaService'
import type { ImportOperationReceipt } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import { formatSize } from '@/shared/formatSize'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import NodeFileSelection from './NodeFileSelection.vue'

const props = defineProps<{
  fields: Field[]; revision: number; task?: number; upstream?: string
  sourcePreparation?: 'preparing' | 'ready' | 'disk_full' | 'cache_limit' | 'unavailable'
  sourceCapacity?: { requiredBytes: number; availableBytes: number }
  owner: ReturnType<typeof useRuntimeStatus>; sync: ReturnType<typeof useRuntimeSync>
  sourcePicker: Component; importSettings: Component; taskDetail: Component
  loadResourceMembers(inputPort: string, signal: AbortSignal): Promise<string[]>
  write(id: string, value: unknown): void
}>()
const { t } = useI18n()
const isImportSettingsOpen = ref(false)
const isTaskDetailOpen = ref(false)
const catalog = computed(() => props.fields.find(resourceField => resourceField.kind.endsWith('-catalog')))
const importName = computed(() => {
  try {
    const parsedSettings: unknown = JSON.parse(String(catalog.value?.value || '{}'))
    if (isRecord(parsedSettings)) {
      const catalogSettings = isRecord(parsedSettings.catalog) ? parsedSettings.catalog : parsedSettings
      if (typeof catalogSettings.name === 'string') return catalogSettings.name
    }
  } catch { /* The editor can replace malformed settings. */ }
  return ''
})
const task = props.sync.observe<ImportOperationReceipt>('library', (storageTarget, signal) =>
  createMediaService(props.owner.client, storageTarget).importReceipt(props.task!, undefined, signal), { capability: 'tasks' })
const receipt = computed(() => {
  const taskState = task.state.value
  const row = 'data' in taskState ? taskState.data : undefined
  return row?.operation_id === props.task ? row : undefined
})
watch(() => props.task, taskId => {
  task.setVisible(taskId !== undefined)
  if (taskId !== undefined) task.refresh()
}, { immediate: true })
watch(receipt, (importReceipt, _, cleanup) => {
  if (importReceipt?.status === 'queued' || importReceipt?.status === 'running') {
    const timer = setTimeout(task.refresh, 2500)
    cleanup(() => clearTimeout(timer))
  }
})
onScopeDispose(task.dispose)
</script>

<template>
  <section class="astrophoto-ui resource-stack" @pointerdown.stop @wheel.stop @keydown.stop>
    <template v-for="resourceField in fields" :key="resourceField.id">
      <component :is="sourcePicker" v-if="resourceField.kind === 'matrix-source' || resourceField.kind === 'file-source' || resourceField.kind === 'folder-source'" :owner :sync
        :matrix-only="resourceField.kind === 'matrix-source'" :folder="resourceField.kind === 'folder-source'" :value="resourceField.value" :disabled="resourceField.disabled" @select="(selectedSource: string) => write(resourceField.id, selectedSource)" />
      <NodeFileSelection v-else-if="resourceField.kind === 'member' || resourceField.kind === 'members'" :field="resourceField" :revision
        :load-resource-members="loadResourceMembers" @select="fileSelection => write(resourceField.id, fileSelection)" />
      <template v-else>
        <small>{{ upstream || t('nodeConnectSource') }}</small>
        <div class="resource-actions">
          <small>{{ importName || t('nodeImportSettings') }}</small>
          <Button size="sm" variant="secondary" :disabled="resourceField.disabled" @click="isImportSettingsOpen = true">{{ t('edit') }}</Button>
        </div>
        <component :is="importSettings" v-if="isImportSettingsOpen" :owner :sync :value="resourceField.value" :disabled="resourceField.disabled"
          :is-folder-import="resourceField.kind === 'folder-catalog'" @save="(savedSettings: string) => write(resourceField.id, savedSettings)" @close="isImportSettingsOpen = false" />
      </template>
    </template>
    <small v-if="sourcePreparation === 'preparing'">{{ t('taskPreparing') }}</small>
    <small v-else-if="sourcePreparation === 'disk_full' || sourcePreparation === 'cache_limit'" role="alert">
      {{ t(sourcePreparation === 'cache_limit' ? 'nodeCacheLimit' : 'diskFull') }}
      <span v-if="sourceCapacity">{{ t('nodeCacheCapacity', { required: formatSize(sourceCapacity.requiredBytes), available: formatSize(sourceCapacity.availableBytes) }) }}</span>
    </small>
    <small v-else-if="sourcePreparation === 'unavailable'" role="alert">{{ t('nodeSourceUnavailable') }}</small>
    <Button v-if="props.task" size="sm" variant="secondary" :disabled="!receipt" @click="isTaskDetailOpen = true">
      {{ t('operation_import') }} #{{ props.task }} · {{ receipt ? t('operationStatus_' + receipt.status) : t('loadingTasks') }}
    </Button>
    <small v-if="task.state.value.phase === 'failed'" role="alert">{{ t('taskReadFailed') }}</small>
    <Teleport v-if="props.task" to="body">
      <div class="astrophoto-ui">
        <component :is="taskDetail" :selected="isTaskDetailOpen ? receipt : undefined" :receipt
          :busy="false" @close="isTaskDetailOpen = false" @refresh="task.refresh()" />
      </div>
    </Teleport>
  </section>
</template>

<style>
.astrophoto-ui .resource-stack, .astrophoto-ui.resource-stack { display: grid; gap: .375rem; min-width: 0; }
.astrophoto-ui .resource-actions { display: flex; flex-wrap: wrap; gap: .375rem; align-items: center; }
</style>
