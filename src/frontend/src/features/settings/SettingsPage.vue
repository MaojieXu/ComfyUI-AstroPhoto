<script setup lang="ts">
import { onMounted, ref, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button } from '@/shared/ui'

import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import SoftwarePage from './SoftwarePage.vue'
import EnvironmentPage from './EnvironmentPage.vue'
import StorageManagementPage from './StorageManagementPage.vue'
import ResourceNavigationRow from '@/shared/components/ResourceNavigationRow.vue'

import type { SettingsPageName } from './environment'
const props = defineProps<{ settingsPageName: SettingsPageName; owner: ReturnType<typeof useRuntimeStatus> }>()
const isCacheOpen = ref(false)
watch(() => props.settingsPageName, () => { isCacheOpen.value = false })
const environmentPage = useTemplateRef('environmentPage')
const storageManagementPage = useTemplateRef('storageManagementPage')
defineExpose({ canLeave: async () => (await storageManagementPage.value?.canLeave() ?? true) && (await environmentPage.value?.canLeave() ?? true) })
defineEmits<{ back: []; cancel: []; openPage: [pageName: SettingsPageName] }>()
const { t } = useI18n()
const heading = useTemplateRef('heading')
onMounted(() => heading.value?.focus({ preventScroll: true }))
</script>

<template>
  <template v-if="settingsPageName === 'performance' || settingsPageName === 'preview' || settingsPageName === 'ai' || settingsPageName === 'library'">
    <EnvironmentPage :key="settingsPageName" v-show="!isCacheOpen" ref="environmentPage" :owner :section-name="settingsPageName" @open-cache="isCacheOpen = true" @back="$emit('back')" @cancel="$emit('cancel')">
      <slot name="connection" />
    </EnvironmentPage>
    <StorageManagementPage v-if="isCacheOpen" ref="storageManagementPage" :owner is-cache-entry @back="isCacheOpen = false" />
  </template>
  <StorageManagementPage v-else-if="settingsPageName === 'storage'" ref="storageManagementPage" :owner @open-library="$emit('openPage', 'library')" @back="$emit('back')" />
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
    <ResourceNavigationRow :title="t('performanceSettings')" :description="t('performanceHint')" @click="$emit('openPage', 'performance')" />
    <ResourceNavigationRow :title="t('envPreview')" :description="t('previewSettingsHint')" @click="$emit('openPage', 'preview')" />
    <ResourceNavigationRow :title="t('storageTitle')" :description="t('storageHint')" @click="$emit('openPage', 'storage')" />
    <ResourceNavigationRow :title="t('software')" :description="t('softwareHint')" @click="$emit('openPage', 'software')" />
    <ResourceNavigationRow :title="t('envAI')" :description="t('aiSettingsHint')" @click="$emit('openPage', 'ai')" />
  </section>
</template>
