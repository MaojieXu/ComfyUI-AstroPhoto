<script setup lang="ts">
import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { ApiError } from '@/api/errors'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import FormItem from '@/shared/components/FormItem.vue'
import FormActions from '@/shared/components/FormActions.vue'
import { Button, SingleSelect } from '@/shared/ui'
import AssetPicker from './AssetPicker.vue'
import type { AssetSummary, Owner, Sync } from '../model/types'
import { assetService } from '../services/assetService'

const props = defineProps<{ owner: Owner; sync: Sync }>()
const emit = defineEmits<{ close: [] }>()
const { t } = useI18n()
const rows = shallowRef<AssetSummary[]>([])
const frames = ['light', 'dark', 'flat', 'bias', 'dark_flat', 'unknown'] as const
const frame = ref<typeof frames[number]>()
const role = ref<import('@/api/media/mediaTypes').Role>('capture')
const canMaster = computed(() => rows.value.every(item => item.media_type === 'image'))
const roles = computed(() => (['capture', 'master', 'intermediate', 'result', 'unknown'] as const).filter(value => value !== 'master' || canMaster.value))
const busy = ref(false)
const current = ref(0)
const result = shallowRef<{ done: number; skipped: number; failed: string[] }>()
const available = computed(() => props.owner.availableStorageTarget('asset_edit'))
let disposed = false
onScopeDispose(() => { disposed = true })

function select(items: AssetSummary[]) {
  rows.value = items
  if (!canMaster.value && role.value === 'master') role.value = 'capture'
}

async function save() {
  const target = available.value
  if (!target || busy.value || !frame.value) return
  const service = assetService(props.owner.client, target)
  busy.value = true
  const report = { done: 0, skipped: 0, failed: [] as string[] }
  const changes = { role: role.value, frame_type: frame.value }
  try {
    for (const row of rows.value) {
      if (disposed || target !== available.value) break
      current.value++
      if (row.frame_type === changes.frame_type && row.role === changes.role) {
        report.skipped++
        continue
      }
      try {
        await service.update(row.id, row.row_version, changes)
        report.done++
      } catch (error) {
        const conflict = error instanceof ApiError && error.code === 'REVISION_CONFLICT'
        report.failed.push(row.name + ' · ' + t(conflict ? 'calConflict' : 'calFailed'))
      }
    }
    if (target !== available.value || disposed) return
    if (report.failed.length) result.value = report
    else emit('close')
  } finally {
    if (current.value > report.skipped && target === available.value) props.sync.invalidateScope('library')
    busy.value = false
  }
}
</script>

<template>
  <ResourceDetailHeader :title="t(rows.length ? 'calClass' : 'calPick')" :back-disabled="busy" @back="emit('close')" />
  <AssetPicker v-if="!rows.length" :owner :sync @cancel="emit('close')" @select="select" />
  <div v-else class="ap-scroll-body">
    <FormLayout>
      <template v-if="result">
        <p role="status">{{ t('calResult', { done: result.done, skipped: result.skipped, failed: result.failed.length }) }}</p>
        <p v-for="(message, index) in result.failed" :key="index" class="break-words">{{ message }}</p>
      </template>
      <template v-else>
        <p>{{ t('calNotice', { count: rows.length }) }}</p>
        <FormItem id="cal-frame" v-slot="{ control }" :label="t('frameType')" :tooltip="t('help_frameType')">
          <SingleSelect v-bind="control" :accessible-label="t('frameType')" :disabled="busy" :model-value="frame ?? 'none'"
            :options="[...(!frame ? [{ value: 'none', name: t('calRequired') }] : []), ...frames.map(value => ({ value, name: t('frame_' + value) }))]"
            @update:model-value="frame = frames.find(value => value === $event)" />
        </FormItem>
        <FormItem id="cal-role" v-slot="{ control }" :label="t('assetRole')" :tooltip="t('help_assetRole')">
          <SingleSelect v-bind="control" :accessible-label="t('assetRole')" :model-value="role" :disabled="busy"
            :options="roles.map(value => ({ value, name: t('role_' + value) }))"
            @update:model-value="role = roles.find(value => value === $event) ?? role" />
        </FormItem>
      </template>
      <FormActions :cancel-label="t(result ? 'close' : 'cancel')" :cancel-disabled="busy" @cancel="emit('close')">
        <Button v-if="!result" :disabled="busy || !available || !frame" @click="save">
          {{ busy ? t('calSaving', { current, total: rows.length }) : t('calConfirm') }}
        </Button>
      </FormActions>
    </FormLayout>
  </div>
</template>
