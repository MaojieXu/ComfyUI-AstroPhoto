<script setup lang="ts">
import { computed, ref, shallowRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { modelTransferProgress, requestSoftwareProducts, type ProductCatalog } from '@/api/softwareProducts'
import type { SoftwareExternal, SoftwarePickerOwner } from '@/api/software'
import FormItem from '@/shared/components/FormItem.vue'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Input, SingleSelect } from '@/shared/ui'

const props = defineProps<{
  owner: SoftwarePickerOwner
  bundleId: string
  managementKind: NonNullable<SoftwareExternal['productManagement']>
  disabled: boolean
  deviceIndex?: number
}>()
const emit = defineEmits<{ selectDevice: [deviceIndex: number] }>()
const { t } = useI18n()
const productCatalog = shallowRef<ProductCatalog>()
const activationCode = ref('')
const isActivationVisible = ref(false)
const pendingAction = ref('')
const hasRequestFailed = ref(false)
const completedAction = ref('')
const isBusy = computed(() => props.disabled || !!pendingAction.value || !!modelTransferProgress.value)
const statusLabels: Record<string, string> = {
  trial: 'productTrial', permanent: 'productPermanent', activated: 'productActivated', required: 'productRequired',
  expired: 'productExpired', revoked: 'productRevoked', deactivated: 'productDeactivated', offline: 'productOffline',
  detected: 'pluginDetected', missing: 'pluginMissing',
}
const managementTitles = { licenses: 'productLicenses', plugins: 'productPlugins', models: 'productModels' }
const modelStatusLabels: Record<string, string> = {
  missing: 'modelMissing', invalid: 'modelInvalid', ready: 'modelInstalled', update_available: 'modelUpdate',
}
const productFields = computed(() => productCatalog.value?.products.map(product => props.managementKind === 'models' ? {
  label: t(product.name === 'background-extraction' ? 'modelBackground' : 'modelDenoising'),
  value: [t(modelStatusLabels[product.status] ?? 'productUnknown'), product.installed,
    product.latest && product.latest !== product.installed ? t('modelLatest', { version: product.latest }) : '',
    completedAction.value === 'refresh' && !product.latest ? t('modelOffline') : ''].filter(Boolean).join(' · '),
} : {
  label: product.name,
  value: [t(statusLabels[product.status] ?? 'productUnknown', { count: product.days ?? 0 }),
    product.versions.length ? t('productVersions', { versions: product.versions.join(', ') }) : ''].filter(Boolean).join('\n'),
}) ?? [])
const deviceOptions = computed(() => productCatalog.value?.devices.map(device => ({
  value: String(device.index),
  name: device.index === 0 ? t('productAutoDevice') : device.name,
})) ?? [])

async function runProductAction(productAction: 'inspect' | 'refresh' | 'activate' | 'download') {
  if (pendingAction.value || (productAction !== 'inspect' && isBusy.value)) return
  pendingAction.value = productAction
  hasRequestFailed.value = false
  completedAction.value = ''
  const code = productAction === 'activate' ? activationCode.value.trim().replace(/[\s-]/g, '') : undefined
  activationCode.value = ''
  try {
    productCatalog.value = await requestSoftwareProducts(props.owner, props.bundleId, productAction, code)
    if (productAction === 'activate') isActivationVisible.value = false
    completedAction.value = productAction
  } catch {
    hasRequestFailed.value = true
  } finally {
    pendingAction.value = ''
  }
}
watch(() => props.bundleId, () => void runProductAction('inspect'), { immediate: true })
</script>

<template>
  <SettingGroup :title="t(managementTitles[managementKind])">
    <template #actions>
      <Button type="button" size="icon" icon="icon-[lucide--refresh-cw]" variant="muted-textonly"
        :aria-label="t('refresh')" :loading="pendingAction === 'inspect' || pendingAction === 'refresh'" :disabled="isBusy"
        @click="runProductAction(managementKind === 'models' ? 'refresh' : 'inspect')" />
    </template>
    <ResourceDetailFields :items="productFields" />
    <p v-if="managementKind === 'models'" role="status">{{ t('modelInstructions') }}</p>
    <template v-if="managementKind === 'licenses'">
      <FormItem v-if="deviceOptions.length" id="rc-astro-device" v-slot="{ control: deviceAttributes }" size="number"
        :label="t('productDevice')" @reset="emit('selectDevice', 0)">
        <SingleSelect v-bind="deviceAttributes" size="lg" :accessible-label="t('productDevice')" :disabled="isBusy"
          :options="deviceOptions" :model-value="String(deviceIndex)" @update:model-value="emit('selectDevice', Number($event))" />
      </FormItem>
      <div class="product-actions">
        <Button type="button" size="md" variant="secondary" :disabled="isBusy"
          @click="isActivationVisible = !isActivationVisible; activationCode = ''">{{ t('productManage') }}</Button>
        <Button type="button" size="md" variant="secondary" :disabled="isBusy" :loading="pendingAction === 'download'"
          @click="runProductAction('download')">{{ t('productDownload') }}</Button>
      </div>
      <template v-if="isActivationVisible">
        <Button as="a" variant="muted-textonly" href="https://www.rc-astro.com/account" target="_blank"
          rel="noopener noreferrer">{{ t('productGetCode') }}</Button>
        <FormItem id="rc-astro-activation" v-slot="{ control: activationAttributes }" size="notes" :label="t('productCode')">
          <Input v-bind="activationAttributes" v-model="activationCode" autocomplete="off" type="password" :disabled="isBusy" />
        </FormItem>
        <Button type="button" :disabled="isBusy || !/^[a-zA-Z]{8}$/.test(activationCode.replace(/[\s-]/g, ''))"
          :loading="pendingAction === 'activate'" @click="runProductAction('activate')">{{ t('productActivate') }}</Button>
      </template>
    </template>
    <InlineFeedback v-if="hasRequestFailed" severity="error" :message="t('productFailed')" />
    <p v-else-if="completedAction === 'download' || completedAction === 'activate'" role="status">
      {{ t(completedAction === 'download' ? 'productDownloaded' : 'productRefreshed') }}
    </p>
  </SettingGroup>
</template>

<style scoped>
.product-actions { display: flex; flex-wrap: wrap; gap: .5rem; }
</style>
