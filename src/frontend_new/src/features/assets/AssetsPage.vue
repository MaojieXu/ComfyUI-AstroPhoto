<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ToggleGroup, ToggleGroupItem } from '@/shared/ui'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import CalibrationPage from '../calibration/CalibrationPage.vue'
import CaptureSessionsPage from '../captureSessions/CaptureSessionsPage.vue'
import AssetLibrary from './components/AssetLibrary.vue'

const { t } = useI18n()
const emit = defineEmits<{ operationAccepted: [operationId: number] }>()
defineProps<{
  owner: ReturnType<typeof useRuntimeStatus>
  sync: ReturnType<typeof useRuntimeSync>
}>()
const views = ['assetLibrary', 'sessions', 'calibration'] as const
const active = ref<typeof views[number]>('assetLibrary')
</script>

<template>
  <section class="assets">
    <ToggleGroup v-model="active" type="single" :roving-focus="false" :allow-empty="false" class="views" :aria-label="t('assets')">
      <ToggleGroupItem v-for="key in views" :key="key" :value="key">
        {{ t(key) }}
      </ToggleGroupItem>
    </ToggleGroup>
    <div
      v-for="key in views" v-show="key === active" :key="key"
      class="asset-view" data-tree-scroll role="region" :aria-label="t(key)"
    >
      <KeepAlive>
          <AssetLibrary v-if="key === 'assetLibrary' && key === active" :owner :sync @operation-accepted="emit('operationAccepted', $event)" />
          <CaptureSessionsPage v-else-if="key === 'sessions' && key === active" />
          <CalibrationPage v-else-if="key === 'calibration' && key === active" />
      </KeepAlive>
    </div>
  </section>
</template>

<style scoped>
.assets {
  display: flex;
  flex-direction: column;
  height: 100%;
  margin-inline: -1rem;
}
.views {
  flex: none;
  display: flex;
  margin: 0.5rem 1rem 0;
  gap: 0.125rem;
  background: var(--secondary);
  border-radius: 0.5rem;
  padding: 0.125rem;
}
.views :deep(button) {
  flex: 1 1 0;
  min-width: 0;
  height: auto;
  min-height: 2rem;
  padding: 0.25rem;
  white-space: normal;
  overflow-wrap: anywhere;
  font-size: var(--text-xs, 0.75rem);
  line-height: 1rem;
}
.views :deep([data-state="on"]) {
  color: var(--foreground);
  background: var(--background);
  border-radius: 0.375rem;
}
.asset-view {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding-inline: 1rem;
}
@container (width < 20rem) {
  .views { margin-inline: 0.5rem; }
}
</style>
