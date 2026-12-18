<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Menu, MenuRadioGroup, SearchInput } from '@/shared/ui'
import SidebarTopArea from './comfyui/SidebarTopArea.vue'

defineProps<{ placeholder: string, dateOrder?: boolean, disabled?: boolean }>()
const query = defineModel<string>('query', { required: true })
const order = defineModel<string>('order', { required: true })
const emit = defineEmits<{ search: [value: string] }>()
const { t } = useI18n()
const field = useTemplateRef('field')
defineExpose({ focus: () => field.value?.focus() })
const names = computed(() => [
  { value: 'original', label: t('originalOrder') },
  { value: 'alphabetical', label: t('alphabetical') },
])
const dates = computed(() => [
  { value: 'original', label: t('newest') },
  { value: 'oldest', label: t('oldest') },
])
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
      <Menu>
        <template #trigger>
          <Button :disabled variant="secondary" size="icon" :aria-label="t('sort')" :title="t('sort')" icon="icon-[lucide--settings-2]" />
        </template>
        <MenuRadioGroup v-model="order" :options="dateOrder ? dates : names" />
      </Menu>
      <slot name="add" />
    </template>
  </SidebarTopArea>
</template>
