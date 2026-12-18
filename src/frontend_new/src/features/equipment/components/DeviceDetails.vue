<script setup lang="ts">
import { computed, onMounted, onScopeDispose, shallowRef, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import RequestReference from '@/runtime/components/RequestReference.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button } from '@/shared/ui'
import { specifications, units } from '../model/deviceSpecifications'
import { equipmentService } from '../services/equipmentService'
import type { DeviceDetail } from '../model/types'

const props = defineProps<{ client: ApiClient, id: string, initial?: DeviceDetail }>()
defineEmits<{ back: [], edit: [device: DeviceDetail] }>()
const { t } = useI18n()
const device = shallowRef(props.initial)
const failure = shallowRef<unknown>()
const controller = new AbortController()
const heading = useTemplateRef('heading')
const fields = computed(() => {
  const current = device.value
  if (!current) return []
  return specifications[current.equipment_type].flatMap(key => {
    const value = current[key]
    if (value == null) return []
    const unit = units[key as keyof typeof units]
    const text = key === 'sensor_color' ? t(String(value)) : String(value)
    return [{ key, text: unit ? text + ' ' + unit : text }]
  })
})

async function load() {
  failure.value = undefined
  try {
    device.value = await equipmentService(props.client).detail(props.id, controller.signal)
  } catch (error) {
    if (!controller.signal.aborted) failure.value = error
  }
}

onMounted(() => {
  heading.value?.focus({ preventScroll: true })
  if (!device.value) void load()
})
onScopeDispose(() => controller.abort())
</script>

<template>
  <section>
    <header ref="heading" class="ap-sticky-heading" tabindex="-1">
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="$emit('back')" />
      <h3 class="ap-heading">{{ device?.name ?? t('myDevices') }}</h3>
      <Button v-if="device" variant="secondary" size="md" @click="$emit('edit', device)">{{ t('edit') }}</Button>
    </header>
    <template v-if="device">
      <SettingGroup :title="t('basicInfo')">
        <dl>
          <dt>{{ t('type') }}</dt><dd>{{ t(device.equipment_type) }}</dd>
          <dt>{{ t('model') }}</dt><dd>{{ device.product_name }}</dd>
          <template v-if="device.notes">
            <dt>{{ t('notes') }}</dt><dd>{{ device.notes }}</dd>
          </template>
        </dl>
      </SettingGroup>
      <SettingGroup v-if="fields.length" :title="t('specs')">
        <dl>
          <template v-for="field in fields" :key="field.key">
            <dt>{{ t(field.key) }}</dt><dd>{{ field.text }}</dd>
          </template>
        </dl>
      </SettingGroup>
      <SettingGroup :title="t('trains')">
        <span v-if="!device.usage_summary.length">{{ t('noTrains') }}</span>
        <span v-for="train in device.usage_summary" :key="train.train_id">{{ train.name }}</span>
      </SettingGroup>
    </template>
    <div v-else-if="failure" class="ap-line" role="alert">
      <span>{{ t('failedDetail') }} <RequestReference :error="failure" /></span>
      <Button size="md" variant="secondary" @click="load">{{ t('retry') }}</Button>
    </div>
    <span v-else role="status">{{ t('deviceLoading') }}</span>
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
dd {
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
