<script setup lang="ts">
import { onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'

import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import SoftwarePage from './SoftwarePage.vue'
import EnvironmentPage from './EnvironmentPage.vue'

defineProps<{ page: 'settings' | 'software' | 'environment'; owner: ReturnType<typeof useRuntimeStatus> }>()
const environment = useTemplateRef('environment')
defineExpose({ canLeave: () => environment.value?.canLeave() ?? true })
defineEmits<{ back: []; cancel: []; openSoftware: []; openEnvironment: [] }>()
const { t } = useI18n()
const heading = useTemplateRef('heading')
onMounted(() => heading.value?.focus({ preventScroll: true }))
</script>

<template>
  <EnvironmentPage v-if="page === 'environment'" ref="environment" :owner @back="$emit('back')" @cancel="$emit('cancel')" />
  <SoftwarePage v-else-if="page === 'software'" :owner="{
    softwareClient: owner.client, getRuntimeTarget: owner.runtimeTarget, getStorageTarget: owner.availableStorageTarget,
  }" @back="$emit('back')" />
  <section v-else class="ap-panel">
    <header ref="heading" class="ap-toolbar" tabindex="-1">
      <div class="ap-tools">
        <Button size="icon" variant="muted-textonly" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="$emit('back')" />
        <h3 class="ap-heading">{{ t(page) }}</h3>
      </div>
    </header>
    <button class="row" @click="$emit('openEnvironment')">
      <span>{{ t('environment') }}<small>{{ t('envHint') }}</small></span>
      <i class="icon-[lucide--chevron-right]" aria-hidden="true" />
    </button>
    <button v-if="page === 'settings'" class="row" @click="$emit('openSoftware')">
      <span>{{ t('software') }}<small>{{ t('softwareHint') }}</small></span>
      <i class="icon-[lucide--chevron-right]" aria-hidden="true" />
    </button>
  </section>
</template>

<style scoped>
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: transparent;
  color: inherit;
  width: 100%;
  text-align: start;
  padding: 0.75rem 0.5rem;
  border: none;
  border-radius: 0.5rem;
  cursor: pointer;
}
.row:hover { background: var(--accent); }
small, p { display: block; margin-top: 0.25rem; color: var(--muted-foreground); }
</style>
