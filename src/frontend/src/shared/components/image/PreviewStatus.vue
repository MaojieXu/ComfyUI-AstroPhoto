<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PreviewRequestActivity } from '@/contracts/previewResources'
import { Button, Spinner } from '@/shared/ui'
import ProgressBar from '../ProgressBar.vue'
import { formatSize } from '@/shared/formatSize'

const props = defineProps<{
  activity?: PreviewRequestActivity
  fallbackText?: string
  hasPreviousImage?: boolean
  compact?: boolean
}>()
defineEmits<{ retry: [] }>()
const { t } = useI18n()
const phaseLabels = {
  waiting: 'previewWaiting', queued: 'previewQueued', computing: 'previewComputing',
  loading: 'previewRendering', painting: 'previewRendering', updated: 'previewUpdated',
  failed: 'previewUpdateFailed', manual: 'previewManual',
} as const
const phase = computed(() => props.activity?.phase)
const isPreviewRunning = computed(() => !props.activity?.resourceWaitStatus
  && (phase.value === 'computing' || phase.value === 'loading' || phase.value === 'painting'))
const statusText = computed(() => {
  const waitStatus = props.activity?.resourceWaitStatus
  if (!waitStatus) return phase.value ? t(phaseLabels[phase.value]) : props.fallbackText
  const waitLabel = t('resourcesWait_' + waitStatus.waitReason)
  return waitStatus.memoryDeficitBytes && !props.compact
    ? [waitLabel, t('resourcesShortfall', { size: formatSize(waitStatus.memoryDeficitBytes) })].join(' · ') : waitLabel
})
const elapsedMs = ref(0)
const durationText = computed(() => {
  if (props.compact || !props.activity) return ''
  const seconds = ((props.activity.elapsedMs ?? elapsedMs.value) / 1000).toFixed(1)
  if (phase.value === 'updated') return t('previewDuration', { seconds })
  if (phase.value === 'computing') return t('previewElapsed', { seconds })
  return ''
})
watch([phase, () => props.activity?.startedAtMs], ([currentPhase, startedAtMs], _, cleanup) => {
  if (props.compact || currentPhase !== 'computing' || startedAtMs === undefined) return
  const updateElapsedTime = () => { elapsedMs.value = performance.now() - startedAtMs }
  updateElapsedTime()
  const elapsedTimer = setInterval(updateElapsedTime, 100)
  cleanup(() => clearInterval(elapsedTimer))
}, { immediate: true })
</script>

<template>
  <div v-if="statusText" class="preview-status" :class="{ compact }" :data-phase="phase"
    :title="phase === 'failed' ? fallbackText : statusText">
    <Spinner v-if="isPreviewRunning" class="preview-spinner" aria-hidden="true" />
    <span class="status-text" role="status">{{ statusText }}</span>
    <span v-if="durationText" class="duration">{{ durationText }}</span>
    <span v-if="!compact && hasPreviousImage && phase && phase !== 'updated' && phase !== 'painting'"
      class="previous">{{ t('previewPrevious') }}</span>
    <Button v-if="phase === 'failed' && !compact" type="button" size="sm" variant="secondary"
      @click="$emit('retry')">{{ t('retry') }}</Button>
  </div>
  <ProgressBar v-if="!compact && isPreviewRunning"
    class="preview-progress" is-compact :progress-label="statusText ?? t('previewComputing')" />
</template>

<style scoped>
.preview-status {
  display: flex;
  align-items: center;
  gap: .42rem;
  min-width: 0;
  font-size: .8125rem;
  line-height: 1.3;
  color: var(--muted-foreground);
  white-space: nowrap;
}
.preview-status.compact { font-size: .75rem; }
.status-text, .previous { overflow: hidden; text-overflow: ellipsis; }
.status-text { min-width: 0; }
.preview-status > button { flex: none; }
.preview-spinner { flex: none; width: .95rem; height: .95rem; color: inherit; animation: preview-spin 1s linear infinite; }
.duration { font-variant-numeric: tabular-nums; }
.duration, .previous { flex: none; }
.duration::before, .previous::before { content: '·'; margin-inline-end: .42rem; }
.previous { color: var(--muted-foreground); }
[data-phase="manual"], [data-phase="waiting"] { color: var(--warning, #e9a547); }
[data-phase="computing"], [data-phase="loading"], [data-phase="painting"] { color: var(--primary, #4299eb); }
[data-phase="updated"] { color: var(--success, #37b97e); }
[data-phase="failed"] { color: var(--destructive, #ed6565); }
.preview-progress {
  position: absolute;
  inset: auto 0 -1px;
}
@keyframes preview-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) {
  .preview-spinner { animation: none; }
}
@media (max-width: 680px) {
  .previous { display: none; }
  .preview-status .status-text { flex-shrink: 1; }
}
</style>
