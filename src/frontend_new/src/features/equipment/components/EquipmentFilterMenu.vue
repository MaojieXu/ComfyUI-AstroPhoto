<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import { groups } from '../model/equipmentTree'
import type { Status } from '../model/types'

defineProps<{ disabled: boolean }>()
const filters = defineModel<Record<string, boolean>>('filters', { required: true })
const status = defineModel<Status | 'all'>('status', { required: true })
const { t } = useI18n()
const all = computed(() => groups.every(group => filters.value[group]))
const selectAll = () => { filters.value = Object.fromEntries(groups.map(key => [key, true])) }
const items = computed<MenuItem[]>(() => [
  ...(['active', 'inactive', 'all'] as const).map(value => ({
    label: t(value === 'all' ? 'anyStatus' : value), checked: status.value === value,
    command: () => { status.value = value },
  })),
  { separator: true },
  { label: t('all'), checked: all.value, command: selectAll },
  ...groups.map(group => ({
    label: t(group), checked: !all.value && filters.value[group],
    command: () => {
      const next = Object.fromEntries(groups.map(key => [key, all.value ? key === group
        : key === group ? !filters.value[key] : filters.value[key]]))
      if (Object.values(next).some(Boolean)) filters.value = next
      else selectAll()
    },
  })),
])
</script>

<template>
  <Menu :items>
    <template #trigger>
      <Button :disabled variant="secondary" size="icon" :aria-label="t('type')" :title="t('type')" icon="icon-[lucide--list-filter]" />
    </template>
  </Menu>
</template>
