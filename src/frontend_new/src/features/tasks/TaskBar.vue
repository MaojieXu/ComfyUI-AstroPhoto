<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <footer>
    <button class="toggle" disabled>
      <i class="icon-[lucide--chevron-right]" aria-hidden="true" />
      {{ t('tasks') }}
      <span role="status">{{ t('disabledCapability') }}</span>
    </button>
  </footer>
</template>

<style scoped>
footer { flex: none; border-top: 1px solid var(--border); }
.toggle {
  display: flex;
  width: 100%;
  padding: 0.5rem 1rem;
  min-height: 2.5rem;
  align-items: center;
  gap: 0.5rem;
  color: inherit;
  background: transparent;
  border: none;
  cursor: default;
}
.toggle span { margin-inline-start: auto; color: var(--muted-foreground); }
</style>
