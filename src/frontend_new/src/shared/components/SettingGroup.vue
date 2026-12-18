<script setup lang="ts">
defineProps<{ title: string }>()
</script>

<template>
  <section class="ap-setting-group">
    <h3 class="ap-heading">{{ title }}</h3>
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
h3 {
  font-weight: inherit;
}
.items {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 0.75rem;
  margin-top: 0.25rem;
}
</style>
