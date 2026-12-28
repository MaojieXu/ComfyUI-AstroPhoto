<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Checkbox, SearchInput, SingleSelect } from '@/shared/ui'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import type { Field } from '@/contracts/nodeEditor'

const props = defineProps<{
  field: Field
  revision: number
  loadResourceMembers(inputPort: string, signal: AbortSignal): Promise<string[]>
}>()
const emit = defineEmits<{ select: [value: string] }>()
const { t } = useI18n()
const open = ref(false)
const availableFileNames = ref<string[]>([])
const fileSearchText = ref('')
const busy = ref(false)
const error = ref('')
const retry = ref(0)
const multi = computed(() => props.field.kind === 'members')
const selectedFileNames = computed<string[]>(() => {
  if (!multi.value) return typeof props.field.value === 'string' && props.field.value ? [props.field.value] : []
  try {
    const parsed: unknown = JSON.parse(String(props.field.value))
    return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === 'string') : []
  } catch { return [] }
})
const matchingFileNames = computed(() => {
  const searchTerm = fileSearchText.value.trim().toLocaleLowerCase()
  return availableFileNames.value.filter(fileName => fileName.toLocaleLowerCase().includes(searchTerm))
})
const missingFrames = computed(() => {
  const available = new Set(availableFileNames.value)
  return selectedFileNames.value.filter(name => !available.has(name))
})
watch([open, () => props.revision, retry], async ([shown], _, cleanup) => {
  if (!shown || !props.field.relativeTo) return
  const memberListController = new AbortController()
  cleanup(() => memberListController.abort())
  busy.value = true
  error.value = ''
  try {
    const memberNames = await props.loadResourceMembers(props.field.relativeTo, memberListController.signal)
    if (!memberListController.signal.aborted) availableFileNames.value = multi.value ? memberNames : memberNames.filter(name => /\.(fits?|fts|zarr)$/i.test(name))
  } catch (cause) {
    if (!memberListController.signal.aborted) {
      availableFileNames.value = []
      error.value = cause instanceof Error && cause.message.startsWith('MISSING_INPUT') ? t('nodeConnectSource') : t('nodeSourceUnavailable')
    }
  } finally { if (!memberListController.signal.aborted) busy.value = false }
})

function updateSelectedFileNames(fileNames: string[]) {
  if (props.field.disabled || busy.value || error.value) return
  emit('select', multi.value ? JSON.stringify(fileNames) : fileNames[0] ?? '')
}
function updateFileSelection(fileName: string, isSelected: boolean | 'indeterminate') {
  if (isSelected === 'indeterminate' || selectedFileNames.value.includes(fileName) === isSelected) return
  updateSelectedFileNames(isSelected ? [...selectedFileNames.value, fileName] : selectedFileNames.value.filter(name => name !== fileName))
}
function updateFileRangeSelection(fileNames: string[], shouldInvert = false) {
  const selectedNames = new Set(selectedFileNames.value)
  const rangeNames = new Set(fileNames)
  updateSelectedFileNames([...selectedFileNames.value.filter(name => !rangeNames.has(name)), ...fileNames.filter(name => !shouldInvert || !selectedNames.has(name))])
}
</script>

<template>
  <div class="resource-stack">
    <Button size="sm" variant="secondary" :aria-expanded="open" @click="open = !open">
      {{ field.label }}<span v-if="multi"> · {{ selectedFileNames.length }}</span><span v-else-if="selectedFileNames.length"> · {{ selectedFileNames[0] }}</span>
    </Button>
    <small v-if="open && busy" role="status">{{ t('loadingAssets') }}</small>
    <InlineFeedback v-else-if="open && error" severity="error" :message="error"><Button size="sm" @click="retry++">{{ t('retry') }}</Button></InlineFeedback>
    <template v-else-if="open">
      <small v-if="!availableFileNames.length" role="status">{{ t('nodeEmptyFolder') }}</small>
      <template v-if="availableFileNames.length">
        <SearchInput v-model="fileSearchText" size="md" :clear-label="t('clear')" :placeholder="t('nodeSearchFiles')" :accessible-label="t('nodeSearchFiles')" />
        <SingleSelect v-if="!multi" :disabled="field.disabled" :accessible-label="field.label"
          :options="matchingFileNames.map(name => ({ value: name, name }))" :model-value="selectedFileNames[0]"
          @update:model-value="fileName => updateSelectedFileNames(typeof fileName === 'string' ? [fileName] : [])" />
        <Button v-if="!multi && selectedFileNames.length" size="sm" variant="secondary" :disabled="field.disabled"
          @click="updateSelectedFileNames([])">{{ t('nodeClearSelection') }}</Button>
        <template v-if="multi">
          <div class="resource-actions">
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="updateFileRangeSelection(availableFileNames)">{{ t('nodeSelectAll') }}</Button>
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="updateFileRangeSelection(availableFileNames, true)">{{ t('nodeInvertSelection') }}</Button>
            <Button v-if="fileSearchText" size="sm" variant="secondary" :disabled="field.disabled" @click="updateFileRangeSelection(matchingFileNames)">{{ t('nodeSelectMatches') }}</Button>
            <Button v-if="fileSearchText" size="sm" variant="secondary" :disabled="field.disabled" @click="updateFileRangeSelection(matchingFileNames, true)">{{ t('nodeInvertMatches') }}</Button>
            <Button size="sm" variant="secondary" :disabled="field.disabled" @click="updateSelectedFileNames([])">{{ t('nodeClearSelection') }}</Button>
          </div>
          <div class="member-list">
            <label v-for="fileName in matchingFileNames" :key="fileName">
              <Checkbox :disabled="field.disabled" :model-value="selectedFileNames.includes(fileName)" :aria-label="fileName" @update:model-value="updateFileSelection(fileName, $event)" /> {{ fileName }}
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
