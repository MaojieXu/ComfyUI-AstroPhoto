<script setup lang="ts">
defineProps<{ title: string; description?: string }>()
</script>

<template>
  <button class="row" type="button">
    <span>{{ title }}<small v-if="description">{{ description }}</small></span>
    <i class="icon-[lucide--chevron-right]" aria-hidden="true" />
  </button>
</template>

<style scoped>
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .5rem;
  background: transparent;
  color: inherit;
  font: inherit;
  width: 100%;
  text-align: start;
  padding: .75rem .5rem;
  border: none;
  border-radius: .5rem;
  cursor: pointer;
}
.row:hover { background: var(--accent); }
small { display: block; margin-top: .25rem; color: var(--muted-foreground); font-size: var(--text-xs, .75rem); line-height: 1rem; }
</style>
