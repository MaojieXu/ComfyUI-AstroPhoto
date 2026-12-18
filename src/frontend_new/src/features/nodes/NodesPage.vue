<!-- Toolbar and all-nodes view adapted from Comfy-Org/ComfyUI_frontend c62d747
     NodeLibrarySidebarTabV2.vue (GPL-3.0), 2026-12-17. -->
<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { Button, Menu, MenuRadioGroup, SearchInput } from '@/shared/ui'
import SidebarTopArea from '@/shared/components/comfyui/SidebarTopArea.vue'
import FilterDropdown from '@/shared/components/comfyui/FilterDropdown.vue'
import AllNodesPanel from './components/comfyui/AllNodesPanel.vue'
import { useNodeCatalog } from './composables/useNodeCatalog'
import { provideBookmarks } from './composables/useNodeBookmarks'

const { t } = useI18n()
const {
  initialLoad, failed, refresh, searchQuery, nodeFilters, nodeFilterLabels,
  sortOrder, sortingOptions, visible, root, expandedKeys,
} = useNodeCatalog()
const bookmarkError = provideBookmarks(visible)
</script>

<template>
  <div class="node-library">
    <SidebarTopArea class="ap-toolbar">
      <SearchInput
        size="md"
        v-model="searchQuery"
        :clear-label="t('clear')"
        :accessible-label="t('findNodes')"
        :placeholder="t('findNodes')"
      />
      <template #actions>
        <FilterDropdown
          v-model="nodeFilters"
          :filter-labels="nodeFilterLabels"
        />
        <Menu>
          <template #trigger>
            <Button
              variant="secondary"
              size="icon"
              :aria-label="t('sort')"
              icon="icon-[lucide--settings-2]"
            />
          </template>
          <MenuRadioGroup v-model="sortOrder" :options="sortingOptions" />
        </Menu>
      </template>
    </SidebarTopArea>
    <p v-if="failed" role="alert">
      {{ t('nodeFailure') }}
      <Button size="md" variant="secondary" @click="refresh">{{ t('retry') }}</Button>
    </p>
    <p v-else-if="initialLoad" role="status">{{ t('loading') }}</p>
    <p v-else-if="!visible.length && searchQuery.trim()" role="status">{{ t('empty') }}</p>
    <AllNodesPanel
      v-else
      v-model:expanded-keys="expandedKeys"
      :root
    />
    <p v-if="bookmarkError" role="alert">{{ t(bookmarkError) }}</p>
  </div>
</template>

<style scoped>
.node-library { margin-inline: -1rem; }
.node-library > p { padding-inline: 1rem; }
</style>
