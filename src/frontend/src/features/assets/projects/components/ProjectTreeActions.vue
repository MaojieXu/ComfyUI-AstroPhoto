<script setup lang="ts">
import { Button, Menu, type MenuItem } from '@/shared/ui'
import { useProjectText } from '../model/messages'

defineProps<{ name: string; additions?: MenuItem[]; actions: MenuItem[] }>()
const emit = defineEmits<{ open: [value: boolean] }>()
const { t } = useProjectText()
</script>

<template>
  <span class="project-actions">
    <Menu v-if="additions" :items="additions" @update:open="emit('open', $event)">
      <template #trigger>
        <Button size="icon-sm" variant="muted-textonly" icon="icon-[lucide--plus]"
          :aria-label="t('addHere', { name })" :title="t('addHere', { name })" @keydown.stop @click.stop />
      </template>
    </Menu>
    <Menu :items="actions" @update:open="emit('open', $event)">
      <template #trigger>
        <Button size="icon-sm" variant="muted-textonly" icon="icon-[lucide--ellipsis]"
          :aria-label="t('more', { name })" :title="t('more', { name })" @keydown.stop @click.stop />
      </template>
    </Menu>
  </span>
</template>

<style scoped>
.project-actions { display: inline-flex; flex: none; }
@media (hover: hover) {
  .project-actions { opacity: 0; }
  [role="treeitem"]:is(:hover,:focus-within) .project-actions,
  .project-actions:has([aria-expanded="true"]) { opacity: 1; }
}
</style>
