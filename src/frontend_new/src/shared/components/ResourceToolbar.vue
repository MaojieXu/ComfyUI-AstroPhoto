<script setup lang="ts">
import { useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { SearchInput } from '@/shared/ui'
import SidebarTopArea from './comfyui/SidebarTopArea.vue'

defineProps<{ placeholder: string, disabled?: boolean }>()
const query = defineModel<string>('query', { required: true })
const emit = defineEmits<{ search: [value: string] }>()
const { t } = useI18n()
const field = useTemplateRef('field')
defineExpose({ focus: () => field.value?.focus() })
</script>

<template>
  <SidebarTopArea class="ap-toolbar">
    <SearchInput
      ref="field"
      v-model="query"
      size="md"
      :disabled
      :accessible-label="placeholder"
      :placeholder
      :clear-label="t('clear')"
      @search="emit('search', $event)"
    />
    <template #actions>
      <slot name="filter" />
      <slot name="sort" />
      <slot name="add" />
    </template>
  </SidebarTopArea>
</template>
