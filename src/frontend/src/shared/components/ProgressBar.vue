<!-- Adapted 2026-12-26 from Comfy-Org/ComfyUI_frontend fd07b733 (GPL-3.0),
     src/components/common/ProgressFill.vue and useCompositedProgress.ts.
     Keep the queue's horizontal scale mode with CSS easing and the host's motion overrides. -->
<script setup lang="ts">
import { computed } from 'vue'
import { ProgressIndicator, ProgressRoot } from '@/shared/ui'

const props = defineProps<{
  isCompact?: boolean
  completedCount?: number
  totalCount?: number | null
  progressLabel: string
  progressText?: string
}>()
const progressMaximum = computed(() => props.totalCount && props.totalCount > 0 ? props.totalCount : undefined)
const progressValue = computed(() => progressMaximum.value && props.completedCount != null
  ? Math.max(0, Math.min(progressMaximum.value, props.completedCount)) : null)
const fillScale = computed(() => progressValue.value != null && progressMaximum.value
  ? progressValue.value / progressMaximum.value + ' 1' : undefined)
</script>

<template>
  <ProgressRoot class="progress-track" :class="{ compact: isCompact }" :max="progressMaximum" :model-value="progressValue"
    :get-value-label="() => progressLabel" :get-value-text="() => progressText">
    <ProgressIndicator class="progress-fill" :style="{ scale: fillScale }" />
  </ProgressRoot>
</template>

<style scoped>
.progress-track { height: 6px; overflow: hidden; border-radius: 999px; background: var(--border); pointer-events: none; }
.progress-track.compact { height: 2px; border-radius: 0; background: transparent; }
.progress-fill { width: 100%; height: 100%; transform-origin: left; background: var(--primary); }
.progress-track[data-state="indeterminate"] .progress-fill { width: 36%; animation: progress-travel 1.4s ease-in-out infinite; }
@keyframes progress-travel { from { transform: translateX(-100%); } to { transform: translateX(280%); } }
@media (prefers-reduced-motion: reduce) {
  .progress-track[data-state="indeterminate"] .progress-fill { animation: none; width: 100%; opacity: .6; }
}
@media (prefers-reduced-motion: no-preference) {
  .progress-fill { transition: scale .3s cubic-bezier(.33, 1, .68, 1); }
}
@media (forced-colors: active) {
  .progress-fill { forced-color-adjust: none; background: Highlight; }
}
</style>
