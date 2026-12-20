<script setup lang="ts">
import { onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'

defineProps<{ title: string; backDisabled?: boolean }>()
defineEmits<{ back: [] }>()
const { t } = useI18n()
const heading = useTemplateRef('heading')
onMounted(() => heading.value?.focus({ preventScroll: true }))
</script>

<template>
  <header ref="heading" class="ap-sticky-heading" tabindex="-1">
    <Button type="button" variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :disabled="backDisabled" :aria-label="t('back')" @click="$emit('back')" />
    <h3 class="ap-heading" :title>{{ title }}</h3>
    <slot name="actions" />
  </header>
</template>

<style scoped>
header { display: flex; align-items: center; gap: .5rem; flex-wrap: wrap; margin-bottom: .75rem; }
h3 { flex: 1; min-width: 3rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
header > :deep(button) { flex: none; }
</style>
