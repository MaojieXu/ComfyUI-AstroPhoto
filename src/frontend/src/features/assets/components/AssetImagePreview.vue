<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import PixelCanvas from '@/shared/components/image/PixelCanvas.vue'
import type { AssetSummary, Owner } from '../model/types'
import { useAssetPreview } from '../composables/useAssetPreview'

const props = defineProps<{ owner: Owner; asset: AssetSummary; fileId?: number; hover?: boolean }>()
const { t } = useI18n()
const { frame, failed: loadFailed, target, retry: retryLoad } = useAssetPreview(props)
const canvasFailed = ref(false)
const attempt = ref(0)
const failed = computed(() => loadFailed.value || canvasFailed.value)

watch(frame, () => {
  canvasFailed.value = false
})

function retry() {
  if (canvasFailed.value && frame.value) {
    canvasFailed.value = false
    attempt.value += 1
    return
  }
  retryLoad()
}
</script>

<template>
  <div class="media-placeholder">
    <PixelCanvas v-if="frame && !failed" :key="attempt" :frame="frame" :alt="asset.name" @error="canvasFailed = true" />
    <template v-else>
      <i :class="asset.media_type === 'video' ? 'icon-[lucide--film]' : fileId || asset.media_type === 'image' ? 'icon-[lucide--image]' : 'icon-[lucide--images]'" aria-hidden="true" />
      <span>{{ t(asset.media_type === 'video' ? 'videoPreviewPending' : failed || !target ? 'previewUnavailable' : 'loadingPreview') }}</span>
      <Button v-if="!hover && failed && target" size="sm" variant="secondary" @click="retry">{{ t('retry') }}</Button>
    </template>
  </div>
</template>

<style scoped>
.media-placeholder {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: .5rem;
  width: 100%;
  aspect-ratio: 16 / 9;
  margin-bottom: .75rem;
  border-radius: .5rem;
  background: var(--secondary);
  color: var(--muted-foreground);
  text-align: center;
  overflow: hidden;
}
canvas { width: 100%; height: 100%; min-height: 0; object-fit: contain; }
i { width: 24px; height: 24px; }
</style>
