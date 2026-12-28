<script setup lang="ts">
import { onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'

import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import SoftwarePage from './SoftwarePage.vue'
import EnvironmentPage from './EnvironmentPage.vue'
import StorageManagementPage from './StorageManagementPage.vue'
import SettingsNavigationRow from './components/SettingsNavigationRow.vue'

defineProps<{ settingsPageName: 'settings' | 'storage' | 'software' | 'environment'; owner: ReturnType<typeof useRuntimeStatus> }>()
const environmentPage = useTemplateRef('environmentPage')
const storageManagementPage = useTemplateRef('storageManagementPage')
defineExpose({ canLeave: () => storageManagementPage.value?.canLeave() ?? environmentPage.value?.canLeave() ?? true })
defineEmits<{ back: []; cancel: []; openSoftware: []; openEnvironment: []; openStorage: [] }>()
const { t } = useI18n()
const heading = useTemplateRef('heading')
onMounted(() => heading.value?.focus({ preventScroll: true }))
</script>

<template>
  <EnvironmentPage v-if="settingsPageName === 'environment'" ref="environmentPage" :owner @back="$emit('back')" @cancel="$emit('cancel')" />
  <StorageManagementPage v-else-if="settingsPageName === 'storage'" ref="storageManagementPage" :owner @back="$emit('back')" />
  <SoftwarePage v-else-if="settingsPageName === 'software'" :owner="{
    softwareClient: owner.client, getRuntimeTarget: owner.runtimeTarget, getStorageTarget: owner.availableStorageTarget,
  }" @back="$emit('back')" />
  <section v-else class="ap-panel">
    <header ref="heading" class="ap-toolbar" tabindex="-1">
      <div class="ap-tools">
        <Button size="icon" variant="muted-textonly" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="$emit('back')" />
        <h3 class="ap-heading">{{ t('settings') }}</h3>
      </div>
    </header>
    <SettingsNavigationRow :title="t('environment')" :description="t('envHint')" @click="$emit('openEnvironment')" />
    <SettingsNavigationRow :title="t('storageTitle')" :description="t('storageHint')" @click="$emit('openStorage')" />
    <SettingsNavigationRow :title="t('software')" :description="t('softwareHint')" @click="$emit('openSoftware')" />
  </section>
</template>
