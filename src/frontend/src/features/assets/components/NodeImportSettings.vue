<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { isRecord } from '@/api/errors'
import type { ImportPlan, MediaType } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import type { Owner, Sync } from '../model/types'
import { useAssetImportDetails } from '../composables/useAssetImportDetails'
import { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import AssetImportDetails from './AssetImportDetails.vue'

const props = defineProps<{ owner: Owner; sync: Sync; folder: boolean; value: unknown; disabled: boolean }>()
const emit = defineEmits<{ save: [value: string]; close: [] }>()
const { t } = useI18n()
const error = ref('')
const mediaType = computed<MediaType>(() => props.folder ? 'sequence' : 'image')
const { fields, input, loadFields } = useAssetImportDetails(mediaType, shallowRef())
const form = reactive({ ...fields, mediaType, busy: false, pendingCommit: false, activeItems: [] })
const options = useAssetEquipmentOptions(props.owner, props.sync, shallowRef(true))
try {
  const value: unknown = JSON.parse(String(props.value || '{}'))
  const saved = isRecord(value) ? isRecord(value.catalog) ? value.catalog : value : {}
  const master = (saved.asset_type ?? saved.kind) === 'master_frame'
  const initial = {
    ...saved,
    frame_type: saved.frame_type ?? (master ? saved.master_type : undefined),
  } as ImportPlan['initial_values']
  loadFields(initial)
  form.name = typeof saved.name === 'string' ? saved.name : ''
  form.role = typeof saved.role === 'string' ? saved.role : props.folder ? 'capture' : master ? 'master' : 'result'
} catch { error.value = t('nodeImportSettingsInvalid') }

function save() {
  if (props.disabled || !form.name.trim()) return
  try {
    const data = input({ kind: 'host_paths', paths: [] }, false)
    const transportFields = new Set(['source', 'media_type', 'order', 'keep_duplicates'])
    const catalog = Object.fromEntries(Object.entries(data).filter(([key]) => !transportFields.has(key)))
    emit('save', JSON.stringify({ catalog: { ...catalog, name: form.name.trim() } }))
    emit('close')
  } catch { error.value = t('nodeImportSettingsInvalid') }
}
</script>

<template>
  <ResourceDialog open :title="t('nodeImportSettings')" @close="emit('close')">
      <AssetImportDetails :flow="form" :equipment-options="options" :planned-asset-count="1" :checking="disabled" node />
      <small v-if="error" role="alert">{{ error }}</small>
      <footer>
        <Button type="button" variant="secondary" @click="emit('close')">{{ t('cancel') }}</Button>
        <Button type="button" :disabled="disabled || !form.name.trim()" @click="save">{{ t('save') }}</Button>
      </footer>
  </ResourceDialog>
</template>

<style scoped>
footer { display: flex; justify-content: end; gap: .5rem; margin-top: .75rem; }
</style>
