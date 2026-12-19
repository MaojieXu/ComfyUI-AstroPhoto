<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import FilterDropdown from '@/shared/components/comfyui/FilterDropdown.vue'
import PreviewDirectory from '../preview/PreviewDirectory.vue'
import { resolveSamples, samples, sessions } from '../preview/resources'
import { folder, reference, type PreviewEntry } from '../preview/resourceTree'

const { t, locale } = useI18n()
const order = ref<'original' | 'name' | 'captured'>('captured')
const direction = ref<'asc' | 'desc'>('desc')
const dates = ref<Record<string, boolean>>(Object.fromEntries([
  ...sessions.map(session => [session.date, true]), ['unassigned', true],
]))
const unused = samples.filter(item => !sessions.some(session => session.assets.includes(item.id)))
const items = computed(() => {
  const months = new Map<string, PreviewEntry[]>()
  const ordered = direction.value === 'asc' ? [...sessions].reverse() : sessions
  for (const session of ordered) {
    if (!dates.value[session.date]) continue
    const month = session.date.slice(0, 7)
    const rows = months.get(month) ?? []
    rows.push(folder(session.id, session.date.slice(5) + ' · ' + session.target,
      resolveSamples(session.assets).map(item => reference(session.id, item))))
    months.set(month, rows)
  }
  const format = new Intl.DateTimeFormat(locale.value, { year: 'numeric', month: 'long', timeZone: 'UTC' })
  const result = [...months].map(([month, rows]) => folder(month, format.format(new Date(month + '-01')), rows))
  if (dates.value.unassigned) {
    result.push(folder('unassigned', t('unassigned'), unused.map(item => reference('unassigned', item)), unused.length))
  }
  return result
})
</script>

<template>
  <PreviewDirectory
    v-model:order="order" v-model:direction="direction" date-order :title="t('sessions')" :placeholder="t('findSession')"
    :items="items" :initial="['2026-10', '2026-09', 'night3']"
  >
    <template #filter>
      <FilterDropdown v-model="dates" :filter-labels="{ unassigned: t('unassigned') }" :label="t('dates')" />
    </template>
  </PreviewDirectory>
</template>
