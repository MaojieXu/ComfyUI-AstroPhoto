<script setup lang="ts">
import { useTemplateRef } from 'vue'

defineProps<{ title: string }>()
const body = useTemplateRef<HTMLDivElement>('body')
defineExpose({ scrollToTop: () => body.value?.scrollTo(0, 0) })
</script>

<template>
  <section class="ap-sidebar">
    <header>
      <h2 :title="title">{{ title }}</h2>
      <slot name="actions" />
    </header>
    <slot name="navigation" />
    <div ref="body" class="ap-sidebar-body"><slot /></div>
    <slot name="footer" />
  </section>
</template>

<style scoped>
.ap-sidebar {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-width: 0;
}
header {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex: none;
  box-sizing: border-box;
  min-height: 4rem;
  padding-inline: 1rem;
  border-bottom: 1px solid var(--border);
}
h2 {
  flex: 1;
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: 700;
}
.ap-sidebar-body {
  flex: 1;
  min-height: 0;
  overflow: auto;
}
</style>
