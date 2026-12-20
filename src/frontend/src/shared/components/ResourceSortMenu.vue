<script setup lang="ts" generic="S extends 'original' | 'created' | 'updated' | 'captured' | 'name' | 'asset_count' | 'exposure_s' | 'gain' | 'temperature_c'">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Menu, MenuRadioGroup } from '@/shared/ui'

const props = defineProps<{ disabled?: boolean; fields: readonly S[] }>()
const sort = defineModel<S>('sort', { required: true })
const direction = defineModel<'asc' | 'desc'>('direction', { required: true })
const { t } = useI18n()
const fields = computed(() => props.fields
  .map(value => ({ value, label: t(value === 'original' ? 'originalOrder' : 'resourceSort_' + value) })))
const directions = computed(() => sort.value === 'name'
  ? [{ value: 'asc', label: 'A → Z' }, { value: 'desc', label: 'Z → A' }]
  : ['exposure_s', 'gain', 'temperature_c'].includes(sort.value)
    ? [{ value: 'desc', label: t('numericDesc') }, { value: 'asc', label: t('numericAsc') }]
  : sort.value === 'asset_count'
    ? [{ value: 'desc', label: t('mostAssets') }, { value: 'asc', label: t('fewestAssets') }]
    : [{ value: 'desc', label: t('newest') }, { value: 'asc', label: t('oldest') }])

function change(value: string) {
  const field = fields.value.find(item => item.value === value)
  if (!field || field.value === sort.value) return
  sort.value = field.value
  direction.value = field.value === 'name' ? 'asc' : 'desc'
}
</script>

<template>
  <Menu>
    <template #trigger>
      <Button :disabled variant="secondary" size="icon" :aria-label="t('sort')" :title="t('sort')" icon="icon-[lucide--settings-2]" />
    </template>
    <div v-if="fields.length > 1" class="group-label">{{ t('resourceSortBy') }}</div>
    <MenuRadioGroup v-if="fields.length > 1" :model-value="sort" :options="fields" @update:model-value="change" />
    <div v-if="sort !== 'original' && fields.length > 1" class="group-label direction">{{ t('resourceSortDirection') }}</div>
    <MenuRadioGroup v-if="sort !== 'original'" :model-value="direction" :options="directions" @update:model-value="direction = $event === 'asc' ? 'asc' : 'desc'" />
  </Menu>
</template>

<style scoped>
.group-label { font-size: .75rem; color: var(--muted-foreground); padding: .375rem .75rem; }
.direction { border-top: 1px solid var(--border); margin-top: .25rem; }
</style>
