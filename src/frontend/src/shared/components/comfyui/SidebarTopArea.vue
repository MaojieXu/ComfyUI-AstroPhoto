<!-- Adapted from ComfyUI_frontend c62d747, src/components/sidebar/tabs/SidebarTopArea.vue (GPL-3.0). -->
<template>
  <div class="sidebar-top-area flex items-center gap-2 px-4 py-2">
    <div class="min-w-0 flex-1">
      <slot />
    </div>
    <div v-if="$slots.actions" class="flex shrink-0 items-center gap-2">
      <slot name="actions" />
    </div>
  </div>
</template>

<style scoped>
.sidebar-top-area.ap-toolbar {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.5rem 1rem;
}
.sidebar-top-area > :first-child { flex: 1; min-width: 0; }
.sidebar-top-area > :nth-child(2) { display: flex; flex: none; gap: 0.5rem; }
.sidebar-top-area > :nth-child(2) :deep(> button) { width: 32px; height: 32px; flex: none; }
.sidebar-top-area > :first-child :deep(input) { min-width: 0; max-width: 100%; box-sizing: border-box; }
</style>
