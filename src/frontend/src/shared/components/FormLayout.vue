<template>
  <div class="ap-form-layout"><slot /></div>
</template>

<style scoped>
.ap-form-layout {
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  gap: .75rem;
  min-width: 0;
  max-width: 47.5rem;
  overflow-wrap: anywhere;
}
.ap-form-layout > :slotted(*) { min-width: 0; flex: none; }
.ap-form-layout :deep(:is(input, textarea, select, button)) { scroll-margin-block: 4rem 6rem; }
</style>
