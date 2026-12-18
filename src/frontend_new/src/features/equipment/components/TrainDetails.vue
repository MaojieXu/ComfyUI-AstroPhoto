<script setup lang="ts">
import { computed, onMounted, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button } from '@/shared/ui'
import { trainMembers } from '../model/equipmentTree'
import type { Train } from '../model/types'

const props = defineProps<{ train: Train; devicesAvailable: boolean; focusId?: string }>()
defineEmits<{ back: []; open: [id: string] }>()
const { t } = useI18n()
const members = computed(() => trainMembers(props.train))
const heading = useTemplateRef('heading')
const buttons = useTemplateRef('buttons')
onMounted(() => {
  const origin = buttons.value?.find(button => button.dataset.id === props.focusId)
  ;(origin ?? heading.value)?.focus()
})
</script>

<template>
  <section>
    <header ref="heading" class="ap-sticky-heading ap-line" tabindex="-1">
      <Button variant="muted-textonly" size="icon" icon="icon-[lucide--arrow-left]" :aria-label="t('back')" @click="$emit('back')" />
      <h3 class="ap-heading">{{ train.name }}</h3>
    </header>
    <SettingGroup :title="t('trainMembers')">
      <p v-if="!members.length" role="status">{{ t('emptyTrain') }}</p>
      <button
        v-for="member in members" :key="member.id" ref="buttons"
        type="button" class="member ap-line" :data-id="member.id" :disabled="!devicesAvailable"
        @click="$emit('open', member.id)"
      >
        <span>{{ t(member.kind) }}</span>
        <span>{{ member.name }}</span>
      </button>
    </SettingGroup>
    <SettingGroup v-if="train.notes" :title="t('trainNotes')">
      <p>{{ train.notes }}</p>
    </SettingGroup>
  </section>
</template>

<style scoped>
header { justify-content: flex-start; margin-bottom: 0.75rem; }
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
.member:enabled:hover { background: var(--accent); }
.member span:first-child, p { color: var(--muted-foreground); }
.member span:last-child { min-width: 0; overflow-wrap: anywhere; }
p { margin: 0; white-space: pre-wrap; }
</style>
