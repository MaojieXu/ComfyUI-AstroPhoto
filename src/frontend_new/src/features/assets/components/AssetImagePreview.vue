<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import type { AssetSummary, Owner } from '../model/types'
import { useAssetPreview } from '../composables/useAssetPreview'

const props = defineProps<{ owner: Owner; asset: AssetSummary; fileId?: number; hover?: boolean }>()
const { t } = useI18n()
const { url, failed, target, retry } = useAssetPreview(props)
</script>

<template>
  <div class="media-placeholder">
    <img v-if="url && !failed" :key="url" :src="url" :alt="asset.name" @error="failed = true" />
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
img { width: 100%; height: 100%; min-height: 0; object-fit: contain; }
i { width: 24px; height: 24px; }
</style>
