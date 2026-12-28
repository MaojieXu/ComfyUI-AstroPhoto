<script setup lang="ts">
import { computed, reactive, ref, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { isRecord } from '@/api/errors'
import type { ImportPlanResponse, MediaType, Role } from '@/api/media/mediaTypes'
import { Button } from '@/shared/ui'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import type { Owner, Sync } from '../model/types'
import { useAssetImportDetails } from '../composables/useAssetImportDetails'
import { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import AssetImportDetails from './AssetImportDetails.vue'

const props = defineProps<{ owner: Owner; sync: Sync; isFolderImport: boolean; value: unknown; disabled: boolean }>()
const emit = defineEmits<{ save: [settingsJson: string]; close: [] }>()
const { t } = useI18n()
const settingsError = ref('')
const isEditingMetadata = ref(false)
const mediaType = computed<MediaType>(() => props.isFolderImport ? 'sequence' : 'image')
const { fields, buildImportInput, loadFields } = useAssetImportDetails(mediaType, shallowRef())
const settingsForm = reactive({ ...fields, mediaType, busy: false, pendingCommit: false, activeItems: [] })
const equipmentOptions = useAssetEquipmentOptions(props.owner, props.sync, shallowRef(true))
const roles: [Role, ...Role[]] = props.isFolderImport ? ['intermediate', 'result'] : ['result', 'intermediate', 'master']
settingsForm.role = roles[0]
try {
  const savedSettings: unknown = props.value ? JSON.parse(String(props.value)) : { catalog: {} }
  if (!isRecord(savedSettings) || !isRecord(savedSettings.catalog)) throw new Error()
  const saved = savedSettings.catalog
  if ('asset_type' in saved || 'kind' in saved || 'master_type' in saved) throw new Error()
  const role = 'role' in saved ? roles.find(allowedRole => allowedRole === saved.role) : roles[0]
  if (!role) throw new Error()
  loadFields({ ...saved, role } as ImportPlanResponse['initial_values'])
  settingsForm.name = typeof saved.name === 'string' ? saved.name : ''
} catch { settingsError.value = t('nodeImportSettingsReset') }

function save() {
  if (props.disabled || !settingsForm.name.trim()) return
  try {
    if (!roles.some(role => role === settingsForm.role)) throw new Error()
    const importInput = buildImportInput({ kind: 'host_paths', paths: [] }, false)
    const transportFields = new Set(['source', 'media_type', 'order', 'keep_duplicates'])
    const catalog = Object.fromEntries(Object.entries(importInput).filter(([key]) => !transportFields.has(key)))
    emit('save', JSON.stringify({ catalog: { ...catalog, name: settingsForm.name.trim() } }))
    emit('close')
  } catch { settingsError.value = t('nodeImportSettingsInvalid') }
}
</script>

<template>
  <ResourceDialog open :title="t('nodeImportSettings')" @close="emit('close')">
      <AssetImportDetails v-model:editing="isEditingMetadata" :flow="settingsForm" :equipment-options="equipmentOptions" :planned-asset-count="1" :checking="disabled" :node-roles="roles" />
      <small v-if="settingsError" role="alert">{{ settingsError }}</small>
      <footer v-if="!isEditingMetadata">
        <Button type="button" variant="secondary" @click="emit('close')">{{ t('cancel') }}</Button>
        <Button type="button" :disabled="disabled || !settingsForm.name.trim()" @click="save">{{ t('save') }}</Button>
      </footer>
  </ResourceDialog>
</template>

<style scoped>
footer { display: flex; justify-content: end; gap: .5rem; margin-top: .75rem; }
</style>
