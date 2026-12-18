<!-- Adapted 2026-12-17 from Comfy-Org/ComfyUI_frontend c62d747, src/components/common/TreeExplorerV2Node.vue (GPL-3.0). -->
<template>
  <TreeItem
    v-slot="{ isExpanded, handleToggle, handleSelect }"
    :value="item.value"
    :level="item.level"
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
      <i
        v-if="item.hasChildren"
        class="icon-[lucide--chevron-down] size-4 shrink-0 text-muted-foreground transition-transform"
        :class="{ '-rotate-90': !isExpanded }"
      />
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
  nodeClick: [node: TreeEntry<T>, event: MouseEvent]
  context: [node: TreeEntry<T>]
}>()

function activateLeaf(event: KeyboardEvent) {
  if (!item.hasChildren && !event.repeat && event.currentTarget instanceof HTMLElement) event.currentTarget.click()
}

function handleClick(event: MouseEvent, toggle: () => void, select: () => void) {
  select()
  if (item.hasChildren) toggle()
  emit('nodeClick', item.value, event)
}
</script>
