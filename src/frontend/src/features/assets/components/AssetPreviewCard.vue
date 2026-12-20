<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import AssetImagePreview from './AssetImagePreview.vue'
import { formatSize } from '../model/formatSize'
import type { AssetFile, AssetSummary, Owner } from '../model/types'

const props = defineProps<{ owner: Owner; asset: AssetSummary; frame?: { file: AssetFile; ordinal: number } }>()
const { t, locale } = useI18n()
const file = computed(() => props.frame?.file)
const isCalibration = computed(() => !file.value && ['master', 'capture'].includes(props.asset.role)
  && ['dark', 'dark_flat', 'flat', 'bias'].includes(props.asset.frame_type ?? ''))
const showOptics = computed(() => isCalibration.value && props.asset.frame_type === 'flat')
const properties = computed(() => file.value?.media_properties)
const sequence = computed(() => !file.value && props.asset.media_type === 'sequence')
const fileError = computed(() => file.value && !['unchecked', 'readable'].includes(file.value.read_state))
const calibration = computed(() => props.asset.is_calibrated === null ? 'undeclared' : props.asset.is_calibrated ? 'calibrated' : 'uncalibrated')

function duration(seconds: number) {
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor(seconds / 60) % 60
  const remainder = Number((seconds % 60).toPrecision(12))
  return [hours && hours + 'h', minutes && minutes + 'm', (remainder || !seconds) && remainder + 's'].filter(Boolean).join(' ')
}
</script>

<template>
  <div class="summary">
    <div v-if="file && fileError" class="file-error">{{ t('readState') }} · {{ t('read_' + file.read_state) }}</div>
    <AssetImagePreview v-else :owner :asset :file-id="file?.file_id" hover />
    <strong>{{ file?.name ?? asset.name }}</strong>
    <p v-if="isCalibration">{{ t('frame_' + asset.frame_type) }} · {{ t(asset.role === 'master' ? 'masters' : 'rawFrames') }}</p>
    <p v-else>{{ t(file ? 'assetFrameLabel' : asset.media_type === 'image' ? 'previewImage' : asset.media_type === 'sequence' ? 'imageSequence' : 'previewVideo') }} · {{ t(asset.frame_type ? 'frame_' + asset.frame_type : 'role_' + asset.role) }}</p>
    <dl v-if="frame">
      <dt>{{ t('frameSequence') }}</dt><dd>{{ asset.name }}</dd>
      <dt>{{ t('frameOrdinal') }}</dt><dd>{{ frame.ordinal }} / {{ asset.file_count }}</dd>
      <template v-if="frame.file.excluded != null">
        <dt>{{ t('frameParticipation') }}</dt><dd>{{ t(frame.file.excluded ? 'excluded' : 'frameIncluded') }}</dd>
      </template>
    </dl>
    <dl v-if="file">
      <dt>{{ t('frameFormat') }}</dt><dd>{{ file.file_format.toUpperCase() }}</dd>
      <template v-if="properties?.width && properties.height">
        <dt>{{ t('frameResolution') }}</dt><dd>{{ properties.width }} × {{ properties.height }}</dd>
      </template>
      <template v-if="properties?.bit_depth"><dt>{{ t('frameDepth') }}</dt><dd>{{ properties.bit_depth }} bit</dd></template>
      <dt>{{ t('frameSize') }}</dt><dd>{{ formatSize(file.size_bytes) }}</dd>
    </dl>
    <dl>
      <dt>{{ t('calibrationState') }}</dt><dd>{{ t('calibration_' + calibration) }}</dd>
      <template v-if="sequence">
        <dt>{{ t('assetFrameFiles') }}</dt><dd>{{ asset.file_count }}</dd>
        <dt>{{ t('excluded') }}</dt><dd>{{ asset.excluded_count }}</dd>
      </template>
      <template v-if="asset.target"><dt>{{ t('target') }}</dt><dd>{{ asset.target }}</dd></template>
      <template v-if="!file && asset.captured_at"><dt>{{ t('capturedAt') }}</dt><dd>{{ new Date(asset.captured_at).toLocaleString(locale) }}</dd></template>
      <template v-if="asset.exposure_s != null && (!isCalibration || asset.frame_type !== 'bias')"><dt>{{ t('exposure') }}</dt><dd>{{ asset.exposure_s }}</dd></template>
      <template v-if="isCalibration && asset.gain != null"><dt>{{ t('gain') }}</dt><dd>{{ asset.gain }}</dd></template>
      <template v-if="isCalibration && asset.temperature_c != null"><dt>{{ t('temperature') }}</dt><dd>{{ asset.temperature_c }}</dd></template>
      <template v-if="isCalibration && asset.bin != null"><dt>{{ t('bin') }}</dt><dd>{{ asset.bin }}</dd></template>
      <template v-if="sequence && asset.total_exposure_s != null"><dt>{{ t('assetExposureTotal') }}</dt><dd>{{ duration(asset.total_exposure_s) }}</dd></template>
      <template v-if="sequence && asset.unexcluded_exposure_s != null"><dt>{{ t('assetExposureUsed') }}</dt><dd>{{ duration(asset.unexcluded_exposure_s) }}</dd></template>
    </dl>
    <dl v-if="asset.camera_name || (showOptics && asset.primary_optics_name) || ((!isCalibration || showOptics) && asset.filter_name)">
      <template v-if="asset.camera_name"><dt>{{ t('camera') }}</dt><dd>{{ asset.camera_name }}</dd></template>
      <template v-if="showOptics && asset.primary_optics_name"><dt>{{ t('primaryOptics') }}</dt><dd>{{ asset.primary_optics_name }}</dd></template>
      <template v-if="(!isCalibration || showOptics) && asset.filter_name"><dt>{{ t('filter') }}</dt><dd>{{ asset.filter_name }}</dd></template>
    </dl>
  </div>
</template>

<style scoped>
.summary { padding: .75rem; font-size: .75rem; line-height: 1.45; }
.file-error { color: var(--muted-foreground); margin-bottom: .5rem; }
strong { display: block; font-size: .875rem; font-weight: 600; }
p, dt { color: var(--muted-foreground); }
p { margin-top: .25rem; }
dl { display: grid; grid-template-columns: minmax(0, 46%) minmax(0, 1fr); gap: .375rem .5rem; border-top: 1px solid var(--border); margin-top: .625rem; padding-top: .625rem; }
dd { margin: 0; text-align: right; font-variant-numeric: tabular-nums; }
</style>
