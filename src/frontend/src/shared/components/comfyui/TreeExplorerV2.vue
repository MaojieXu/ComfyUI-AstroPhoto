<!-- Adapted 2026-12-17 from Comfy-Org/ComfyUI_frontend c62d747, src/components/common/TreeExplorerV2.vue (GPL-3.0). -->
<template>
  <TreeRoot
    v-slot="{ flattenItems }"
    v-model:expanded="expandedKeys"
    :items="root.children ?? []"
    :get-key="item => item.key"
    :get-children="item => item.children?.length ? item.children : undefined"
    class="m-0 min-w-0 p-0 px-2 pb-2"
  >
    <div
      ref="space"
      :style="{ height: flattenItems.length * rowHeight + 'px' }"
      @keydown.capture="jump($event, flattenItems.length)"
    >
      <div ref="viewport" class="tree-viewport" :style="{ maxHeight: height === undefined ? undefined : height + 'px' }" @scroll="followKeyboard">
        <TreeVirtualizer
          v-slot="{ item }"
          :estimate-size="rowHeight"
          :text-content="entry => entry.label"
        >
          <TreeExplorerV2Node
            :style="{ height: rowHeight + 'px', boxSizing: 'border-box' }"
            :draggable="dragNode && item.value.type === 'node' && (canDrag?.(item.value as TreeEntry<T>) ?? true) ? true : undefined"
            @dragstart="dragNode?.(item.value as TreeEntry<T>, $event)"
            @pointerenter="preview(item.value as TreeEntry<T>, $event)"
            @focusin="preview(item.value as TreeEntry<T>, $event)"
            @pointerleave="emit('preview', undefined, $event.currentTarget)"
            @focusout="emit('preview', undefined, $event.currentTarget)"
            @vue:mounted="focusMounted"
            :item="item as FlattenedItem<TreeEntry<T>>"
            @select-tree-node="(treeNode, clickEvent) => emit('selectTreeNode', treeNode, clickEvent)"
            @context="node => emit('context', node)"
          >
            <template #icon="{ node }">
              <slot name="icon" :node>
                <i :class="node.icon" class="size-4 shrink-0 text-muted-foreground" />
              </slot>
            </template>
            <template #label="{ node }">
              <slot name="label" :node>{{ node.label }}</slot>
            </template>
            <template v-if="$slots.actions" #actions="{ node }">
              <slot name="actions" :node />
            </template>
          </TreeExplorerV2Node>
        </TreeVirtualizer>
      </div>
    </div>
  </TreeRoot>
</template>

<script setup lang="ts" generic="T">
import { onActivated, onDeactivated, onMounted, onBeforeUnmount, ref, useTemplateRef } from 'vue'
import type { FlattenedItem } from 'reka-ui'
import { TreeRoot, TreeVirtualizer } from '@/shared/ui'
import type { TreeEntry } from './treeTypes'
import TreeExplorerV2Node from './TreeExplorerV2Node.vue'

defineProps<{
  root: TreeEntry<T>
  dragNode?: (node: TreeEntry<T>, event: DragEvent) => void
  canDrag?: (node: TreeEntry<T>) => boolean
}>()
const expandedKeys = defineModel<string[]>('expandedKeys', { required: true })
const emit = defineEmits<{
  selectTreeNode: [treeNode: TreeEntry<T>, clickEvent: MouseEvent]
  context: [node: TreeEntry<T>]
  preview: [node: TreeEntry<T> | undefined, anchor: EventTarget | null]
}>()

function preview(node: TreeEntry<T>, event: FocusEvent | PointerEvent) {
  if ('pointerType' in event && event.pointerType === 'touch') return
  emit('preview', node, event.currentTarget)
}

// Reka observes its immediate parent. Keep that window bounded while the page
// owns a single scrollbar shared by the toolbar, favorites and catalog.
const rowHeight = 36
const space = useTemplateRef('space')
const viewport = useTemplateRef('viewport')
const height = ref<number | undefined>(0)
let panel: HTMLElement | null = null
let observer: ResizeObserver | undefined
let offset = 0
let pendingIndex: number | undefined

function focusMounted() {
  if (pendingIndex === undefined) return
  const row = viewport.value?.querySelector<HTMLElement>(`[data-index="${pendingIndex}"]`)
  if (!row) return
  pendingIndex = undefined
  row.focus({ preventScroll: true })
}

// Reka may focus the edge of the old window before the target row mounts.
function jump(event: KeyboardEvent, count: number) {
  if (!panel || !space.value || !(event.target instanceof HTMLElement)
    || event.target.role !== 'treeitem' || event.shiftKey || event.altKey || event.metaKey || event.ctrlKey
    || (event.key !== 'Home' && event.key !== 'End')) return
  event.preventDefault()
  event.stopPropagation()
  pendingIndex = event.key === 'Home' ? 0 : count - 1
  const rect = space.value.getBoundingClientRect()
  const bounds = panel.getBoundingClientRect()
  const padding = parseFloat(getComputedStyle(panel).scrollPaddingTop) || 0
  panel.scrollTop += event.key === 'Home' ? rect.top - bounds.top - padding : rect.bottom - bounds.bottom
  followPanel()
  focusMounted()
}

function followPanel() {
  const el = viewport.value
  if (!panel || !space.value || !el || !el.clientHeight) return
  const distance = panel.getBoundingClientRect().top - space.value.getBoundingClientRect().top
  el.scrollTop = Math.max(0, distance)
  offset = el.scrollTop
}

function followKeyboard() {
  const el = viewport.value
  if (!panel || !space.value || !el || el.scrollTop === offset || !el.clientHeight) return
  // Typeahead and arrow keys can scroll Reka's window directly.
  const distance = space.value.getBoundingClientRect().top - panel.getBoundingClientRect().top
  offset = el.scrollTop
  panel.scrollTop += distance + offset
}

function connect() {
  if (observer || !space.value) return
  panel = space.value.closest<HTMLElement>('[data-tree-scroll]')
  if (!panel) {
    height.value = undefined
    return
  }
  height.value = panel.clientHeight
  panel.addEventListener('scroll', followPanel, { passive: true })
  let hidden = false
  observer = new ResizeObserver(() => {
    if (panel?.clientHeight) height.value = panel.clientHeight
    const el = viewport.value
    if (!el?.clientHeight) {
      hidden = true
      return
    }
    followPanel()
    // After v-show, Chromium can restore scrollTop without notifying the virtualizer.
    if (hidden && el.scrollTop) el.dispatchEvent(new Event('scroll'))
    hidden = false
  })
  observer.observe(panel)
  observer.observe(space.value)
  // The favorites tree can change the catalog's offset without resizing it.
  if (panel.firstElementChild) observer.observe(panel.firstElementChild)
  if (viewport.value) observer.observe(viewport.value)
}
function disconnect() {
  pendingIndex = undefined
  panel?.removeEventListener('scroll', followPanel)
  panel = null
  observer?.disconnect()
  observer = undefined
}
onMounted(connect)
onActivated(connect)
onDeactivated(disconnect)
onBeforeUnmount(disconnect)
</script>

<style scoped>
.tree-viewport {
  position: sticky;
  top: 0;
  overflow: hidden;
  overflow-anchor: none;
}
</style>
