<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Input, SingleSelect } from '@/shared/ui'
import type { Field } from '@/contracts/nodeEditor'

const props = defineProps<{
  field: Field
  revision: number
  loadResourceMembers(inputPort: string, signal: AbortSignal): Promise<string[]>
}>()
const emit = defineEmits<{ select: [value: string] }>()
const { t } = useI18n()
const open = ref(false)
const names = ref<string[]>([])
const filter = ref('')
const busy = ref(false)
const error = ref('')
const retry = ref(0)
const multi = computed(() => props.field.kind === 'members')
const chosen = computed<string[]>(() => {
  if (!multi.value) return typeof props.field.value === 'string' && props.field.value ? [props.field.value] : []
  try {
    const parsed: unknown = JSON.parse(String(props.field.value))
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === 'string') : []
  } catch { return [] }
})
const visible = computed(() => names.value.filter(name => name.toLocaleLowerCase().includes(filter.value.toLocaleLowerCase().trim())))
const missingFrames = computed(() => {
  const available = new Set(names.value)
  return chosen.value.filter(name => !available.has(name))
})
watch([open, () => props.revision, retry], async ([shown], _, cleanup) => {
  if (!shown || !props.field.relativeTo) return
  const memberListController = new AbortController()
  cleanup(() => memberListController.abort())
  busy.value = true
  error.value = ''
  try {
    const memberNames = await props.loadResourceMembers(props.field.relativeTo, memberListController.signal)
    if (!memberListController.signal.aborted) names.value = multi.value ? memberNames : memberNames.filter(name => /\.(fits?|fts|zarr)$/i.test(name))
  } catch (cause) {
    if (!memberListController.signal.aborted) {
      names.value = []
      error.value = cause instanceof Error && cause.message.startsWith('MISSING_INPUT') ? t('nodeConnectSource') : t('nodeSourceUnavailable')
    }
  } finally { if (!memberListController.signal.aborted) busy.value = false }
})

function update(next: string[]) {
  if (props.field.disabled || busy.value || error.value) return
  emit('select', multi.value ? JSON.stringify(next) : next[0] ?? '')
}
function toggle(name: string) {
  update(chosen.value.includes(name) ? chosen.value.filter(value => value !== name) : [...chosen.value, name])
}
function changeRange(range: string[], invert = false) {
  const selected = new Set(chosen.value)
  const scope = new Set(range)
  update([...chosen.value.filter(name => !scope.has(name)), ...range.filter(name => !invert || !selected.has(name))])
}
</script>

<template>
  <div class="resource-stack">
    <Button size="sm" variant="secondary" :aria-expanded="open" @click="open = !open">
      {{ field.label }}<span v-if="multi"> · {{ chosen.length }}</span><span v-else-if="chosen.length"> · {{ chosen[0] }}</span>
    </Button>
    <small v-if="open && busy" role="status">{{ t('loadingAssets') }}</small>
    <div v-else-if="open && error" class="resource-actions" role="alert">{{ error }}<Button size="sm" @click="retry++">{{ t('retry') }}</Button></div>
    <template v-else-if="open">
      <small v-if="!names.length" role="status">{{ t('nodeEmptyFolder') }}</small>
      <template v-if="names.length">
        <Input v-model="filter" :placeholder="t('nodeSearchFiles')" :aria-label="t('nodeSearchFiles')" />
        <SingleSelect v-if="!multi" :disabled="field.disabled" :accessible-label="field.label"
          :options="visible.map(name => ({ value: name, name }))" :model-value="chosen[0]"
          @update:model-value="value => update(typeof value === 'string' ? [value] : [])" />
        <Button v-if="!multi && chosen.length" size="sm" variant="secondary" :disabled="field.disabled"
          @click="update([])">{{ t('nodeClearSelection') }}</Button>
        <template v-if="multi">
          <div class="resource-actions">
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="changeRange(names)">{{ t('nodeSelectAll') }}</Button>
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="changeRange(names, true)">{{ t('nodeInvertSelection') }}</Button>
            <Button v-if="filter" size="sm" variant="secondary" :disabled="field.disabled" @click="changeRange(visible)">{{ t('nodeSelectMatches') }}</Button>
            <Button v-if="filter" size="sm" variant="secondary" :disabled="field.disabled" @click="changeRange(visible, true)">{{ t('nodeInvertMatches') }}</Button>
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="update([])">{{ t('nodeClearSelection') }}</Button>
          </div>
          <div class="member-list">
            <label v-for="name in visible" :key="name">
              <input type="checkbox" :disabled="field.disabled" :checked="chosen.includes(name)" @change="toggle(name)"> {{ name }}
            </label>
          </div>
        </template>
      </template>
      <small v-if="missingFrames.length" role="status">{{ t('nodeMissingSelection', { count: missingFrames.length }) }}</small>
    </template>
  </div>
</template>

<style scoped>
.member-list { display: grid; gap: .25rem; max-height: 10rem; overflow: auto; }
.member-list label { overflow-wrap: anywhere; }
</style>
