<script setup lang="ts">
import { computed, ref } from 'vue'
import ResourceFilterMenu from '@/shared/components/ResourceFilterMenu.vue'
import { Button, DropdownMenuItem, Input, menuItemClass } from '@/shared/ui'
import { useProjectText } from '../model/messages'
import type { ProjectFilters } from '../model/projects'

defineProps<{ disabled: boolean }>()
const filters = defineModel<ProjectFilters>({ required: true })
const open = defineModel<boolean>('open', { required: true })
const { t, common, locale } = useProjectText()
const dates = ['created', 'updated'] as const
const current = ref<typeof dates[number]>('created')
const from = ref('')
const before = ref('')
const custom = ref(false)
const invalid = computed(() => !!from.value && !!before.value && from.value >= before.value)
const sections = computed(() => [
  ...dates.map(key => ({ key, label: t(key + 'Label') })),
  { key: 'membership', separator: true, label: t('contents'), single: true, clear: () => membership(),
    options: [true, false].map(value => ({ label: t(value ? 'populated' : 'empty'),
      checked: filters.value.has_assets === value, toggle: () => membership(value) })) },
])
function membership(has_assets?: boolean) {
  filters.value = { ...filters.value, has_assets }
  open.value = false
}
function range(key: typeof dates[number], start?: Date, end?: Date) {
  filters.value = { ...filters.value, [key + '_from']: start?.toISOString(), [key + '_before']: end?.toISOString() }
  open.value = false
}
function format(value?: string) {
  return value ? new Date(value).toLocaleString(locale.value, { dateStyle: 'short', timeStyle: 'short' }) : '…'
}
const tags = computed(() => {
  const result = []
  for (const key of dates) {
    const start = filters.value[`${key}_from`]
    const end = filters.value[`${key}_before`]
    if (start || end) result.push({ key, label: t(key + 'Label') + ' · ' + format(start) + ' – ' + format(end), remove: () => range(key) })
  }
  if (filters.value.has_assets !== undefined) result.push({ key: 'membership',
    label: t(filters.value.has_assets ? 'populated' : 'empty'), remove: () => membership() })
  return result
})
defineExpose({ tags })
function local(value?: string) {
  if (!value) return ''
  const d = new Date(value)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
function prepare(key: string) {
  if (key !== 'created' && key !== 'updated') return
  current.value = key
  custom.value = false
  from.value = local(filters.value[`${key}_from`])
  before.value = local(filters.value[`${key}_before`])
}
function recent(days: number) {
  const now = new Date()
  const year = now.getFullYear()
  if (!days) return range(current.value, new Date(year, 0, 1), new Date(year + 1, 0, 1))
  const end = new Date(year, now.getMonth(), now.getDate() + 1)
  const start = new Date(end)
  start.setDate(end.getDate() - days)
  range(current.value, start, end)
}
function apply() {
  if (!invalid.value && (from.value || before.value))
    range(current.value, from.value ? new Date(from.value) : undefined, before.value ? new Date(before.value) : undefined)
}
</script>

<template>
  <ResourceFilterMenu v-model:open="open" :label="t('filterProjects')" :sections :tags :disabled @section="prepare" @reset="filters = {}">
    <template #default>
      <DropdownMenuItem :class="menuItemClass" @select="range(current)">{{ common('resourceAny') }}</DropdownMenuItem>
      <DropdownMenuItem v-for="days in [1, 7, 30, 0]" :key="days" :class="menuItemClass" @select="recent(days)">
        {{ days ? common(days === 1 ? 'assetToday' : 'assetLast' + days) : t('thisYear') }}
      </DropdownMenuItem>
      <DropdownMenuItem :class="menuItemClass" @select.prevent="custom = !custom">{{ common('assetCustomTime') }}</DropdownMenuItem>
      <form v-if="custom" class="grid gap-2 p-2" @submit.prevent="apply" @keydown="e => { if (!['Escape', 'Tab'].includes(e.key)) e.stopPropagation() }">
        <label>{{ common('assetSince') }}<Input v-model="from" type="datetime-local" /></label>
        <label>{{ common('assetUntil') }}<Input v-model="before" type="datetime-local" /></label>
        <small v-if="invalid" role="alert">{{ common('invalidCaptureRange') }}</small>
        <Button size="sm" type="submit" :disabled="invalid || (!from && !before)">{{ common('assetApply') }}</Button>
      </form>
    </template>
  </ResourceFilterMenu>
</template>
