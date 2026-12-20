<script setup lang="ts">
import { deletionBlocker } from '@/runtime/feedback'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { AssetDeletionImpact } from '@/api/media/mediaTypes'

const props = defineProps<{ impact: AssetDeletionImpact }>()
const projects = computed(() => props.impact.references.filter(item => item.relation === 'project'))
const results = computed(() => props.impact.references.filter(item => item.relation === 'derived_result'))
const { t } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({
  useScope: 'local',
  messages: {
    en: {
      projects: 'Project locations to remove ({count})',
      results: 'Derived assets that will lose their source link ({count})',
      incomplete: 'Too many references to show the full list. Deletion is blocked.',
    },
    zh: {
      projects: '将移除的项目位置（{count}）',
      results: '将失去来源链接的派生素材（{count}）',
      incomplete: '引用过多，无法显示完整清单，已阻止删除。',
    },
  },
})
</script>

<template>
  <p>{{ t('deleteImpactSummary', { files: impact.managed_file_count, bytes: impact.estimated_bytes }) }}</p>
  <ul v-if="impact.blockers.length" role="alert">
    <li v-for="blocker in impact.blockers" :key="blocker">{{ blocker === 'reference_limit_exceeded' ? label('incomplete') : t(deletionBlocker(blocker)) }}</li>
  </ul>
  <template v-if="projects.length">
    <p>{{ label('projects', { count: projects.length }) }}</p>
    <ul>
      <li v-for="item in projects" :key="item.reference_id">{{ [item.name, ...item.folder_path].join(' / ') }}</li>
    </ul>
  </template>
  <template v-if="results.length">
    <p>{{ label('results', { count: results.length }) }}</p>
    <ul><li v-for="item in results" :key="item.id">{{ item.name }} · #{{ item.id }}</li></ul>
  </template>
</template>

<style scoped>
p, ul { margin: 0; }
ul { padding-inline-start: 1.25rem; }
</style>
