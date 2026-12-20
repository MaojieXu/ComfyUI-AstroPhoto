<script setup lang="ts">
import { computed, inject } from 'vue'
import { useI18n } from 'vue-i18n'
import { confirmKey } from '@/host/types'
import RequestReference from '@/runtime/components/RequestReference.vue'
import { Button, Menu, type MenuItem } from '@/shared/ui'
import { receiptsKey } from '../composables/useEquipmentReceipts'
import { useEquipmentActions, type ActionProps } from '../composables/useEquipmentActions'

const props = defineProps<ActionProps & { allowCopy?: boolean }>()
const emit = defineEmits<{ copy: []; changed: [deleted: boolean]; setup: [id: number] }>()
const { t } = useI18n()
const { busy, error, notice, blockers, usage, uncertain, target, change, showUsage }
  = useEquipmentActions(props, inject(confirmKey)!, t, deleted => emit('changed', deleted), inject(receiptsKey)!)
const items = computed<MenuItem[]>(() => [
  ...(props.allowCopy ? [{ label: t('saveAs'), command: () => emit('copy') }] : []),
  { label: t('usageLocations'), command: () => showUsage() },
  { label: t(props.record.status === 'active' ? 'retire' : 'restore'), command: () => change(false) },
  { separator: true },
  { label: t('permanentDelete'), command: () => change(true) },
])
</script>

<template>
  <Menu :items>
    <template #trigger>
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--ellipsis]" :aria-label="t('moreActions')"
        :disabled="!target || busy || !!uncertain" :title="t('moreActions')" />
    </template>
  </Menu>
  <div v-if="notice || blockers.length || usage" class="feedback">
    <div v-if="notice" role="alert">
      {{ t(notice) }} <RequestReference :error />
      <Button v-if="notice === 'staleData' || notice === 'usageChanged'" size="sm" variant="secondary"
        :disabled="busy || !target" @click="showUsage()">{{ t('usageLocations') }}</Button>
    </div>
    <div v-if="blockers.length" role="alert">
      <div v-if="blockers.includes('equipment_setup')">{{ t('linkedBlock') }}</div>
      <div v-if="blockers.includes('asset')">{{ t('assetBlocksRemoval') }}</div>
      <div v-if="blockers.includes('capture_history')">{{ t('historyBlock') }}</div>
      <Button v-if="!usage" size="sm" variant="secondary" :disabled="busy" @click="showUsage()">{{ t('usageLocations') }}</Button>
    </div>
    <div v-if="usage">
      <strong>{{ t('usageLocations') }}</strong>
      <span v-if="usage.counts.equipment_setup !== undefined"> · {{ t('linkedSetups') }} {{ usage.counts.equipment_setup }}</span>
      <p v-if="!usage.items.length" role="status">{{ t(record.has_capture_references ? 'onlyHistory' : 'noUsage') }}</p>
      <template v-for="item in usage.items" :key="item.relation + item.id">
        <p v-if="item.relation === 'asset'">{{ t('assetLibrary') }} · {{ item.name }} #{{ item.id }}</p>
        <Button v-else size="md" variant="muted-textonly"
        :disabled="!setupsAvailable" @click="emit('setup', item.id)">{{ item.name }}</Button>
      </template>
      <Button v-if="usage.next_cursor" size="sm" variant="secondary" :disabled="busy" @click="showUsage(usage.next_cursor)">{{ t('loadMore') }}</Button>
      <Button size="sm" variant="muted-textonly" @click="usage = undefined">{{ t('closeUsage') }}</Button>
    </div>
  </div>
</template>

<style scoped>
.feedback { flex-basis: 100%; font-size: .875rem; color: var(--muted-foreground); overflow-wrap: anywhere; }
[role="alert"] { color: var(--destructive); }
</style>
