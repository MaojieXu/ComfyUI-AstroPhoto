<!-- Adapted 2026-12-17 from Comfy-Org/ComfyUI_frontend c62d747, src/components/common/TreeExplorerV2Node.vue (GPL-3.0). -->
<template>
  <TreeItem
    v-slot="{ isExpanded, handleToggle, handleSelect }"
    :value="item.value"
    :level="item.level"
    @toggle="event => { if (item.value.type === 'node' && event.detail.originalEvent.type === 'click') event.preventDefault() }"
    as-child
  >
    <div
      v-bind="$attrs"
      :class="[treeItemClass, 'overflow-hidden']"
      :style="treeItemIndent(item.level)"
      @click.stop="handleClick($event, handleToggle, handleSelect)"
      @keydown.enter.self.prevent="activateLeaf"
      @contextmenu="emit('context', item.value)"
      @pointerdown="emit('context', item.value)"
    >
      <span class="tree-expander" :aria-hidden="!item.hasChildren || item.value.type === 'folder' ? true : undefined">
        <button v-if="item.hasChildren && item.value.type === 'node'" type="button"
          :aria-label="item.value.label" :aria-expanded="isExpanded" @click.stop="handleToggle()">
          <i class="icon-[lucide--chevron-down] text-muted-foreground transition-transform" :class="{ '-rotate-90': !isExpanded }" />
        </button>
        <i v-else-if="item.hasChildren"
          class="icon-[lucide--chevron-down] text-muted-foreground transition-transform"
          :class="{ '-rotate-90': !isExpanded }" />
      </span>
      <slot name="icon" :node="item.value" />
      <span class="min-w-0 flex-1 truncate" :title="item.value.label">
        <slot name="label" :node="item.value" />
      </span>
      <slot name="actions" :node="item.value" />
    </div>
  </TreeItem>
</template>

<script setup lang="ts" generic="T">
import type { FlattenedItem } from 'reka-ui'
import { TreeItemPrimitive as TreeItem, treeItemClass, treeItemIndent } from '@/shared/ui'
import type { TreeEntry } from './treeTypes'

defineOptions({ inheritAttrs: false })
const { item } = defineProps<{ item: FlattenedItem<TreeEntry<T>> }>()
const emit = defineEmits<{
  selectTreeNode: [treeNode: TreeEntry<T>, clickEvent: MouseEvent]
  context: [node: TreeEntry<T>]
}>()

function activateLeaf(event: KeyboardEvent) {
  if ((!item.hasChildren || item.value.type === 'node') && !event.repeat && event.currentTarget instanceof HTMLElement) event.currentTarget.click()
}

function handleClick(event: MouseEvent, toggle: () => void, select: () => void) {
  select()
  if (item.hasChildren && item.value.type === 'folder') toggle()
  emit('selectTreeNode', item.value, event)
}
</script>

<style scoped>
.tree-expander, .tree-expander > button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  flex: none;
}
.tree-expander > button { padding: 0; }
.tree-expander i { width: 16px; height: 16px; }
</style>
