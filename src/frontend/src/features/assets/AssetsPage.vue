<script setup lang="ts">
import { useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
const { t } = useI18n()
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import AssetLibrary from './components/AssetLibrary.vue'

defineProps<{ owner: ReturnType<typeof useRuntimeStatus>; sync: ReturnType<typeof useRuntimeSync> }>()
const emit = defineEmits<{ operationAccepted: [operationId: number] }>()
const library = useTemplateRef('library')
defineExpose({ openImportedAsset: (assetId: number) => library.value?.openImportedAsset(assetId) })
</script>

<template>
  <section class="assets" :aria-label="t('assetLibrary')">
    <AssetLibrary ref="library" :owner :sync @operation-accepted="emit('operationAccepted', $event)" />
  </section>
</template>

<style scoped>
.assets { display: flex; flex-direction: column; height: 100%; min-width: 0; }
</style>
