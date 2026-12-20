<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <section class="ap-sidebar">
    <header>
      <h2 class="ap-heading" :title="title">{{ title }}</h2>
      <slot name="actions" />
    </header>
    <slot name="navigation" />
    <div class="ap-sidebar-body"><slot /></div>
    <slot name="footer" />
  </section>
</template>

<style scoped>
.ap-sidebar {
  container-type: size;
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
  min-height: 3.5rem;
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
  display: flex;
  flex-direction: column;
}
@container (width < 19rem) {
  header { padding-inline: 0.5rem; gap: 0.25rem; }
}
</style>
