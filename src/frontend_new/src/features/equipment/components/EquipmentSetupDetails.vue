<script setup lang="ts">
import { onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import EquipmentActions from './EquipmentActions.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button } from '@/shared/ui'
import type { Owner, SetupDetail } from '../model/types'

const props = defineProps<{ owner: Owner; ready: boolean; setup: SetupDetail; devicesAvailable: boolean; focusId?: number }>()
defineEmits<{ changed: [deleted: boolean]; edit: [setup: SetupDetail]; copy: [setup: SetupDetail]; back: []; open: [id: number] }>()
const { t } = useI18n()

function memberName(id: number | null) {
  return props.setup.components.find(item => item.equipment.id === id)?.equipment.name ?? ''
}
const heading = useTemplateRef('heading')
const buttons = useTemplateRef('buttons')
onMounted(() => {
  const origin = buttons.value?.find(button => button.dataset.id === String(props.focusId))
  ;(origin ?? heading.value)?.focus({ preventScroll: true })
})
</script>

<template>
  <section>
    <header ref="heading" class="ap-sticky-heading ap-line" tabindex="-1">
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="$emit('back')" />
      <h3 class="ap-heading">{{ setup.name }}</h3>
      <Button size="md" variant="secondary" :disabled="!ready" @click="$emit('edit', setup)">{{ t('edit') }}</Button>
      <EquipmentActions :owner :record="setup" :ready :allow-copy="devicesAvailable" setups-available
        @copy="$emit('copy', setup)" @changed="$emit('changed', $event)" />
    </header>
    <div class="ap-line"><span>{{ t('deviceStatus') }}</span>{{ t(setup.status) }}</div>
    <div v-for="reason in setup.availability.blockers" :key="reason.code + reason.equipment_id" role="alert">
      {{ t(reason.equipment_id ? 'blockedBy' : 'setupInactive', { name: memberName(reason.equipment_id) }) }}
    </div>
    <div v-for="reason in setup.availability.warnings" :key="reason.code + reason.equipment_id" role="status">
      {{ t(reason.code === 'filter_inactive' ? 'disabledFilter' : 'disabledOther', { name: memberName(reason.equipment_id) }) }}
    </div>
    <SettingGroup :title="t('setupMembers')">
      <button
        v-for="{ equipment: member } in setup.components" :key="member.id" ref="buttons"
        type="button" class="member ap-line" :data-id="member.id" :disabled="!devicesAvailable"
        @click="$emit('open', member.id)"
      >
        <span>{{ t(member.equipment_type) }}</span>
        <span>{{ member.name }}<small v-if="member.status === 'inactive'"> · {{ t('inactive') }}</small></span>
      </button>
    </SettingGroup>
    <SettingGroup v-if="setup.notes" :title="t('setupNotes')">
      <p>{{ setup.notes }}</p>
    </SettingGroup>
  </section>
</template>

<style scoped>
h3 { flex: 1; min-width: 4rem; }
[role="alert"] { color: var(--destructive); }
[role="status"] { color: var(--muted-foreground); }
header { flex-wrap: wrap; justify-content: flex-start; margin-bottom: 0.75rem; }
.member {
  width: 100%;
  padding: 0.5rem;
  border: none;
  border-radius: 0.5rem;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: start;
}
.member:enabled { cursor: pointer; }
.member:enabled:is(:hover, :focus-visible) { background: var(--accent); }
.member span:first-child, p { color: var(--muted-foreground); }
.member span:last-child { min-width: 0; overflow-wrap: anywhere; }
p { margin: 0; white-space: pre-wrap; }
</style>
