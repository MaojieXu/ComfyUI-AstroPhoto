<script setup lang="ts">
import { computed, onScopeDispose, ref, watch, type Component } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Field } from '@/contracts/nodeEditor'
import { isRecord } from '@/api/errors'
import { mediaService } from '@/api/media/mediaService'
import type { ImportOperationReceipt } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import NodeFileSelection from './NodeFileSelection.vue'

const props = defineProps<{
  fields: Field[]; revision: number; task?: number; upstream?: string
  owner: ReturnType<typeof useRuntimeStatus>; sync: ReturnType<typeof useRuntimeSync>
  sourcePicker: Component; importSettings: Component; taskDetail: Component
  members(port: string, signal: AbortSignal): Promise<string[]>
  write(id: string, value: unknown): void
}>()
const { t } = useI18n()
const edit = ref(false)
const details = ref(false)
const unusedExportPath = ref('')
const catalog = computed(() => props.fields.find(field => field.kind.endsWith('-catalog')))
const importName = computed(() => {
  try {
    const value: unknown = JSON.parse(String(catalog.value?.value || '{}'))
    if (isRecord(value)) {
      const settings = isRecord(value.catalog) ? value.catalog : value
      if (typeof settings.name === 'string') return settings.name
    }
  } catch { /* The editor can replace malformed settings. */ }
  return ''
})
const task = props.sync.observe<ImportOperationReceipt>('library', (target, signal) =>
  mediaService(props.owner.client, target).importReceipt(props.task!, undefined, signal), { capability: 'tasks' })
const receipt = computed(() => {
  const value = task.state.value
  const row = 'data' in value ? value.data : undefined
  return row?.operation_id === props.task ? row : undefined
})
watch(() => props.task, value => {
  task.setVisible(value !== undefined)
  if (value !== undefined) task.refresh()
}, { immediate: true })
watch(receipt, (value, _, cleanup) => {
  if (value?.status === 'queued' || value?.status === 'running') {
    const timer = setTimeout(task.refresh, 2500)
    cleanup(() => clearTimeout(timer))
  }
})
onScopeDispose(task.dispose)
</script>

<template>
  <section class="astrophoto-ui resource-stack" @pointerdown.stop @wheel.stop @keydown.stop>
    <template v-for="field in fields" :key="field.id">
      <component :is="sourcePicker" v-if="field.kind === 'matrix-source' || field.kind === 'file-source' || field.kind === 'folder-source'" :owner :sync
        :matrix-only="field.kind === 'matrix-source'" :folder="field.kind === 'folder-source'" :value="field.value" :disabled="field.disabled" @select="(value: string) => write(field.id, value)" />
      <NodeFileSelection v-else-if="field.kind === 'member' || field.kind === 'members'" :field :revision :members @select="value => write(field.id, value)" />
      <template v-else>
        <small>{{ upstream || t('nodeConnectSource') }}</small>
        <div class="resource-actions">
          <small>{{ importName || t('nodeImportSettings') }}</small>
          <Button size="sm" variant="secondary" :disabled="field.disabled" @click="edit = true">{{ t('edit') }}</Button>
        </div>
        <component :is="importSettings" v-if="edit" :owner :sync :value="field.value" :disabled="field.disabled"
          :folder="field.kind === 'folder-catalog'" @save="(value: string) => write(field.id, value)" @close="edit = false" />
      </template>
    </template>
    <Button v-if="props.task" size="sm" variant="secondary" :disabled="!receipt" @click="details = true">
      {{ t('operation_import') }} #{{ props.task }} · {{ receipt ? t('operationStatus_' + receipt.status) : t('loadingTasks') }}
    </Button>
    <small v-if="task.state.value.phase === 'failed'" role="alert">{{ t('taskReadFailed') }}</small>
    <Teleport v-if="props.task" to="body">
      <div class="astrophoto-ui">
        <component :is="taskDetail" v-model:export-verification-path="unusedExportPath" :selected="details ? receipt : undefined" :receipt
          :busy="false" :can-verify-export="false" @close="details = false" @refresh="task.refresh()" />
      </div>
    </Teleport>
  </section>
</template>

<style>
.astrophoto-ui .resource-stack, .astrophoto-ui.resource-stack { display: grid; gap: .375rem; min-width: 0; }
.astrophoto-ui .resource-actions { display: flex; flex-wrap: wrap; gap: .375rem; align-items: center; }
</style>
