<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ text: string }>()
const { t } = useI18n()
const expanded = ref(false)
watch(() => props.text, () => { expanded.value = false })
</script>

<template>
  <span class="diagnostic">
    <button type="button" :aria-expanded="expanded" @click="expanded = !expanded">
      <span class="icon-[lucide--chevron-right]" aria-hidden="true" />{{ t('assetDiagnostics') }}
    </button>
    <small v-if="expanded">{{ text }}</small>
  </span>
</template>

<style scoped>
.diagnostic { display: inline-grid; max-width: 100%; overflow-wrap: anywhere; color: var(--muted-foreground); }
button { display: inline-flex; align-items: center; gap: .25rem; cursor: pointer; font-size: .8125rem; }
button:hover { color: var(--foreground); }
button[aria-expanded=true] span { transform: rotate(90deg); }
small { user-select: text; }
</style>
