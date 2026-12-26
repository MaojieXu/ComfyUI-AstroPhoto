<!-- Adapted 2026-12-26 from Comfy-Org/ComfyUI_frontend fd07b733 (GPL-3.0),
     src/components/common/ProgressFill.vue and useCompositedProgress.ts.
     Keep the queue's horizontal scale mode with CSS easing and the host's motion overrides. -->
<script setup lang="ts">
import { computed } from 'vue'

const { progress } = defineProps<{ progress: number }>()
const fillScale = computed(() => Math.max(0, Math.min(1, progress)))
</script>

<template>
  <div class="progress-fill" :style="{ scale: fillScale + ' 1' }" />
</template>

<style scoped>
.progress-fill { width: 100%; height: 100%; transform-origin: left; background: var(--primary); }
@media (prefers-reduced-motion: no-preference) {
  .progress-fill { transition: scale .3s cubic-bezier(.33, 1, .68, 1); }
}
@media (forced-colors: active) {
  .progress-fill { forced-color-adjust: none; background: Highlight; }
}
</style>
