<script setup lang="ts">
import { computed, ref, useId } from 'vue';
import { useI18n } from 'vue-i18n';
import Input from '@comfyorg/design-system/input/Input';
import Textarea from '@comfyorg/design-system/textarea/Textarea';
import CalibrationPicker from './CalibrationPicker.vue';
import CaptureEquipment from './CaptureEquipment.vue';
import { useResource } from '../../shared/useResource';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import CaptureFields from './CaptureFields.vue';
import LibraryError from './LibraryError.vue';
import { listProjects } from './projects/api';
import {
    missingOwnership, catalogFromForm, frameTypes, type ImportForm,
} from './importForm';
import './assets.css';

const props = defineProps<{ form: ImportForm; disabled?: boolean; nameError?: boolean }>();
const equipment = ref<InstanceType<typeof CaptureEquipment>>();
const picker = ref<InstanceType<typeof CalibrationPicker>>();
const { t } = useI18n();
const nameId = useId(), projectId = useId(), frameTypeId = useId(), masterTypeId = useId();
const stateId = useId();

const form = computed(() => props.form);
const grouped = computed(() => form.value.kind === 'subframe_collection');
const capture = computed(() => grouped.value || form.value.kind === 'master_frame');
const purpose = computed(() => grouped.value ? form.value.frameType : form.value.masterType);
const ownershipMissing = computed(() => !!missingOwnership(catalogFromForm(form.value)));
const { resource: projects } = useResource(listProjects);
defineExpose({ catalog: () => catalogFromForm(props.form), pending: computed(() => !!equipment.value?.pending || !!picker.value?.pending || ownershipMissing.value),
  empty: computed(() => !props.form.name.trim()) });
</script>

<template>
  <div class="ap-import-form">
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.basicInformation') }}</h3>
      <div class="ap-asset-field">
        <label :for="nameId">{{ t('assetLibrary.fields.name') }}</label>
        <div class="ap-asset-field-value">
          <Input :id="nameId" v-model="form.name" maxlength="120" required :disabled="disabled"
            :aria-invalid="nameError || undefined" :aria-describedby="nameError ? 'ap-import-name-error' : 'ap-import-name-hint'" />
          <small id="ap-import-name-hint" class="ap-catalog-meta">{{ t('assetLibrary.uniqueAssetName') }}</small>
          <small v-if="nameError" id="ap-import-name-error" class="ap-asset-field-error">{{ t('errors.ASSET_NAME_CONFLICT') }}</small>
        </div>
      </div>
      <label v-if="grouped" :for="frameTypeId">{{ t('assetLibrary.catalogFields.frame_type') }}
        <ComfySingleSelect :id="frameTypeId" :label="t('assetLibrary.catalogFields.frame_type')" :value="form.frameType" :disabled="disabled"
          :options="frameTypes.map(value => ({ value, label: t('assetLibrary.values.' + value) }))" @change="form.frameType = $event" />
      </label>
      <label v-if="form.kind === 'master_frame'" :for="masterTypeId">{{ t('assetLibrary.facet.master_type') }}
        <ComfySingleSelect :id="masterTypeId" :label="t('assetLibrary.facet.master_type')" :value="form.masterType" :disabled="disabled"
          :options="['unknown', 'light', 'dark', 'bias', 'dark_flat', 'flat'].map(value => ({ value, label: value === 'light' ? t('assetLibrary.masterPurpose.light') : t('assetLibrary.values.' + value) }))"
          @change="form.masterType = $event" />
      </label>
      <label v-if="grouped" :for="stateId">{{ t('assetLibrary.fields.calibration_state') }}
        <ComfySingleSelect :id="stateId" :label="t('assetLibrary.fields.calibration_state')" :value="form.calibrationState" :disabled="disabled"
          :options="['unknown', 'uncalibrated', 'calibrated'].map(value => ({ value, label: t('assetLibrary.values.' + value) }))"
          @change="form.calibrationState = $event" />
      </label>
    </section>
    <CaptureEquipment v-if="capture && purpose !== 'unknown'" ref="equipment" :selection="form" :purpose="purpose" :disabled="disabled" quick />
    <CaptureFields v-if="capture" v-model="form.parameters" @binning-confirmed="form.binningConfirmed = true" />
    <small v-if="ownershipMissing" class="ap-catalog-meta">{{ t('assetLibrary.importOwnershipRequired') }}</small>
    <CalibrationPicker v-if="grouped" ref="picker" :form="form" :disabled="disabled" />
    <section class="ap-asset-section ap-asset-fields">
      <label>{{ t('assetLibrary.fields.notes') }}<Textarea v-model="form.notes" maxlength="4000" :rows="2" :disabled="disabled" /></label>
    </section>
    <section class="ap-asset-section ap-asset-fields">
      <h3>{{ t('assetLibrary.importProjectSection') }}</h3>
      <LibraryError v-if="projects.state === 'error'" :error="projects.error" />
      <label v-if="projects.state === 'ready'" :for="projectId">{{ t('assetLibrary.importProject') }}
        <ComfySingleSelect :id="projectId" :label="t('assetLibrary.importProject')" :value="form.projectId" :disabled="disabled"
          :options="[{ value: '', label: t('assetLibrary.values.unspecified') }, ...projects.data.map(item => ({ value: item.id, label: item.name }))]"
          @change="form.projectId = $event" />
      </label>
    </section>
  </div>
</template>

