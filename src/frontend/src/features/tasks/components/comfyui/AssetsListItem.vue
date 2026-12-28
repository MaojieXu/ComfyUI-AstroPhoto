<!-- Adapted 2026-12-26 from Comfy-Org/ComfyUI_frontend fd07b733 (GPL-3.0),
     src/platform/assets/components/AssetsListItem.vue and src/platform/queue/components/job/JobAssetsList.vue.
     Use the icon-only preview and one progress layer. Provide separate keyboard targets for details and actions. -->
<script setup lang="ts">
import { useId } from 'vue'
import ProgressBar from '@/shared/components/ProgressBar.vue'

defineProps<{
  iconName: string
  primaryText: string
  secondaryText: string
  operationId: number
  isRunning: boolean
  hasError: boolean
  progress?: { done: number; total: number }
}>()
const emit = defineEmits<{ open: [] }>()
const taskTitleId = useId()
const taskSummaryId = useId()
</script>

<template>
  <li class="task-item" :class="{ running: isRunning }">
    <ProgressBar v-if="progress || isRunning" class="progress-background" :aria-labelledby="taskTitleId"
      :completed-count="progress?.done" :total-count="progress?.total" :progress-label="primaryText" :progress-text="secondaryText" />
    <button type="button" class="task-open" aria-haspopup="dialog" :aria-labelledby="taskTitleId" :aria-describedby="taskSummaryId"
      :title="primaryText" @click="emit('open')">
      <span class="task-icon" :class="{ 'text-destructive': hasError }" aria-hidden="true">
        <i :class="iconName" />
      </span>
      <span class="task-text">
        <span :id="taskTitleId" class="task-title">
          <span class="truncate">{{ primaryText }}</span> <span class="task-id">#{{ operationId }}</span>
        </span>
        <span :id="taskSummaryId" class="task-summary" :class="{ 'text-destructive': hasError }">{{ secondaryText }}</span>
      </span>
    </button>
    <slot name="actions" />
  </li>
</template>

<style scoped>
.task-item {
  position: relative;
  display: flex;
  align-items: center;
  overflow: hidden;
  border-radius: .5rem;
  color: var(--foreground);
}
.task-item.running { background: var(--secondary); }
.task-item:hover { background: var(--accent); }
.task-item .progress-background { position: absolute; inset: 0; height: auto; border-radius: inherit; background: transparent; opacity: .3; }
.task-open {
  position: relative;
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: .5rem;
  padding: .5rem;
  border: 0;
  border-radius: inherit;
  color: inherit;
  background: transparent;
  text-align: start;
  cursor: pointer;
}
.task-open:focus-visible { outline: 2px solid var(--primary); outline-offset: -2px; }
.task-icon {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border-radius: .25rem;
  background: var(--secondary);
}
.task-text { display: flex; flex: 1; min-width: 0; flex-direction: column; gap: .25rem; font-size: .75rem; line-height: 1.15; }
.task-title { display: flex; gap: .25rem; }
.truncate { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.task-id, .task-summary { font-variant-numeric: tabular-nums; }
.task-icon, .task-id, .task-summary { color: var(--muted-foreground); }
.running .task-summary { color: var(--foreground); }
.task-item .text-destructive { color: var(--destructive); }
@media (forced-colors: active) {
  .task-open:focus-visible { outline-color: Highlight; }
}
</style>
