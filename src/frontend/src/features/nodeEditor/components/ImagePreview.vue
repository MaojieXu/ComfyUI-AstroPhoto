<script setup lang="ts">
import { computed } from 'vue'
import type { Picture } from '@/contracts/nodeEditor'

const props = defineProps<{ image: Picture; alt: string; busy: boolean; status: string }>()
const pictureMaxWidth = computed(() => (320 * props.image.width / props.image.height) + 'px')
</script>

<template>
  <div class="viewport" :aria-busy="busy">
    <div class="picture">
      <img :src="image.url" :alt :width="image.width" :height="image.height" draggable="false">
      <div v-if="$slots.editor" class="geometry-layer"><slot name="editor" /></div>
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
.picture {
  position: relative;
  width: min(100%, v-bind(pictureMaxWidth));
}
.picture img {
  display: block;
  width: 100%;
  height: auto;
}
.geometry-layer {
  position: absolute;
  inset: 0;
}
.progress {
  overflow-wrap: anywhere;
  position: absolute;
  inset: .375rem .375rem auto auto;
  padding: .25rem .5rem;
  border-radius: .25rem;
  background: var(--background, #222);
  pointer-events: none;
}
</style>
