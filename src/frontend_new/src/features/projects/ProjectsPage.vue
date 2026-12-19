<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import PreviewDirectory from '../preview/PreviewDirectory.vue'
import { projects, resolveSamples } from '../preview/resources'
import { byName, folder, reference } from '../preview/resourceTree'

const { t, locale } = useI18n()
const order = ref<'original' | 'name' | 'captured'>('original')
const direction = ref<'asc' | 'desc'>('asc')
const items = computed(() => byName(projects.map(project => {
  const inputs = project.id + '/inputs'
  const results = project.id + '/results'
  return folder(project.id, project.name, [
    folder(inputs, t('inputs'), resolveSamples(project.inputs).map(item => reference(inputs, item))),
    folder(project.id + '/workflows', t('workflows'), []),
    folder(results, t('Results'), resolveSamples(project.results).map(item => reference(results, item))),
  ])
}), order.value, locale.value, direction.value))
</script>

<template>
  <PreviewDirectory
    v-model:order="order" v-model:direction="direction" :title="t('projects')" :placeholder="t('findProjects')"
    :items="items" :initial="['sho', 'sho/inputs']"
  />
</template>
