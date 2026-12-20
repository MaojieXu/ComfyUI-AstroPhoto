<script setup lang="ts">
import { computed } from 'vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import type { OrganizationGroup } from '../../components/OrganizationTree.vue'
import type { Project } from '../model/projects'
import { useProjectText } from '../model/messages'

const props = defineProps<{ group: OrganizationGroup; project: Project }>()
const { t, common, locale } = useProjectText()
const root = computed(() => props.group.key.startsWith('project/'))
function date(value: string) {
  return new Date(value).toLocaleDateString(locale.value)
}
</script>

<template>
  <div class="p-3 text-xs wrap-anywhere">
    <strong class="text-sm">{{ group.label }}</strong>
    <p v-if="!root || project.notes" class="mt-1 line-clamp-3 text-muted-foreground">{{ root ? project.notes : project.name }}</p>
    <ResourceDetailFields class="border-t border-border pt-2" :items="root ? [
      { label: common('resourceSort_asset_count'), value: project.asset_count },
      { label: t('createdLabel'), value: date(project.created_at_utc) },
      { label: t('updatedLabel'), value: date(project.updated_at_utc) },
    ] : [
      { label: t('direct'), value: group.count },
      { label: t('children'), value: group.children?.length ?? 0 },
    ]" />
  </div>
</template>
