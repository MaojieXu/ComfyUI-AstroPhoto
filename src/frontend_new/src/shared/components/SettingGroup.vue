<script setup lang="ts">
defineProps<{ title?: string; responsive?: boolean }>()
</script>

<template>
  <section class="ap-setting-group" :class="{ responsive }">
    <div v-if="title" class="group-heading">
      <h3 class="ap-heading">{{ title }}</h3>
      <slot name="actions" />
    </div>
    <div class="items"><slot /></div>
  </section>
</template>

<style scoped>
.ap-setting-group {
  container-type: inline-size;
}
.ap-setting-group + .ap-setting-group {
  margin-top: 2rem;
  border-top: 1px solid var(--border);
  padding-top: 2rem;
}
.group-heading { display: flex; align-items: center; justify-content: space-between; gap: .5rem; flex-wrap: wrap; }
h3 {
  font-weight: inherit;
}
.items {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.75rem;
  margin-top: 0.25rem;
}
.responsive { min-width: 0; overflow-wrap: anywhere; }
.responsive + .responsive { margin-top: .75rem; padding-top: 1.5rem; }
details > .responsive { padding-block: .75rem 1rem; }
.responsive .items { align-items: start; }
.responsive .items > :slotted(*) { min-width: 0; }
@container (width >= 35rem) {
  .responsive .items { grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 1.5rem; }
  .responsive .items > :slotted(:not(.item, .field-cell)) { grid-column: 1 / -1; }
}
</style>
