<script setup lang="ts">
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { onMounted, onUnmounted, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { formatSize } from '@/shared/formatSize'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { parseDetails, path } from '../environment'

const props = defineProps<{ owner: ReturnType<typeof useRuntimeStatus> }>()
const { t } = useI18n()
const diagnosticController = new AbortController()
const storageDetails = shallowRef<ReturnType<typeof parseDetails>>()
const diagnosticFailure = shallowRef<unknown>()
onMounted(async () => {
  try {
    storageDetails.value = await props.owner.client.json(path, {
      target: props.owner.runtimeTarget(), signal: diagnosticController.signal, cache: 'no-store', parse: parseDetails,
    })
  } catch (diagnosticError) {
    diagnosticFailure.value = diagnosticError
  }
})
onUnmounted(() => diagnosticController.abort())
</script>

<template>
  <InlineFeedback v-if="diagnosticFailure" severity="error" :message="t('envChecksUnavailable')" />
  <p v-else-if="!storageDetails">{{ t('loading') }}</p>
  <template v-else-if="storageDetails.diagnostics">
    <ResourceDetailFields :items="[
      { label: t('envDatabase'), value: storageDetails.diagnostics.available
        ? storageDetails.diagnostics.database + ' ' + storageDetails.diagnostics.version + ' · ' + t('envOnline') : t('envUnavailable') },
      { label: t('envDatabaseSize'), value: storageDetails.diagnostics.database_bytes === undefined ? '—' : formatSize(storageDetails.diagnostics.database_bytes) },
      { label: t('envAssets'), value: typeof storageDetails.storage.registered === 'number' ? formatSize(storageDetails.storage.registered) : '—' },
    ]" />
    <SettingGroup :title="t('envDependencies')">
      <ResourceDetailFields :items="storageDetails.diagnostics.dependencies.map(dependencyEntry => ({
        label: dependencyEntry.name, value: [dependencyEntry.version, t('envDependency_' + dependencyEntry.status)].filter(Boolean).join(' · '),
      }))" />
    </SettingGroup>
  </template>
  <p v-else>{{ t('envChecksUnavailable') }}</p>
</template>
