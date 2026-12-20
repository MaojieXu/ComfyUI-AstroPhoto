<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  zh: boolean
  subgraph: boolean
  automatic: boolean
  ports: string[]
  status: string
  image?: string
}>()
const emit = defineEmits<{ run: [number]; reset: []; auto: [boolean]; select: [number] }>()
const selected = ref(0)
</script>

<template>
  <div class="ap-node-view" @pointerdown.stop @wheel.stop>
    <div class="tools">
      <button type="button" :disabled="subgraph" @click="emit('run', selected)">{{ zh ? '预览' : 'Preview' }}</button>
      <button type="button" @click="emit('reset')">{{ zh ? '重置' : 'Reset' }}</button>
      <label><input type="checkbox" :checked="props.automatic" @change="emit('auto', !automatic)">
        {{ zh ? '全局自动预览' : 'Auto preview (all)' }}</label>
    </div>
    <small v-if="subgraph" role="status">{{ zh ? '子图内暂不支持预览，请在根画布使用。' : 'Preview is only available on the root canvas.' }}</small>
    <select v-else-if="ports.length > 1" v-model="selected" @change="emit('select', selected)">
      <option v-for="(port, index) in ports" :key="port" :value="index">{{ port }}</option>
    </select>
    <img v-if="image" :src="image" :alt="zh ? '节点预览' : 'Node preview'">
    <small v-if="!subgraph" role="status">{{ status }}</small>
  </div>
</template>

<style scoped>
.ap-node-view { color: var(--input-text, #eee); font: 13px sans-serif; display: grid; gap: 6px; padding: 6px; }
.tools, label { display: flex; align-items: center; gap: 5px; }
button, select { color: inherit; background: var(--comfy-input-bg, #333); border: 1px solid var(--border-color, #666); border-radius: 5px; padding: 4px 8px; cursor: pointer; }
button:disabled { cursor: not-allowed; opacity: 0.55; }
img { width: 100%; height: 116px; object-fit: contain; }
small { overflow-wrap: anywhere; }
</style>
