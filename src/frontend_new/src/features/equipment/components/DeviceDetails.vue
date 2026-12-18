<script setup lang="ts">
import { computed, onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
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
const heading = useTemplateRef('heading')
onMounted(() => heading.value?.focus({ preventScroll: true }))
</script>

<template>
  <section>
    <header ref="heading" class="ap-sticky-heading" tabindex="-1">
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="$emit('back')" />
      <h3 class="ap-heading">{{ device?.name ?? t('myDevices') }}</h3>
      <Button v-if="device" :disabled="state.phase !== 'ready'" variant="secondary" size="md" @click="$emit('edit', device)">{{ t('edit') }}</Button>
      <EquipmentActions v-if="device" :owner :record="device" :ready="state.phase === 'ready'" :setups-available
        @changed="changed" @setup="emit('setup', $event)" />
    </header>
    <span v-if="missing" role="alert">{{ t('recordGone') }}</span>
    <RuntimeFeedback v-else :runtime="owner.state.value" :offline="owner.offline.value" :query="state" capability="equipment"
      :actions="{ retry: refresh, checkStatus: sync.checkIdentity }" />
    <template v-if="device">
      <SettingGroup :title="t('basicInfo')">
        <dl>
          <dt>{{ t('type') }}</dt><dd>{{ t(device.equipment_type) }}</dd>
          <dt>{{ t('model') }}</dt><dd>{{ device.product_name }}</dd>
          <template v-if="device.equipment_type === 'camera'">
            <dt>{{ t('cfa') }}</dt><dd>{{ device.specifications.cfa_pattern === 'other' ? t('otherPattern') : device.specifications.cfa_pattern ?? t('unspecified') }}</dd>
          </template>
          <dt>{{ t('deviceStatus') }}</dt><dd>{{ t(device.status) }}</dd>
        </dl>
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
header {
  flex-wrap: wrap;
  display: flex;
  gap: 0.5rem;
  align-items: center;
  margin-bottom: 0.75rem;
}
h3 { flex: 1; min-width: 4rem; }
dl {
  margin: 0.5rem 0 0;
  display: grid;
  grid-template-columns: 2fr 3fr;
  gap: 1rem 0.5rem;
}
dt, span {
  color: var(--muted-foreground);
}
dd, p {
  overflow-wrap: anywhere;
  margin: 0;
  text-align: end;
  white-space: pre-wrap;
  font-variant-numeric: tabular-nums;
}
@container (width < 18rem) {
  dl {
    grid-template-columns: minmax(0, 1fr);
    gap: 0.25rem;
  }
  dd {
    text-align: start;
    margin-bottom: 0.5rem;
  }
}
</style>
