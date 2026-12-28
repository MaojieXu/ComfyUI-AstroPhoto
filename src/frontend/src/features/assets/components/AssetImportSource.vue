<script setup lang="ts">
import FieldHelp from '@/shared/components/FieldHelp.vue'
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, ToggleGroup, ToggleGroupItem } from '@/shared/ui'
import AssetSummaryRow from './AssetSummaryRow.vue'
import type { AssetImportFlow } from '../composables/useAssetImport'

const { flow, isAppending, selectedSize, disabled } = defineProps<{
  flow: AssetImportFlow; isAppending: boolean; selectedSize: string; disabled: boolean
}>()
const { t, locale } = useI18n({ useScope: 'global' })
const mediaOptions = [
  ['sequence', 'imageSequence', 'icon-[lucide--images]'],
  ['image', 'singleImage', 'icon-[lucide--image]'],
  ['video', 'video', 'icon-[lucide--video]'],
] as const

const emit = defineEmits<{ selectMediaType: [mediaType: AssetImportFlow['mediaType']] }>()
const filePageSize = 50
const shownCount = ref(filePageSize)
watch(() => flow.plan, () => { shownCount.value = filePageSize })
function choose(sourceKind: 'files' | 'folder') {
  return flow.pickImportSources(sourceKind, locale.value.startsWith('zh') ? 'zh' : 'en')
}
</script>

<template>
  <section class="source">
    <div v-if="!isAppending" class="modes" :inert="flow.busy">
      <span class="text-muted-foreground">
        {{ t('importAs') }}
        <FieldHelp :label="t('importAs')" :text="t('helpImportAs')" />
      </span>
      <ToggleGroup class="options" type="single" :allow-empty="false" :aria-label="t('importAs')" :model-value="flow.mediaType"
        @update:model-value="selectedType => emit('selectMediaType', mediaOptions.find(([type]) => type === selectedType)?.[0] ?? flow.mediaType)">
        <ToggleGroupItem v-for="[mediaTypeName, label, icon] in mediaOptions" :key="mediaTypeName" :value="mediaTypeName">
          <i :class="icon" class="size-4" aria-hidden="true" />{{ t(label) }}
        </ToggleGroupItem>
      </ToggleGroup>
    </div>
    <div class="pickers">
      <Button size="md" variant="secondary" :disabled="disabled || flow.busy" @click="choose('files')">
        <i class="icon-[lucide--files] size-4" aria-hidden="true" />{{ flow.plan ? t('importAddFiles') : t('importSelect') }}
      </Button>
      <Button size="md" variant="secondary" :disabled="disabled || flow.busy" @click="choose('folder')">
        <i class="icon-[lucide--folder-open] size-4" aria-hidden="true" />{{ t(flow.plan ? 'importAddFolder' : 'importChooseFolder') }}
      </Button>
    </div>
    <div v-if="flow.plan && flow.mediaType === 'sequence' && !isAppending" class="pickers">
      <Button size="sm" variant="secondary" :disabled="disabled || flow.busy"
        @click="flow.pickImportSources('files', locale.startsWith('zh') ? 'zh' : 'en', true)">
        {{ t('importAddSequenceFiles') }}
      </Button>
      <Button size="sm" variant="secondary" :disabled="disabled || flow.busy"
        @click="flow.pickImportSources('folder', locale.startsWith('zh') ? 'zh' : 'en', true)">
        {{ t('importAddSequenceFolder') }}
      </Button>
    </div>
    <small v-if="flow.busy && !flow.pendingCommit" role="status">{{ t('importPickerWaiting') }}</small>
    <p v-else-if="flow.pickerIssue" role="alert">{{ t(flow.pickerIssue === 'busy' ? 'importPickerBusy' : 'importPickerUnavailable') }}</p>
    <div v-if="flow.plan" :key="flow.plan.preview_id" class="selection">
      <div class="selection-heading">
        <strong>{{ flow.sourceLabel || t('importSelectionTitle') }}</strong>
        <Button size="sm" variant="muted-textonly" :disabled="disabled || flow.busy" @click="flow.clearImportSelection()">{{ t('importClearSelection') }}</Button>
      </div>
      <details>
        <AssetSummaryRow>{{ t('sourceFileCount', { count: flow.activeItems.length }) }} · {{ selectedSize }}</AssetSummaryRow>
        <p v-for="sourceFile in flow.activeItems.slice(0, shownCount)" :key="sourceFile.source_index">{{ sourceFile.name }}</p>
        <Button v-if="shownCount < flow.activeItems.length" size="sm" variant="secondary" @click="shownCount += filePageSize">{{ t('loadMore') }}</Button>
      </details>
      <details v-if="flow.plan.ignored_count">
        <AssetSummaryRow :count="flow.plan.ignored_count">{{ t('importIgnoredLabel') }}</AssetSummaryRow>
        <p v-for="(name, index) in flow.plan.ignored_names?.slice(0, shownCount)" :key="index">{{ name }}</p>
        <Button v-if="shownCount < flow.plan.ignored_count" size="sm" variant="secondary" @click="shownCount += filePageSize">{{ t('loadMore') }}</Button>
      </details>
    </div>
  </section>
</template>

<style scoped>
.source, .modes { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; }
.source { padding-bottom: 1rem; }
.modes { gap: .5rem; }
.options { display: flex; gap: .125rem; background: var(--secondary); padding: .125rem; border-radius: .5rem; }
.options :deep(button) { flex: 1 1 0; min-width: 0; height: auto; min-height: 2rem; gap: .375rem; white-space: normal; padding: .25rem; font-size: .75rem; }
.options :deep([data-state="on"]) { background: var(--background); color: var(--foreground); border-radius: .375rem; }
.pickers { display: flex; flex-wrap: wrap; gap: .5rem; }
.pickers > button { flex: 1 1 auto; }
.selection { padding: .75rem; border-radius: .5rem; border: 1px solid var(--border); }
.selection-heading { display: flex; align-items: center; justify-content: space-between; gap: .5rem; }
.selection-heading > button { flex: none; }
.selection-heading strong, .selection p { overflow-wrap: anywhere; }
.selection p, small { font-size: .875rem; color: var(--muted-foreground); }
</style>
