<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import PreviewDirectory from '../../preview/PreviewDirectory.vue'
import { samples } from '../../preview/resources'
import { byName, folder, reference } from '../../preview/resourceTree'

const { t, locale } = useI18n()
const order = ref('original')
const media = ['sequence', 'image', 'video'] as const
const selected = ref('all')
const filters = ref<string[]>([])
const bands = [...new Set(samples.flatMap(row => row.filter ? [row.filter] : []))]
const menu = computed<MenuItem[]>(() => [
  ...['all', ...media].map(key => ({
    label: t(key), checked: selected.value === key,
    command: () => { selected.value = key },
  })),
  { separator: true },
  { label: t('filters'), items: [
    { label: t('allNodes'), checked: !filters.value.length, command: () => { filters.value = [] } },
    ...bands.map(band => ({
      label: band, checked: filters.value.includes(band),
      command: () => {
        filters.value = filters.value.includes(band)
          ? filters.value.filter(value => value !== band) : [...filters.value, band]
      },
    })),
  ] },
])
const items = computed(() => media.flatMap(kind => {
  if (selected.value !== 'all' && selected.value !== kind) return []
  const rows = samples.filter(item => item.media === kind
    && (!filters.value.length || (item.filter && filters.value.includes(item.filter))))
    .map(item => reference(kind, item, true))
  return rows.length ? [folder(kind, t(kind), byName(rows, order.value, locale.value), rows.length)] : []
}))
</script>

<template>
  <PreviewDirectory v-model:order="order" :title="t('assetLibrary')" :placeholder="t('search')" :items="items" :initial="['sequence']">
    <template #filter>
      <Menu :items="menu">
        <template #trigger>
          <Button size="icon" variant="secondary" icon="icon-[lucide--list-filter]" :aria-label="t('nodeFilter')" :title="t('nodeFilter')" />
        </template>
      </Menu>
    </template>
  </PreviewDirectory>
</template>
