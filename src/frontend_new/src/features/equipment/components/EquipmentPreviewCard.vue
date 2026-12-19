<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Device, EquipmentSetup } from '../model/types'

const props = defineProps<{ item: Device | EquipmentSetup }>()
const { t } = useI18n()
const fields = computed(() => {
  const item = props.item
  if ('equipment_type' in item)
    return item.name.trim().toLowerCase() === item.product_name.trim().toLowerCase()
      ? [] : [{ label: 'model', values: [item.product_name] }]
  const summary = item.summary
  return [
    { label: 'camera', values: [summary.camera] },
    { label: 'primary_optics', values: summary.primary_optics ? [summary.primary_optics] : [] },
    { label: 'optical_accessory', values: summary.accessories },
    { label: 'filter', values: summary.filters },
    { label: 'other', values: summary.others },
  ].filter(group => group.values.length)
})
const status = computed(() => {
  const item = props.item
  if ('equipment_type' in item || item.status === 'inactive') return item.status
  return item.availability.available ? 'gearAvailable' : 'gearUnavailable'
})
const visibleLimit = 3
</script>

<template>
  <div class="gear-preview">
    <strong>{{ item.name }}</strong>
    <p>{{ t('equipment_type' in item ? item.equipment_type : 'equipmentSetup') }} · {{ t(status) }}</p>
    <template v-if="'availability' in item">
      <p v-if="item.availability.blockers.some(reason => reason.code !== 'setup_inactive')" class="warning">{{ t('gearBlocked') }}</p>
      <p v-if="item.availability.warnings.length" class="warning">{{ t('gearWarning') }}</p>
    </template>
    <dl v-if="fields.length">
      <div v-for="field in fields" :key="field.label">
        <dt>{{ t(field.label) }}</dt>
        <dd v-for="(value, index) in field.values.slice(0, visibleLimit)" :key="index">{{ value }}</dd>
        <dd v-if="field.values.length > visibleLimit">{{ t('gearMore', { count: field.values.length - visibleLimit }) }}</dd>
      </div>
    </dl>
  </div>
</template>

<style scoped>
.gear-preview { padding: .75rem; line-height: 1.45; font-size: .75rem; overflow-wrap: anywhere; }
strong { display: block; font-size: .875rem; font-weight: 600; }
p, dt { color: var(--muted-foreground); }
p { margin-top: .25rem; }
.warning { color: var(--foreground); }
dl { display: grid; gap: .5rem; border-top: 1px solid var(--border); margin-top: .625rem; padding-top: .625rem; }
dd { margin: 0; }
</style>
