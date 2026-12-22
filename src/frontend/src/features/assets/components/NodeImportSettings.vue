<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { isRecord } from '@/api/errors'
import type { ImportPlan, MediaType, Role } from '@/api/media/mediaTypes'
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
const roles: [Role, ...Role[]] = props.folder ? ['intermediate', 'result'] : ['result', 'intermediate', 'master']
form.role = roles[0]
try {
  const value: unknown = props.value ? JSON.parse(String(props.value)) : { catalog: {} }
  if (!isRecord(value) || !isRecord(value.catalog)) throw new Error()
  const saved = value.catalog
  if ('asset_type' in saved || 'kind' in saved || 'master_type' in saved) throw new Error()
  const role = 'role' in saved ? roles.find(item => item === saved.role) : roles[0]
  if (!role) throw new Error()
  loadFields({ ...saved, role } as ImportPlan['initial_values'])
  form.name = typeof saved.name === 'string' ? saved.name : ''
} catch { error.value = t('nodeImportSettingsReset') }

function save() {
  if (props.disabled || !form.name.trim()) return
  try {
    if (!roles.some(role => role === form.role)) throw new Error()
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
      <AssetImportDetails :flow="form" :equipment-options="options" :planned-asset-count="1" :checking="disabled" :node-roles="roles" />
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
