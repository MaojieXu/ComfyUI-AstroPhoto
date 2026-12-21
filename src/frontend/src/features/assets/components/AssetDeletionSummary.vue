<script setup lang="ts">
import { deletionBlocker } from '@/runtime/feedback'
import { useI18n } from 'vue-i18n'
import type { AssetDeletionImpact } from '@/api/media/mediaTypes'

const props = defineProps<{ impact: AssetDeletionImpact }>()
const { t } = useI18n({ useScope: 'global' })
const { t: label } = useI18n({
  useScope: 'local',
  messages: {
    en: {
      results: 'Derived assets that will lose their source link ({count})',
      incomplete: 'Too many references to show the full list. Deletion is blocked.',
    },
    zh: {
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
  <template v-if="impact.references.length">
    <p>{{ label('results', { count: impact.references.length }) }}</p>
    <ul><li v-for="item in impact.references" :key="item.id">{{ item.name }} · #{{ item.id }}</li></ul>
  </template>
</template>

<style scoped>
p, ul { margin: 0; }
ul { padding-inline-start: 1.25rem; }
</style>
