<!-- Bookmark actions from ComfyUI_frontend c62d747 TreeExplorerV2 and TreeExplorerV2Node (GPL-3.0). -->
<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import {
  Button, ContextMenuContent, ContextMenuPortal, ContextMenuRoot, ContextMenuTrigger,
  MenuItems, menuContentClass, type MenuItem,
} from '@/shared/ui'
import { useNodeBookmarks } from '../composables/useNodeBookmarks'
import type { NodeLibraryItem, TreeNode } from '../model/types'

defineProps<{ root: TreeNode; label: string }>()
const expandedKeys = defineModel<string[]>('expandedKeys', { required: true })
const { t } = useI18n()
const { isBookmarked, toggleBookmark } = useNodeBookmarks()
const menuOpen = ref(false)
const target = shallowRef<NodeLibraryItem>()
const menuItems = computed<MenuItem[]>(() => {
  const node = target.value
  if (!node) return []
  const saved = isBookmarked(node)
  return [{
    label: t(saved ? 'removeFavorite' : 'addFavorite'),
    icon: saved ? 'icon-[ph--star-fill]' : 'icon-[lucide--star]',
    command: () => { void toggleBookmark(node) },
  }]
})

function preventEmptyContextMenu(event: Event) {
  if (!target.value) event.preventDefault()
}
</script>

<template>
  <ContextMenuRoot :modal="false" @update:open="menuOpen = $event">
    <ContextMenuTrigger as-child>
      <TreeExplorerV2
        v-model:expanded-keys="expandedKeys"
        :root
        :aria-label="label"
        @contextmenu.capture="target = undefined"
        @pointerdown.capture="target = undefined"
        @context="node => target = node.data"
        @contextmenu="preventEmptyContextMenu"
        @pointerdown="$event.pointerType !== 'mouse' && preventEmptyContextMenu($event)"
      >
        <template #actions="{ node: { data } }">
          <div v-if="data" class="flex shrink-0 items-center gap-0.5">
            <Button
              variant="muted-textonly"
              size="icon-sm"
              class="bookmark opacity-0 group-hover/tree-node:opacity-100"
              :aria-label="t(isBookmarked(data) ? 'removeFavorite' : 'addFavorite')"
              :aria-pressed="isBookmarked(data)"
              @keydown.stop
              @click.stop="toggleBookmark(data)"
            >
              <i :class="isBookmarked(data) ? 'pi pi-bookmark-fill' : 'pi pi-bookmark'" />
            </Button>
          </div>
        </template>
      </TreeExplorerV2>
    </ContextMenuTrigger>
    <ContextMenuPortal :key="Number(menuOpen)">
      <ContextMenuContent :class="menuContentClass" class="astrophoto-scroll-surface">
        <MenuItems :items="menuItems" />
      </ContextMenuContent>
    </ContextMenuPortal>
  </ContextMenuRoot>
</template>

<style scoped>
.bookmark:focus-visible { opacity: 1; }
@media (hover: none) { .bookmark { opacity: 1; } }
</style>
