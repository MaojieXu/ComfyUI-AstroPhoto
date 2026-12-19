<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import ResourceFilterMenu from '@/shared/components/ResourceFilterMenu.vue'
import { groups } from '../model/equipmentTree'
import type { Status } from '../model/types'

defineProps<{ disabled: boolean }>()
const open = defineModel<boolean>('open', { required: true })
const filters = defineModel<Record<string, boolean>>('filters', { required: true })
const status = defineModel<Status | 'all'>('status', { required: true })
const { t } = useI18n()
const all = computed(() => groups.every(group => filters.value[group]))
const selectAll = () => { filters.value = Object.fromEntries(groups.map(key => [key, true])) }
function toggle(group: typeof groups[number]) {
  const next = Object.fromEntries(groups.map(key => [key, all.value ? key === group
    : key === group ? !filters.value[key] : filters.value[key]]))
  if (Object.values(next).some(Boolean)) filters.value = next
  else selectAll()
}
const sections = computed(() => [
  { key: 'type', label: t('type'), clear: selectAll, options: groups.map(group => ({
    label: t(group), checked: !all.value && filters.value[group], toggle: () => toggle(group),
  })) },
  { key: 'status', label: t('gearStatusFilter'), single: true,
    options: (['all','active','inactive'] as const).map(value => ({
      label: t(value === 'all' ? 'anyStatus' : value), checked: status.value === value,
      toggle: () => { status.value = value },
    })) },
])
const tags = computed(() => [
  ...sections.value[0].options.filter(item => item.checked).map(item => ({ key: 'type', label: item.label, remove: item.toggle })),
  ...(status.value === 'active' ? [] : [{ key: 'status', label: t(status.value === 'all' ? 'anyStatus' : 'inactive'),
    remove: () => { status.value = 'active' } }]),
])
function clear() {
  selectAll()
  status.value = 'active'
}
defineExpose({ tags })
</script>

<template>
  <ResourceFilterMenu v-model:open="open" :disabled :sections :tags :label="t('gearFilter')" @reset="clear" />
</template>
