<script setup lang="ts">
defineProps<{ items: { label: string; value?: string | number | null }[] }>()
</script>

<template>
  <dl>
    <template v-for="(field, index) in items" :key="index">
      <template v-if="field.value != null && field.value !== ''">
        <dt>{{ field.label }}</dt><dd>{{ field.value }}</dd>
      </template>
    </template>
  </dl>
</template>

<style scoped>
dl { margin: .5rem 0 0; display: grid; grid-template-columns: minmax(0,2fr) minmax(0,3fr); gap: 1rem .5rem; overflow-wrap: anywhere; }
dt { color: var(--muted-foreground); }
dd { text-align: end; margin: 0; white-space: pre-wrap; font-variant-numeric: tabular-nums; }
@container (width < 18rem) {
  dl { grid-template-columns: minmax(0,1fr); gap: .25rem; }
  dd { text-align: start; margin-bottom: .5rem; }
}
</style>
