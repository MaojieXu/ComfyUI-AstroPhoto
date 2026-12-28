<script setup lang="ts">
defineProps<{ title: string; description?: string }>()
</script>

<template>
  <button class="row" type="button">
    <span>{{ title }}<small v-if="description">{{ description }}</small><slot name="status" /></span>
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
.row:hover, .row:focus-visible { background: var(--accent); }
.row > span { min-width: 0; flex: 1; overflow-wrap: anywhere; }
.row > i { flex: none; }
small { display: block; margin-top: .25rem; color: var(--muted-foreground); font-size: var(--text-xs, .75rem); line-height: 1rem; }
</style>
