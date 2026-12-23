<script setup lang="ts">
import FormItem from '@/shared/components/FormItem.vue'
import { computed, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Switch } from '@/shared/ui'
import AssetSummaryRow from './AssetSummaryRow.vue'
import AssetImportFiles from './AssetImportFiles.vue'
import type { AssetImportFlow } from '../composables/useAssetImport'

const props = defineProps<{
  flow: AssetImportFlow
  combining: boolean
  reason: (code: string) => string
  size: (bytes: number) => string
}>()
const duplicatesId = useId()
const { t } = useI18n()
const flow = computed(() => props.flow)
const affected = computed(() => flow.value.activeItems.filter(item => item.blockers.length))
const duplicates = computed(() => !props.combining && (flow.value.keepDuplicates || flow.value.activeItems.some(item =>
  item.duplicate_of != null || item.blockers.includes('duplicate_requires_selection'))))
const calibration = computed(() => flow.value.plan?.blockers.find(code => ['confirm_calibrated', 'confirm_uncalibrated'].includes(code)))
const warnings = computed(() => {
  const values = new Set(flow.value.plan?.warnings)
  for (const item of flow.value.activeItems) {
    if (item.source_format === 'fits' && (item.action === 'to_fits' || item.action === 'to_npy')) values.add('primary')
  }
  return [...values].map(code => code === 'primary' ? t('importFitsNote') : props.reason(code))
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
          <strong v-if="affected.length">{{ t('importWarningCount', { count: affected.length }) }}</strong>
          <p v-for="code in flow.plan.blockers" :key="code">{{ reason(code) }}</p>
          <Button v-if="!flow.plan.append_to && !affected.length && flow.plan.blockers.some(code => code.includes('equipment'))"
            size="sm" variant="secondary" :disabled="!flow.canReview" @click="flow.editPlanDetails()">{{ t('importFill') }}</Button>
          <p v-if="flow.plan.blockers.includes('insufficient_space') && flow.plan.estimated_peak_bytes != null && flow.plan.available_bytes != null">
            {{ t('importSpace', { need: size(flow.plan.estimated_peak_bytes), free: size(flow.plan.available_bytes) }) }}
          </p>
          <Button v-if="calibration" variant="secondary" size="sm" :disabled="!flow.canReview"
            @click="flow.isCalibrated = calibration === 'confirm_calibrated'; flow.rerecheck()">
            {{ t('confirmSharedCalibration') }}
          </Button>
        </div>
        <p v-for="warning in warnings" :key="warning">{{ warning }}</p>
      </template>
      <FormItem v-if="duplicates" :id="duplicatesId" v-slot="{ control }" size="compact"
        :label="t('keepDuplicates')" :tooltip="t('helpDuplicates')">
        <Switch v-bind="control" v-model="flow.keepDuplicates" :aria-label="t('keepDuplicates')" :disabled="flow.busy" />
      </FormItem>
      <details v-if="combining && flow.plan.prefill_sources?.length" :open="flow.plan.prefill_sources.length <= 3">
        <AssetSummaryRow>{{ t('copiedValuesFrom', { count: flow.plan.prefill_sources.length }) }}</AssetSummaryRow>
        <span v-for="source in flow.plan.prefill_sources" :key="source.asset_id">
          {{ source.name || t('assetNumber', { id: source.asset_id }) }} · {{ t('rowVersion', { version: source.row_version }) }}
        </span>
      </details>
    </div>
    <AssetImportFiles :flow review />
  </template>
</template>

<style scoped>
.notices { display: grid; gap: .5rem; font-size: .875rem; color: var(--muted-foreground); }
.notices:not(:empty) { margin-bottom: .75rem; }
.notices span { display: block; }
[role=alert] { color: var(--destructive); }
</style>
