<!-- Toolbar and all-nodes view adapted from Comfy-Org/ComfyUI_frontend c62d747
     NodeLibrarySidebarTabV2.vue (GPL-3.0), 2026-12-17. -->
<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import ResourceToolbar from '@/shared/components/ResourceToolbar.vue'
import ResourceSortMenu from '@/shared/components/ResourceSortMenu.vue'
import FilterDropdown from '@/shared/components/comfyui/FilterDropdown.vue'
import AllNodesPanel from './components/comfyui/AllNodesPanel.vue'
import { useNodeCatalog } from './composables/useNodeCatalog'
import { provideBookmarks } from './composables/useNodeBookmarks'

const { t } = useI18n()
const {
  initialLoad, failed, refresh, searchQuery, nodeFilters, nodeFilterLabels,
  sortOrder, direction, visible, root, expandedKeys,
} = useNodeCatalog()
const bookmarkError = provideBookmarks(visible)
</script>

<template>
  <div class="node-library">
    <ResourceToolbar v-model:query="searchQuery" :placeholder="t('findNodes')">
      <template #filter>
        <FilterDropdown v-model="nodeFilters" :filter-labels="nodeFilterLabels" />
      </template>
      <template #sort>
        <ResourceSortMenu v-model:sort="sortOrder" v-model:direction="direction" :fields="['original','name'] as const" />
      </template>
    </ResourceToolbar>
    <InlineFeedback v-if="failed" severity="error" :message="t('nodeFailure')">
      <Button size="md" variant="secondary" @click="refresh">{{ t('retry') }}</Button>
    </InlineFeedback>
    <p v-else-if="initialLoad" role="status">{{ t('loading') }}</p>
    <p v-else-if="!visible.length && searchQuery.trim()" role="status">{{ t('empty') }}</p>
    <AllNodesPanel
      v-else
      v-model:expanded-keys="expandedKeys"
      :root
    />
    <InlineFeedback v-if="bookmarkError" severity="error" :message="t(bookmarkError)" />
  </div>
</template>

<style scoped>
.node-library { margin-inline: -1rem; }
.node-library > p { padding-inline: 1rem; }
</style>
