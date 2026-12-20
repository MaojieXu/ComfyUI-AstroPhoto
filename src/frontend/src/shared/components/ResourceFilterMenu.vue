<script setup lang="ts">
import { nextTick, onDeactivated, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  Button, menuContentClass, menuItemClass,
  DropdownMenuRoot, DropdownMenuTrigger, DropdownMenuPortal, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSub, DropdownMenuSubTrigger, DropdownMenuSubContent, DropdownMenuSeparator,
} from '@/shared/ui'

interface Section {
  key: string
  label: string
  separator?: boolean
  single?: boolean
  clear?: () => void
  options?: { label: string; checked: boolean; toggle: () => void }[]
}
const props = defineProps<{ label: string; disabled?: boolean; sections: Section[]; tags: { key: string }[] }>()
const emit = defineEmits<{ reset: []; section: [key: string] }>()
const open = defineModel<boolean>('open', { default: false })
const menu = ref<{ $el: HTMLElement }>()
const { t } = useI18n()
const section = ref('')
watch(section, key => emit('section', key))
function switchSection(key: string, show: boolean) {
  if (show || section.value === key) section.value = show ? key : ''
}
// Reka normally closes the entire menu on Escape. Return one level first.
watch(open, (value, _, cleanup) => {
  if (!value) {
    section.value = ''
    return
  }
  function escape(event: KeyboardEvent) {
    if (event.key !== 'Escape' || !section.value || event.isComposing) return
    event.preventDefault()
    event.stopPropagation()
    const trigger = menu.value?.$el.querySelector<HTMLElement>('[data-resource-section="' + section.value + '"]')
    section.value = ''
    void nextTick(() => trigger?.focus())
  }
  window.addEventListener('keydown', escape, true)
  cleanup(() => window.removeEventListener('keydown', escape, true))
})
watch(() => props.disabled, disabled => { if (disabled) open.value = false })
onDeactivated(() => { open.value = false })
</script>

<template>
  <DropdownMenuRoot v-model:open="open" :modal="false">
    <DropdownMenuTrigger as-child>
      <Button size="icon" :variant="tags.length ? 'primary' : 'secondary'" icon="icon-[lucide--list-filter]"
        :aria-label="label" :title="label" :disabled />
    </DropdownMenuTrigger>
    <DropdownMenuPortal>
      <DropdownMenuContent ref="menu" :class="menuContentClass" class="resource-menu astrophoto-scroll-surface" align="start" :side-offset="4" :collision-padding="8">
        <template v-for="group in sections" :key="group.key">
          <DropdownMenuSeparator v-if="group.separator" class="separator" />
          <DropdownMenuSub :open="section === group.key" @update:open="switchSection(group.key, $event)">
            <DropdownMenuSubTrigger :data-resource-section="group.key" :class="menuItemClass">
              {{ group.label }}
              <span class="grow" />
              <small v-if="tags.some(tag => tag.key === group.key)">{{ tags.filter(tag => tag.key === group.key).length }}</small>
              <i class="icon-[lucide--chevron-right] size-4 text-muted-foreground" />
            </DropdownMenuSubTrigger>
            <DropdownMenuPortal>
              <DropdownMenuSubContent :class="menuContentClass" class="resource-menu astrophoto-scroll-surface" :side-offset="4" :collision-padding="8">
                <template v-if="group.options">
                  <DropdownMenuItem v-if="group.clear" :class="menuItemClass" @select.prevent="group.clear()">
                    {{ t('resourceAny') }}<i v-if="!group.options.some(o => o.checked)" class="check icon-[lucide--check]" />
                  </DropdownMenuItem>
                  <DropdownMenuSeparator v-if="group.clear" class="separator" />
                  <DropdownMenuItem v-for="option in group.options" :key="option.label" :class="menuItemClass"
                    :role="group.single ? 'menuitemradio' : 'menuitemcheckbox'" :aria-checked="option.checked" @select.prevent="option.toggle()">
                    {{ option.label }}<i v-if="option.checked" class="check icon-[lucide--check]" />
                  </DropdownMenuItem>
                </template>
                <slot v-else :section-key="group.key" />
              </DropdownMenuSubContent>
            </DropdownMenuPortal>
          </DropdownMenuSub>
        </template>
        <slot name="additional" />
        <DropdownMenuSeparator class="separator" />
        <DropdownMenuItem :class="menuItemClass" :disabled="!tags.length" @select="emit('reset')">{{ t('clearFilters') }}</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenuPortal>
  </DropdownMenuRoot>
</template>

<style scoped>
.resource-menu {
  z-index: 1100;
  max-height: min(28rem, var(--reka-dropdown-menu-content-available-height, 85vh));
  max-width: min(19rem, 95vw);
  overflow-y: auto;
  overflow-wrap: anywhere;
}
.check { margin-left: auto; width: 1rem; height: 1rem; flex: none; }
.separator { height: 1px; margin: .25rem; background: var(--border); }
</style>
