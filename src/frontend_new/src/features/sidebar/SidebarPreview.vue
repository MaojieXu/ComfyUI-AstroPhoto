<script setup lang="ts">
import { ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  Button,
  Tab,
  TabList,
  TextTooltip,
  TooltipProvider,
} from '@/shared/ui'
import SidebarLayout from './SidebarLayout.vue'
import ProcessingPreview from './ProcessingPreview.vue'
import AssetsPreview from './AssetsPreview.vue'
import EquipmentPreview from './EquipmentPreview.vue'
import TasksPreview from './TasksPreview.vue'

const { t } = useI18n()
const panels = {
  parameters: ProcessingPreview,
  assets: AssetsPreview,
  devices: EquipmentPreview,
  tasks: TasksPreview,
}
const active = ref<keyof typeof panels>('parameters')
const layout = useTemplateRef<InstanceType<typeof SidebarLayout>>('layout')
watch(active, () => layout.value?.scrollToTop())
</script>

<template>
  <TooltipProvider>
    <SidebarLayout ref="layout" :title="t('title')">
      <template #actions>
        <TextTooltip :text="t('local')">
          <Button
            variant="muted-textonly"
            size="icon"
            icon="icon-[lucide--info]"
            :aria-label="t('local')"
          />
        </TextTooltip>
      </template>
      <template #navigation>
        <TabList v-model="active" class="ap-tabs" :aria-label="t('gallery')">
          <Tab v-for="(_, key) in panels" :key="key" :value="key">{{ t(key) }}</Tab>
        </TabList>
      </template>
      <div
        v-for="(panel, key) in panels"
        v-show="active === key"
        :id="'tabpanel-' + key"
        :key="key"
        class="ap-panel"
        role="tabpanel"
        :aria-labelledby="'tab-' + key"
      >
        <component :is="panel" />
      </div>
    </SidebarLayout>
  </TooltipProvider>
</template>

<style scoped>
.ap-tabs {
  display: flex;
  flex: none;
  gap: 0.25rem;
  padding: 0.75rem 1rem 0;
  overflow-x: auto;
  box-sizing: border-box;
  flex-wrap: wrap;
}
.ap-panel {
  padding: 1rem 1rem 2rem;
}
.ap-panel :deep(.ap-line), .ap-panel :deep(.ap-tools) {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
}
.ap-panel :deep(.ap-line) {
  justify-content: space-between;
  color: var(--muted-foreground);
}
.ap-panel :deep(output) {
  color: var(--foreground);
  font-variant-numeric: tabular-nums;
}
</style>
