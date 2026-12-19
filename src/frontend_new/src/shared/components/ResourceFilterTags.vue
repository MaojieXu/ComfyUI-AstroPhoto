<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ tags: { key: string; label: string; remove: () => void }[] }>()
const { t } = useI18n()
const expanded = ref(false)
watch(() => props.tags.length, count => { if (count <= 2) expanded.value = false })
</script>

<template>
  <div v-if="tags.length" class="filter-tags">
    <button v-for="(tag, index) in expanded ? tags : tags.slice(0, 2)" :key="tag.key + index" type="button"
      :title="tag.label" :aria-label="t('resourceRemoveFilter', { name: tag.label })" @click="tag.remove()">
      <span class="truncate">{{ tag.label }}</span><i class="icon-[lucide--x] size-3 shrink-0" />
    </button>
    <button v-if="tags.length > 2" type="button" :aria-expanded="expanded"
      :aria-label="expanded ? t('back') : t('resourceMoreFilters', { count: tags.length - 2 })" @click="expanded = !expanded">
      {{ expanded ? '−' : '+' + (tags.length - 2) }}
    </button>
  </div>
</template>

<style scoped>
.filter-tags { display: flex; flex-wrap: wrap; gap: .25rem; padding: .25rem 0; }
.filter-tags button { display: flex; align-items: center; gap: .25rem; max-width: 42%; min-width: 0; border-radius: .375rem; padding: .25rem .375rem; background: var(--secondary); color: var(--foreground); font-size: .75rem; cursor: pointer; }
.filter-tags button:hover { background: var(--accent); }
</style>
