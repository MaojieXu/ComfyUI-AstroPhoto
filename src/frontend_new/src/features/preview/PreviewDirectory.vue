<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import ResourceSortMenu from '@/shared/components/ResourceSortMenu.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import { folder, searchTree, type PreviewEntry } from './resourceTree'

const props = defineProps<{
  title: string
  placeholder: string
  items: PreviewEntry[]
  initial?: string[]
  dateOrder?: boolean
}>()
const order = defineModel<'original' | 'name' | 'captured'>('order', { required: true })
const direction = defineModel<'asc' | 'desc'>('direction', { required: true })
const { t } = useI18n()
const query = ref('')
const manual = ref(props.initial ?? [])
const matches = ref<string[]>([])
const result = computed(() => searchTree(props.items, query.value))
const root = computed(() => folder('preview', props.title, result.value.children))
watch(result, value => { matches.value = value.expanded })
const expanded = computed({
  get: () => query.value.trim() ? matches.value : manual.value,
  set: keys => { (query.value.trim() ? matches : manual).value = keys },
})
</script>

<template>
  <section class="resource-browser">
    <ResourceToolbar v-model:query="query" :placeholder>
      <template v-if="$slots.filter" #filter><slot name="filter" /></template>
      <template #sort>
        <ResourceSortMenu v-model:sort="order" v-model:direction="direction" :fields="dateOrder ? ['captured'] as const : ['original','name'] as const" />
      </template>
    </ResourceToolbar>
    <div class="notice text-xs text-muted-foreground">{{ t('demo') }}</div>
    <TreeExplorerV2 v-if="result.children.length" v-model:expanded-keys="expanded" :root :aria-label="title">
      <template #actions="{ node }">
        <small v-if="node.data?.count != null" class="quantity">{{ node.data.count }}</small>
      </template>
    </TreeExplorerV2>
    <p v-else class="notice" role="status">{{ t('empty') }}</p>
  </section>
</template>

<style scoped src="@/styles/resourceBrowser.css"></style>
