<script setup lang="ts">
defineProps<{ count?: number }>()
</script>

<template>
  <summary>
    <i class="icon-[lucide--chevron-down] text-muted-foreground" aria-hidden="true" />
    <span><slot /></span>
    <small v-if="count != null || $slots.extra" class="text-muted-foreground"><slot name="extra">{{ count }}</slot></small>
  </summary>
</template>

<style scoped>
summary {
  display: flex;
  align-items: center;
  gap: .5rem;
  padding: .5rem .25rem;
  min-height: 36px;
  border-radius: .375rem;
  list-style: none;
  cursor: pointer;
  font-weight: 500;
}
summary::-webkit-details-marker { display: none; }
summary:hover, summary:focus-visible { background: var(--secondary); }
i { flex: none; width: 16px; height: 16px; transform: rotate(-90deg); }
details[open] > summary > i { transform: rotate(0); }
summary > span { min-width: 0; overflow-wrap: anywhere; }
small { margin-inline-start: auto; font-variant-numeric: tabular-nums; font-weight: 400; text-align: end; }
@media (prefers-reduced-motion: no-preference) { i { transition: transform .15s ease; } }
</style>
