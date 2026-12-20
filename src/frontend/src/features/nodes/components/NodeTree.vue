<!-- Bookmark actions from ComfyUI_frontend c62d747 TreeExplorerV2 and TreeExplorerV2Node (GPL-3.0). -->
<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { startNodeDrag } from '@/host/nodeDrag'
import { useHostNotifications } from '@/host/notifications'
import TreeExplorerV2 from '@/shared/components/comfyui/TreeExplorerV2.vue'
import {
  Button, ContextMenuContent, ContextMenuPortal, ContextMenuRoot, ContextMenuTrigger,
  MenuItems, menuContentClass, type MenuItem,
} from '@/shared/ui'
import { useNodeBookmarks } from '../composables/useNodeBookmarks'
import NodeDragPreview from './comfyui/NodeDragPreview.vue'
import NodePreviewCard from './comfyui/NodePreviewCard.vue'
import ResourcePreview from '@/shared/components/comfyui/ResourcePreview.vue'
import type { NodeLibraryItem, TreeNode } from '../model/types'

const props = defineProps<{ root: TreeNode; label: string }>()
const expandedKeys = defineModel<string[]>('expandedKeys', { required: true })
const { t } = useI18n()
const notify = useHostNotifications()
const preview = shallowRef<{ id: string; title: string; x: number; y: number }>()
let drag: AbortController | undefined
const hover = shallowRef<{ anchor: HTMLElement; panel?: HTMLElement; id: string; title: string }>()
function clearHover() { hover.value = undefined }
function showHover(node: TreeNode | undefined, anchor: EventTarget | null) {
  if (!node && hover.value?.anchor !== anchor) return
  if (preview.value || menuOpen.value || node?.type !== 'node' || !node.data || !(anchor instanceof HTMLElement))
    return clearHover()
  hover.value = { anchor, panel: anchor.closest<HTMLElement>('.ap-panel') ?? undefined, id: node.data.id, title: node.label }
}
function dragNode(node: TreeNode, event: DragEvent) {
  if (!node.data || node.type !== 'node') return
  clearHover()
  drag?.abort()
  drag = startNodeDrag(event, node.data.id, node.label, () => notify?.('error', t('nodeAddFailed')))
  if (!drag) return
  preview.value = { id: node.data.id, title: node.label, x: event.clientX, y: event.clientY }
  drag.signal.addEventListener('abort', () => { preview.value = undefined }, { once: true })
}
onBeforeUnmount(() => drag?.abort())
onDeactivated(() => { clearHover(); drag?.abort() })
const { isBookmarked, toggleBookmark } = useNodeBookmarks()
const menuOpen = ref(false)
watch([() => props.root, expandedKeys, menuOpen], clearHover)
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
  <NodeDragPreview v-if="preview" v-bind="preview" />
  <ResourcePreview v-else-if="hover" :anchor="hover.anchor" :panel="hover.panel" @close="clearHover">
    <NodePreviewCard :key="hover.id" :id="hover.id" :title="hover.title" details />
  </ResourcePreview>
  <ContextMenuRoot :modal="false" @update:open="menuOpen = $event">
    <ContextMenuTrigger as-child>
      <TreeExplorerV2
        v-model:expanded-keys="expandedKeys"
        :root
        :drag-node="dragNode"
        @preview="showHover"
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
:deep([draggable="true"]) { cursor: grab; }
:deep([draggable="true"]:active) { cursor: grabbing; }
.bookmark:focus-visible { opacity: 1; }
@media (hover: none) { .bookmark { opacity: 1; } }
</style>
