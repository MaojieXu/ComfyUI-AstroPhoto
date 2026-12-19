<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import FilterDropdown from '@/shared/components/comfyui/FilterDropdown.vue'
import PreviewDirectory from '../preview/PreviewDirectory.vue'
import { purposes, samples } from '../preview/resources'
import { byName, folder, reference } from '../preview/resourceTree'

const { t, locale } = useI18n()
const order = ref<'original' | 'name' | 'captured'>('original')
const direction = ref<'asc' | 'desc'>('asc')
const calibration = samples.filter(item => item.calibration)
const cameras = ref<Record<string, boolean>>(Object.fromEntries(
  calibration.flatMap(item => item.camera ? [[item.camera, true]] : []),
))
const items = computed(() => purposes.flatMap(purpose => {
  const rows = calibration.filter(item => item.calibration === purpose && item.camera && cameras.value[item.camera])
  if (!rows.length) return []
  const groups = ['image', 'sequence'].flatMap(media => {
    const key = purpose + '/' + media
    const children = rows.filter(item => item.media === media).map(item => ({
      ...reference(key, item), label: item.name + ' · ' + item.camera,
    }))
    return children.length ? [folder(key, t(media === 'image' ? 'masters' : 'rawFrames'),
      byName(children, order.value, locale.value, direction.value), children.length)] : []
  })
  return [folder(purpose, t(purpose), groups, rows.length)]
}))
</script>

<template>
  <PreviewDirectory
    v-model:order="order" v-model:direction="direction" :title="t('calibration')" :placeholder="t('findCalibration')"
    :items="items" :initial="['Dark', 'Dark/image']"
  >
    <template #filter>
      <FilterDropdown v-model="cameras" :label="t('camera')" />
    </template>
  </PreviewDirectory>
</template>
