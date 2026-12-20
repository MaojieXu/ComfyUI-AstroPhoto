<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import EquipmentActions from './EquipmentActions.vue'
import { ApiError } from '@/api/errors'
import RuntimeFeedback from '@/runtime/components/RuntimeFeedback.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button } from '@/shared/ui'
import { useDeviceDetail } from '../composables/useDeviceDetail'
import type { DeviceDetail, Owner, Sync } from '../model/types'

const { owner, sync, id, initial } = defineProps<{
  owner: Owner; sync: Sync; id: number; initial?: DeviceDetail; setupsAvailable: boolean
}>()
const emit = defineEmits<{ changed: [deleted: boolean]; back: []; edit: [device: DeviceDetail]; setup: [id: number] }>()
const { t } = useI18n()
const { state, refresh } = useDeviceDetail(owner, sync, id, owner.storageTarget(), initial)
const missing = computed(() => state.value.phase === 'failed' && state.value.error instanceof ApiError && state.value.error.status === 404)
const device = computed(() => missing.value || state.value.phase === 'unavailable' ? undefined : state.value.data?.device)
function changed(deleted: boolean) {
  if (!deleted) refresh()
  emit('changed', deleted)
}
</script>

<template>
  <section>
    <ResourceDetailHeader :title="device?.name ?? t('myDevices')" @back="emit('back')">
      <template #actions>
      <Button v-if="device" :disabled="state.phase !== 'ready'" variant="secondary" size="md" @click="$emit('edit', device)">{{ t('edit') }}</Button>
      <EquipmentActions v-if="device" :owner :record="device" :ready="state.phase === 'ready'" :setups-available
        @changed="changed" @setup="emit('setup', $event)" />
      </template>
    </ResourceDetailHeader>
    <span v-if="missing" role="alert">{{ t('recordGone') }}</span>
    <RuntimeFeedback v-else :runtime="owner.state.value" :offline="owner.offline.value" :query="state" capability="equipment"
      :actions="{ retry: refresh, checkStatus: sync.checkIdentity }" />
    <template v-if="device">
      <SettingGroup :title="t('basicInfo')">
        <ResourceDetailFields :items="[
          { label: t('type'), value: t(device.equipment_type) },
          { label: t('model'), value: device.product_name },
          { label: t('cfa'), value: device.equipment_type === 'camera' ? (device.specifications.cfa_pattern === 'other' ? t('otherPattern') : device.specifications.cfa_pattern ?? t('unspecified')) : null },
          { label: t('deviceStatus'), value: t(device.status) },
        ]" />
      </SettingGroup>
      <SettingGroup :title="t('linkedSetups')">
        <span v-if="!device.usage_summary.length">{{ t('noSetups') }}</span>
        <Button v-for="item in device.usage_summary" :key="item.id" size="md" variant="muted-textonly"
          :disabled="!setupsAvailable" @click="$emit('setup', item.id)">{{ item.name }}</Button>
      </SettingGroup>
      <SettingGroup v-if="device.notes" :title="t('notes')"><p>{{ device.notes }}</p></SettingGroup>
    </template>
  </section>
</template>

<style scoped>
span { color: var(--muted-foreground); }
p { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
