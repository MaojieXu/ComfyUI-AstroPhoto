<!-- Adapted 2026-12-17 from Comfy-Org/ComfyUI_frontend c62d747, src/components/sidebar/tabs/nodeLibrary/AllNodesPanel.vue (GPL-3.0). -->
<template>
  <div>
    <!-- Favorites section -->
    <h3
      class="mb-0 px-4 py-2 text-xs font-medium tracking-wide text-muted-foreground uppercase"
    >
      {{ $t('bookmarked') }}
    </h3>
    <NodeTree
      v-if="hasFavorites"
      v-model:expanded-keys="expandedKeys"
      :label="$t('bookmarkedNodes')"
      :root="nodeBookmarkStore.bookmarkedRoot"
    />
    <div v-else class="px-6 py-2 text-xs text-muted-foreground">
      {{ $t('noBookmarks') }}
    </div>

    <NodeTree v-model:expanded-keys="expandedKeys" :label="$t('nodeCatalog')" :root />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'

import NodeTree from '../NodeTree.vue'
import { useNodeBookmarks } from '../../composables/useNodeBookmarks'
import type { TreeNode } from '../../model/types'

defineProps<{ root: TreeNode }>()
const expandedKeys = defineModel<string[]>('expandedKeys', { required: true })
const nodeBookmarkStore = useNodeBookmarks()

const hasFavorites = computed(
  () => (nodeBookmarkStore.bookmarkedRoot.children?.length ?? 0) > 0
)

</script>
