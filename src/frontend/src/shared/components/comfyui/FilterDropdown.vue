<!-- Adapted 2026-12-17 from Comfy-Org/ComfyUI_frontend c62d747, src/components/common/FilterDropdown.vue (GPL-3.0). -->
<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { Button, Menu, type MenuItem } from '@/shared/ui'

const { filterLabels, label, disabled } = defineProps<{
  disabled?: boolean
  label?: string
  filterLabels?: Record<string, string>
}>()

const { t } = useI18n()
const filters = defineModel<Record<string, boolean>>({ required: true })
const allSelected = computed(() =>
  Object.values(filters.value).every((enabled) => enabled)
)
const items = computed<MenuItem[]>(() => [
  {
    label: t('allNodes'),
    checked: allSelected.value,
    command: () => {
      filters.value = Object.fromEntries(Object.keys(filters.value).map(key => [key, true]))
    }
  },
  ...Object.entries(filters.value).map(([filter, enabled]) => ({
    label: filterLabels?.[filter] ?? filter,
    checked: enabled && !allSelected.value,
    command: () => toggleCategory(filter)
  }))
])

function toggleCategory(category: string) {
  const next = { ...filters.value }
  if (allSelected.value) {
    for (const key of Object.keys(next)) next[key] = false
  }
  next[category] = !next[category]
  if (!Object.values(next).some(Boolean)) {
    for (const key of Object.keys(next)) next[key] = true
  }
  filters.value = next
}
</script>
<template>
  <Menu v-if="Object.keys(filters).length > 1" :items>
    <template #trigger>
      <Button
        size="icon"
        :disabled
        :variant="allSelected ? 'secondary' : 'primary'"
        :aria-label="label ?? t('nodeFilter')"
        :title="label ?? t('nodeFilter')"
        icon="icon-[lucide--list-filter]"
      />
    </template>
  </Menu>
</template>
