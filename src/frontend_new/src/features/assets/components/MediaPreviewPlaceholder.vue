<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MediaType } from '../model/types'

const props = defineProps<{ mediaType: MediaType }>()
const { t } = useI18n()
const placeholders = {
  image: { icon: 'icon-[lucide--image]', label: 'imagePreviewPending' },
  sequence: { icon: 'icon-[lucide--images]', label: 'sequencePreviewPending' },
  video: { icon: 'icon-[lucide--film]', label: 'videoPreviewPending' },
} as const
const placeholder = computed(() => placeholders[props.mediaType])
</script>

<template>
  <div class="media-placeholder">
    <i :class="placeholder.icon" aria-hidden="true" />
    <span>{{ t(placeholder.label) }}</span>
  </div>
</template>

<style scoped>
.media-placeholder {
  display: grid;
  place-content: center;
  justify-items: center;
  gap: .5rem;
  width: 100%;
  aspect-ratio: 16 / 9;
  margin-bottom: .75rem;
  border-radius: .5rem;
  background: var(--secondary);
  color: var(--muted-foreground);
  text-align: center;
}
.media-placeholder i { width: 24px; height: 24px; }
</style>
