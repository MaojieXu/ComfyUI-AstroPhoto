<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Picture } from '@/contracts/nodeEditor'
import PixelCanvas from '@/shared/components/image/PixelCanvas.vue'
import { Button } from '@/shared/ui'

const props = defineProps<{ image: Picture; alt: string; busy: boolean; status: string; zh?: boolean }>()
const pictureMaxWidth = computed(() => (320 * props.image.original[0] / props.image.original[1]) + 'px')
const failed = ref(false)
const attempt = ref(0)

watch(() => props.image, () => {
  failed.value = false
})

function retry() {
  failed.value = false
  attempt.value += 1
}
</script>

<template>
  <div class="viewport" :class="{ failed }" :aria-busy="busy">
    <div class="picture">
      <PixelCanvas :key="attempt" :frame="image" :alt @error="failed = true" />
      <div v-if="!failed && $slots.editor" class="geometry-layer"><slot name="editor" /></div>
    </div>
    <div v-if="failed" class="failure" role="alert">
      <span>{{ zh ? '预览图像显示失败。' : 'Preview image could not be displayed.' }}</span>
      <Button type="button" size="sm" variant="secondary" @click="retry">{{ zh ? '重试' : 'Retry' }}</Button>
    </div>
    <span v-if="status" class="progress" role="status">{{ status }}</span>
  </div>
</template>

<style scoped>
.viewport {
  position: relative;
  display: grid;
  place-items: center;
  overflow: hidden;
  background: var(--secondary, var(--comfy-input-bg, #333));
  border-radius: .25rem;
}
.viewport.failed {
  min-height: 5.5rem;
  overflow: visible;
}
.picture {
  position: relative;
  width: min(100%, v-bind(pictureMaxWidth));
}
.picture :deep(canvas) {
  display: block;
  width: 100%;
  height: auto;
}
.failure {
  position: absolute;
  inset: 0;
  z-index: 2;
  display: grid;
  place-content: center;
  justify-items: center;
  gap: .5rem;
  box-sizing: border-box;
  min-width: 0;
  padding: .75rem;
  overflow-wrap: anywhere;
  text-align: center;
  background: var(--background, #222);
}
.failure span {
  font-size: .75rem;
  line-height: 1.25;
}
.geometry-layer {
  position: absolute;
  inset: 0;
}
.progress {
  overflow-wrap: anywhere;
  position: absolute;
  inset: .375rem .375rem auto auto;
  z-index: 3;
  padding: .25rem .5rem;
  border-radius: .25rem;
  background: var(--background, #222);
  pointer-events: none;
}
</style>
