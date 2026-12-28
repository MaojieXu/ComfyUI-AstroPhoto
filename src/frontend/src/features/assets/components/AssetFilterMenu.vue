<script setup lang="ts">
import { computed, ref, type Ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Input, SearchInput, menuItemClass, DropdownMenuItem } from '@/shared/ui'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import AssetCaptureNumber from './AssetCaptureNumber.vue'
import ResourceFilterMenu from '@/shared/components/ResourceFilterMenu.vue'
import type { useAssetLibrary } from '../composables/useAssetLibrary'
import { useAssetEquipmentOptions } from '../composables/useAssetEquipmentOptions'
import type { MediaType, Owner, Sync } from '../model/types'

const props = defineProps<{ selecting?: boolean; library: ReturnType<typeof useAssetLibrary>; owner: Owner; sync: Sync; disabled: boolean }>()
const open = defineModel<boolean>('open', { required: true })
const media = defineModel<MediaType[]>('media', { required: true })
const { t, locale } = useI18n()
const library = props.library
const section = ref('')
const deviceSearchText = ref('')
const dateFrom = ref('')
const dateBefore = ref('')
const custom = ref(false)
const invalid = computed(() => !!dateFrom.value && !!dateBefore.value && dateFrom.value >= dateBefore.value)
const hasDate = computed(() => !!library.capturedFrom.value || !!library.capturedBefore.value)
const equipment = useAssetEquipmentOptions(props.owner, props.sync, computed(() =>
  (open.value && ['assetDeviceFilter', 'filter'].includes(section.value)) ||
  !!(library.cameraId.value || library.primaryOpticsId.value || library.setupId.value || library.filterIds.value.length)))
const deviceGroups = computed(() => {
  const devices = equipment.equipment.value
  const setups = equipment.setups.value
  const data = devices.phase === 'ready' ? devices.data : undefined
  return [
    { key: 'camera', field: library.cameraId, items: data?.cameras },
    { key: 'primary_optics', field: library.primaryOpticsId, items: data?.optics },
    { key: 'equipmentSetup', field: library.setupId, items: setups.phase === 'ready' ? setups.data : undefined },
    { key: 'filter', field: library.filterIds, items: data?.filters },
  ] as const
})

function multi<T extends string>(key: string, field: Ref<T[]>, values: readonly T[], prefix: string) {
  return { key, options: values.map(value => ({
    label: t(prefix + value), checked: field.value.includes(value),
    toggle: () => {
      const next = field.value.includes(value) ? field.value.filter(v => v !== value) : [...field.value, value]
      field.value = key === 'mediaType' && next.length === values.length ? [] : next
    },
  })), clear: () => { field.value = [] } }
}
const groups = computed(() => [
  multi('mediaType', media, ['sequence', 'image', 'video'], ''),
  multi('frameType', library.frameTypes, ['light', 'dark', 'dark_flat', 'flat', 'bias'], 'frame_'),
  multi('calibrationState', library.calibrationStates, ['calibrated', 'uncalibrated', 'undeclared'], 'calibration_'),
  multi('assetRole', library.roles, ['capture', 'master', 'intermediate', 'result', 'unknown'], 'role_'),
  { key: 'assetOrigin', clear: () => { library.origin.value = undefined },
    options: (['imported', 'workflow', 'library_copy'] as const).map(value => ({
      label: t('origin_' + value), checked: library.origin.value === value,
      toggle: () => { library.origin.value = library.origin.value === value ? undefined : value },
    })) },
])
const numeric = { exposure: 'exposure_s', gain: 'gain', temperature: 'temperature_c', bin: 'bin' } as const
type Parameter = keyof typeof numeric
const parameterKeys = Object.keys(numeric) as Parameter[]
const draft = ref({ exposure: '', gain: '', temperature: '', bin: '' })
function applyParameters(clear = false) {
  const values: typeof library.parameters.value = {}
  if (!clear) {
    for (const key of parameterKeys) {
      if (draft.value[key] !== '') values[numeric[key]] = Number(draft.value[key])
    }
  }
  library.parameters.value = values
  open.value = false
}
const keys = ['mediaType','frameType','calibrationState','assetRole','assetDeviceFilter','filter','assetDateFilter','captureParameters','assetOrigin']
const sections = computed(() => keys.filter(key => !props.selecting || key !== 'mediaType').map(key => ({
  key, label: t(key), separator: key === 'assetDeviceFilter', single: key === 'assetOrigin',
  ...groups.value.find(group => group.key === key),
})))
const devices = computed(() => {
  const term = deviceSearchText.value.trim().toLowerCase()
  return deviceGroups.value.filter(group => (group.key === 'filter') === (section.value === 'filter')).map(group => ({
    ...group,
    matches: group.items?.filter(row => [row.name, row.id, 'product_name' in row ? row.product_name : row.summary.camera]
      .join(' ').toLowerCase().includes(term)),
  }))
})
function ids(field: Ref<number | undefined> | Ref<number[]>) {
  const value = field.value
  return Array.isArray(value) ? value : value ? [value] : []
}
function toggleDevice(group: typeof deviceGroups.value[number], id: number) {
  if (group.key === 'filter') {
    const selected = group.field.value
    group.field.value = selected.includes(id) ? selected.filter(v => v !== id) : [...selected, id]
  } else group.field.value = group.field.value === id ? undefined : id
}
function formatTime(value?: string) {
  return value ? new Date(value).toLocaleString(locale.value, { dateStyle: 'short', timeStyle: 'short' }) : '…'
}
const tags = computed(() => {
  const result = groups.value.filter(group => !props.selecting || group.key !== 'mediaType').flatMap(group => group.options.filter(o => o.checked)
    .map(o => ({ key: group.key, label: o.label, remove: o.toggle })))
  for (const group of deviceGroups.value) {
    for (const id of ids(group.field)) {
      const item = group.items?.find(row => row.id === id)
      const label = item ? item.name + (item.status === 'inactive' ? ' · ' + t('inactive') : '')
        : group.items ? t('assetMissingChoice', { id }) : '#' + id
      result.push({ key: group.key === 'filter' ? 'filter' : 'assetDeviceFilter',
        label: t(group.key) + ' · ' + label, remove: () => toggleDevice(group, id) })
    }
  }
  for (const key of parameterKeys) {
    const field = numeric[key]
    const value = library.parameters.value[field]
    if (value != null) result.push({ key: 'captureParameters', label: t(key) + ' · ' + value,
      remove: () => { library.parameters.value = { ...library.parameters.value, [field]: undefined } } })
  }
  if (hasDate.value) result.push({ key: 'assetDateFilter',
    label: formatTime(library.capturedFrom.value) + ' – ' + formatTime(library.capturedBefore.value), remove: clearDates })
  return result
})
function clearDates() {
  library.capturedFrom.value = library.capturedBefore.value = undefined
  dateFrom.value = dateBefore.value = ''
  custom.value = false
}
function reset() {
  library.clearFilters()
  media.value = []
  open.value = false
}
function recent(days: number) {
  const now = new Date()
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1)
  const start = new Date(end)
  start.setDate(end.getDate() - days)
  library.capturedFrom.value = start.toISOString()
  library.capturedBefore.value = end.toISOString()
  open.value = false
}
function local(value?: string) {
  if (!value) return ''
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}
function applyTime() {
  if (invalid.value) return
  library.capturedFrom.value = dateFrom.value ? new Date(dateFrom.value).toISOString() : undefined
  library.capturedBefore.value = dateBefore.value ? new Date(dateBefore.value).toISOString() : undefined
  open.value = false
}
function stopInputKeys(event: KeyboardEvent) {
  if (event.key !== 'Escape' && event.key !== 'Tab') event.stopPropagation()
}
function switchSection(key: string) {
  section.value = key
  for (const field of parameterKeys) draft.value[field] = String(library.parameters.value[numeric[field]] ?? '')
  deviceSearchText.value = ''
  custom.value = false
  dateFrom.value = local(library.capturedFrom.value)
  dateBefore.value = local(library.capturedBefore.value)
}
defineExpose({ tags })
</script>

<template>
  <ResourceFilterMenu v-model:open="open" :disabled :sections :tags :label="t('filterAssets')" @section="switchSection" @reset="reset">
    <template #default="{ sectionKey: key }">
    <form v-if="key === 'captureParameters'" class="time-fields" @submit.prevent="applyParameters()" @keydown="stopInputKeys">
      <AssetCaptureNumber should-show-help v-for="captureFieldKey in parameterKeys" :key="captureFieldKey" v-model="draft[captureFieldKey]" :field="captureFieldKey" />
      <div class="flex justify-end gap-2">
        <Button type="button" size="sm" variant="secondary" @click="applyParameters(true)">{{ t('clear') }}</Button>
        <Button type="submit" size="sm" :disabled="draft.exposure !== '' && Number(draft.exposure) <= 0">{{ t('assetApply') }}</Button>
      </div>
    </form>
    <template v-else-if="key === 'assetDateFilter'">
      <DropdownMenuItem :class="menuItemClass" @select="clearDates">{{ t('assetAny') }}<i v-if="!hasDate" class="check icon-[lucide--check]" /></DropdownMenuItem>
      <DropdownMenuItem v-for="days in [1, 7, 30]" :key="days" :class="menuItemClass" @select="recent(days)">
        {{ t(days === 1 ? 'assetToday' : 'assetLast' + days) }}
      </DropdownMenuItem>
      <DropdownMenuItem :class="menuItemClass" @select.prevent="custom = !custom">{{ t('assetCustomTime') }}<i v-if="hasDate" class="check icon-[lucide--check]" /></DropdownMenuItem>
      <form v-if="custom" class="time-fields" @submit.prevent="applyTime" @keydown="stopInputKeys">
        <label>{{ t('assetSince') }}<Input v-model="dateFrom" type="datetime-local" /></label>
        <label>{{ t('assetUntil') }}<Input v-model="dateBefore" type="datetime-local" /></label>
        <p v-if="invalid" role="alert">{{ t('invalidCaptureRange') }}</p>
        <Button type="submit" size="sm" :disabled="invalid || (!dateFrom && !dateBefore)">{{ t('assetApply') }}</Button>
      </form>
    </template>
    <template v-else>
      <SearchInput v-model="deviceSearchText" size="md" :accessible-label="t('assetDeviceSearch')" :placeholder="t('assetDeviceSearch')" :clear-label="t('clear')" @keydown="stopInputKeys" />
      <InlineFeedback v-if="equipment.equipment.value.phase === 'failed' || (key !== 'filter' && equipment.setups.value.phase === 'failed')"
        severity="error" :message="t('equipmentFilterUnavailable')">
        <Button size="sm" @click="equipment.retry">{{ t('retry') }}</Button>
      </InlineFeedback>
      <template v-for="group in devices" :key="group.key">
        <div class="group-title">{{ t(group.key) }}</div>
        <DropdownMenuItem v-for="equipmentOption in group.matches"
          :key="equipmentOption.id" :class="menuItemClass" @select.prevent="toggleDevice(group, equipmentOption.id)">
          <span>{{ equipmentOption.name }} · {{ 'product_name' in equipmentOption ? equipmentOption.product_name : equipmentOption.summary.camera }} {{ equipmentOption.status === 'inactive' ? t('inactive') : '' }}</span>
          <i v-if="ids(group.field).includes(equipmentOption.id)" class="check icon-[lucide--check]" />
        </DropdownMenuItem>
        <p v-if="group.matches && !group.matches.length" class="group-title">{{ t('assetNoDevices') }}</p>
      </template>
    </template>
    </template>
  </ResourceFilterMenu>
</template>

<style scoped>
.check { margin-left: auto; width: 1rem; height: 1rem; flex: none; }
.group-title { padding: .5rem .75rem .25rem; color: var(--muted-foreground); font-size: .75rem; }
.time-fields { padding: .5rem; display: grid; gap: .5rem; }
.time-fields label { display: grid; gap: .25rem; }
</style>
