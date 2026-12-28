<script setup lang="ts">
import FormItem from '@/shared/components/FormItem.vue'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Switch } from '@/shared/ui'
import DisclosureRow from '@/shared/components/DisclosureRow.vue'
import AssetImportFiles from './AssetImportFiles.vue'
import type { AssetImportFlow } from '../composables/useAssetImport'

const props = defineProps<{
  flow: AssetImportFlow
  isCombiningImages: boolean
  formatMediaReason: (code: string) => string
  formatBytes: (bytes: number) => string
}>()
const duplicatesId = useId()
const { t } = useI18n()
const flow = computed(() => props.flow)
const blockedItems = computed(() => flow.value.activeItems.filter(importItem => importItem.blockers.length))
const duplicates = computed(() => !props.isCombiningImages && (flow.value.shouldKeepDuplicates || flow.value.activeItems.some(importItem =>
  importItem.duplicate_of != null || importItem.blockers.includes('duplicate_requires_selection'))))
const calibration = computed(() => flow.value.plan?.blockers.find(code => ['confirm_calibrated', 'confirm_uncalibrated'].includes(code)))
const warnings = computed(() => {
  const warningCodes = new Set(flow.value.plan?.warnings)
  for (const importItem of flow.value.activeItems) {
    if (importItem.source_format === 'fits' && importItem.action === 'to_zarr') warningCodes.add('primary')
  }
  return [...warningCodes].map(code => code === 'primary' ? t('importFitsNote') : props.formatMediaReason(code))
})
</script>

<template>
  <template v-if="flow.plan">
    <div class="notices">
      <p v-if="flow.plan.ignored_count">{{ t('importIgnored', { count: flow.plan.ignored_count }) }}</p>
      <p v-if="flow.selectionEdited" role="status">{{ t('importReordering') }}</p>
      <template v-else>
        <div v-if="flow.changedPlan" role="status">
          <strong>{{ t('importUpdated') }}</strong>
          <p v-if="flow.mediaType === 'sequence'">{{ t('importFinalName', { name: flow.activeItems[0]?.asset_name }) }}</p>
        </div>
        <div v-if="!flow.plan.allowed" role="alert">
          <strong v-if="blockedItems.length">{{ t('importWarningCount', { count: blockedItems.length }) }}</strong>
          <p v-for="code in flow.plan.blockers" :key="code">{{ formatMediaReason(code) }}</p>
          <Button v-if="!flow.plan.append_to && !blockedItems.length && flow.plan.blockers.some(code => code.includes('equipment'))"
            size="sm" variant="secondary" :disabled="!flow.canReview" @click="flow.editPlanDetails()">{{ t('importFill') }}</Button>
          <p v-if="flow.plan.blockers.includes('insufficient_space') && flow.plan.estimated_peak_bytes != null && flow.plan.available_bytes != null">
            {{ t('importSpace', { need: formatBytes(flow.plan.estimated_peak_bytes), free: formatBytes(flow.plan.available_bytes) }) }}
          </p>
          <Button v-if="calibration" variant="secondary" size="sm" :disabled="!flow.canReview"
            @click="flow.isCalibrated = calibration === 'confirm_calibrated'; flow.refreshEditedPlan()">
            {{ t('confirmSharedCalibration') }}
          </Button>
        </div>
        <p v-for="warningTextKey in warnings" :key="warningTextKey">{{ warningTextKey }}</p>
      </template>
      <FormItem v-if="duplicates" :id="duplicatesId" v-slot="{ control: duplicateSwitchControl }" size="compact"
        :label="t('keepDuplicates')" :tooltip="t('helpDuplicates')">
        <Switch v-bind="duplicateSwitchControl" v-model="flow.shouldKeepDuplicates" :aria-label="t('keepDuplicates')" :disabled="flow.busy" />
      </FormItem>
      <details v-if="isCombiningImages && flow.plan.prefill_sources?.length" :open="flow.plan.prefill_sources.length <= 3">
        <DisclosureRow>{{ t('copiedValuesFrom', { count: flow.plan.prefill_sources.length }) }}</DisclosureRow>
        <span v-for="prefillSource in flow.plan.prefill_sources" :key="prefillSource.asset_id">
          {{ prefillSource.name || t('assetNumber', { id: prefillSource.asset_id }) }} · {{ t('rowVersion', { version: prefillSource.row_version }) }}
        </span>
      </details>
    </div>
    <AssetImportFiles :flow is-reviewing-plan />
  </template>
</template>

<style scoped>
.notices { display: grid; gap: .5rem; font-size: .875rem; color: var(--muted-foreground); }
.notices:not(:empty) { margin-bottom: .75rem; }
.notices span { display: block; }
[role=alert] { color: var(--destructive); }
</style>
