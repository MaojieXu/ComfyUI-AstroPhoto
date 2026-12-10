<template>
  <SearchableSingleSelect
    v-if="searchable && searchLabel !== undefined && emptyText !== undefined"
    v-model="selectedItem"
    v-bind="attrsWithoutClass"
    :class="attrsClass"
    :label
    :accessible-label
    :search-label
    :empty-text
    :options
    :size
    :invalid
    :loading
    :disabled
    :search-placeholder
    :list-max-height
    :popover-min-width
    :popover-max-width
    :content-style
  >
    <template #icon><slot name="icon" /></template>
  </SearchableSingleSelect>

  <SelectRoot v-else v-model="selectedItem" v-model:open="isOpen" :disabled>
    <SelectTrigger
      v-bind="attrsWithoutClass"
      :aria-label="accessibleLabel"
      :aria-busy="loading || undefined"
      :aria-invalid="invalid || undefined"
      :class="
        cn(
          selectTriggerVariants({
            size,
            border: invalid ? 'invalid' : 'none'
          }),
          attrsClass
        )
      "
    >
      <div
        :class="
          cn(
            'flex flex-1 items-center gap-2 overflow-hidden py-2 pl-2',
            size === 'md' ? 'text-xs' : 'text-sm'
          )
        "
      >
        <i
          v-if="loading"
          class="icon-[lucide--loader-circle] shrink-0 animate-spin text-muted-foreground"
        />
        <slot v-else name="icon" />
        <SelectValue v-if="selectedOption" :placeholder="label" class="truncate">{{ selectedOption.name }}</SelectValue>
        <SelectValue v-else :placeholder="label" class="truncate" />
      </div>
      <div :class="selectDropdownClass">
        <i class="icon-[lucide--chevron-down] text-muted-foreground" />
      </div>
    </SelectTrigger>

    <SelectPortal>
      <SelectContent
        position="popper"
        :side-offset="8"
        align="start"
        :style="[optionStyle, contentStyle]"
        :class="cn(selectContentClass, 'min-w-(--reka-select-trigger-width)', contentClass)"
        @keydown="onContentKeydown"
      >
        <SelectViewport
          :style="{ maxHeight: `min(${listMaxHeight}, 50vh)` }"
          class="scrollbar-custom w-full"
        >
          <SelectItem
            v-for="opt in options"
            :key="opt.value"
            :value="opt.value"
            :title="opt.name"
            :disabled="opt.disabled"
            :class="selectItemVariants({ layout: 'single' })"
          >
            <div v-if="opt.description" class="ap-select-option-details">
              <SelectItemText class="truncate">{{ opt.name }}</SelectItemText>
              <small>{{ opt.description }}</small>
            </div>
            <SelectItemText v-else class="truncate">{{ opt.name }}</SelectItemText>
            <SelectItemIndicator
              class="flex shrink-0 items-center justify-center"
            >
              <i
                class="icon-[lucide--check] text-foreground"
                aria-hidden="true"
              />
            </SelectItemIndicator>
          </SelectItem>
        </SelectViewport>
      </SelectContent>
    </SelectPortal>
  </SelectRoot>
</template>

<script setup lang="ts">
import {
  SelectContent,
  SelectItem,
  SelectItemIndicator,
  SelectItemText,
  SelectRoot,
  SelectTrigger,
  SelectValue,
  SelectViewport,
  SelectPortal
} from 'reka-ui'
import { computed, ref } from 'vue'

import {
  selectContentClass,
  selectDropdownClass,
  selectItemVariants,
  selectTriggerVariants,
  stopEscapeToDocument
} from '../select.variants'
import type { SingleSelectProps } from './types'
import { useAttrsClass } from '../composables/useAttrsClass'
import { usePopoverSizing } from '../composables/usePopoverSizing'
import { cn } from '../tailwind-utils'

import SearchableSingleSelect from './SearchableSingleSelect.vue'

defineOptions({
  inheritAttrs: false
})
const { attrsClass, attrsWithoutClass } = useAttrsClass()

const {
  label,
  accessibleLabel,
  searchLabel,
  emptyText,
  options = [],
  size = 'lg',
  invalid = false,
  loading = false,
  disabled = false,
  searchable = false,
  searchPlaceholder,
  listMaxHeight = '28rem',
  popoverMinWidth,
  popoverMaxWidth,
  contentStyle,
  contentClass
} = defineProps<SingleSelectProps>()

const selectedItem = defineModel<string | number | undefined>({
  required: true
})
const selectedOption = computed(() => options.find(option => option.value === selectedItem.value))

const isOpen = ref(false)

function onContentKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') {
    stopEscapeToDocument(event)
    isOpen.value = false
  }
}

const optionStyle = usePopoverSizing({
  minWidth: popoverMinWidth,
  maxWidth: popoverMaxWidth
})
</script>

<style scoped>
.ap-select-option-details {
  min-width: 0;
  display: grid;
}
.ap-select-option-details small {
  white-space: normal;
  overflow-wrap: anywhere;
}
</style>
