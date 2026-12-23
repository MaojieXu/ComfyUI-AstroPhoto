<script setup lang="ts">
import FieldHelp from '@/shared/components/FieldHelp.vue'
import { computed, ref, useId, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Input, Menu, Textarea, ToggleGroup, ToggleGroupItem } from '@/shared/ui'
import AssetSummaryRow from './AssetSummaryRow.vue'
import AssetImportFiles from './AssetImportFiles.vue'
import type { AssetImportFlow } from '../composables/useAssetImport'

const props = defineProps<{ flow: AssetImportFlow; append: boolean; selectedSize: string }>()
const flow = computed(() => props.flow)
const { t } = useI18n()
const uploadLabel = computed(() => t('importUpload', { done: flow.value.uploadedCount, total: flow.value.files.length }))
const pathId = useId()
const pathLabel = computed(() => t(flow.value.sourceKind === 'host_paths' ? 'hostPaths' : 'hostDirectory'))
const picker = useTemplateRef('picker')
const dragging = ref(false)
const media = [
  ['sequence', 'imageSequence', 'icon-[lucide--images]'],
  ['image', 'singleImage', 'icon-[lucide--image]'],
  ['video', 'video', 'icon-[lucide--video]'],
] as const
const sources = [['browser', 'selectFiles'], ['host_paths', 'hostPaths'], ['host_directory', 'hostDirectory']] as const
const choices = computed(() => sources.map(([value, label]) => ({
  label: t(label), icon: flow.value.sourceKind === value ? 'icon-[lucide--check]' : undefined,
  command: () => { flow.value.sourceKind = value },
})))
const supported = computed(() => flow.value.capabilityFor(flow.value.mediaType).filter(item => item.import !== 'unsupported')
  .map(item => item.source_format.toUpperCase()).join(' · '))
const replacing = ref(false)
function choose(replace = false) {
  replacing.value = replace
  picker.value?.click()
}
const fileActions = computed(() => [
  { label: t('importReplace'), command: () => choose(true) },
  { label: t('importClearFiles'), command: () => flow.value.clearFiles() },
])
function select(files?: FileList | null, replace = false) {
  dragging.value = false
  if (files?.length && !flow.value.busy) flow.value.addFiles(files, replace)
  if (picker.value) picker.value.value = ''
}
</script>

<template>
  <section v-if="flow.busy" class="upload" role="status">
    <template v-if="flow.uploading">
      <span class="upload-meter">{{ uploadLabel }}</span>
      <progress :max="flow.files.length" :value="flow.uploadedCount" :aria-label="uploadLabel" />
      <small>{{ flow.files[flow.uploadedCount]?.name }}</small>
    </template>
    <span v-else>{{ t('assetImportChecking') }}</span>
  </section>
  <template v-else>
    <section class="source">
      <div v-if="!append" class="modes">
        <span class="text-muted-foreground">
          {{ t('importAs') }}
          <FieldHelp :label="t('importAs')" :text="t('helpImportAs')" />
        </span>
        <ToggleGroup class="options" type="single" :allow-empty="false" :aria-label="t('importAs')" :model-value="flow.mediaType"
          @update:model-value="value => flow.mediaType = media.find(([type]) => type === value)?.[0] ?? flow.mediaType">
          <ToggleGroupItem v-for="[value, label, icon] in media" :key="value" :value="value">
            <i :class="icon" class="size-4" aria-hidden="true" />{{ t(label) }}
          </ToggleGroupItem>
        </ToggleGroup>
      </div>
      <p v-if="!flow.capabilities && !flow.error" role="status">{{ t('loadingMediaCapabilities') }}</p>
      <p v-else-if="flow.capabilities && !supported" role="alert">{{ t('mediaTypeUnsupported') }}</p>
      <template v-if="flow.sourceKind === 'browser'">
        <input ref="picker" type="file" multiple hidden :aria-label="t('importSelect')" @change="select(picker?.files, replacing)" />
        <div class="drop" :class="{ dragging, filled: flow.files.length }"
          @dragover.prevent.stop="dragging = true" @dragleave.self="dragging = false" @drop.prevent.stop="select($event.dataTransfer?.files)">
          <i class="icon-[lucide--upload] text-muted-foreground" aria-hidden="true" />
          <span v-if="flow.files.length">{{ t('sourceFileCount', { count: flow.files.length }) }} · {{ selectedSize }}</span>
          <span v-else>{{ t('importDrop') }}</span>
          <Button type="button" variant="secondary" size="md" @click="choose()">
            {{ t(flow.files.length ? 'importAddFiles' : 'importSelect') }}
          </Button>
          <Button v-if="flow.mediaType === 'image' && !flow.files.length" type="button" variant="muted-textonly"
            size="md" @click="flow.sourceKind = 'host_paths'">
            {{ t('importDirectPath') }}
          </Button>
          <Menu v-if="flow.files.length" :items="fileActions">
            <template #trigger>
              <Button type="button" size="icon" variant="muted-textonly" icon="icon-[lucide--ellipsis]" :aria-label="t('moreActions')" />
            </template>
          </Menu>
        </div>
        <div v-if="flow.duplicateCount" role="status" class="ap-tools">
          <span>{{ t('importSkippedDuplicates', { count: flow.duplicateCount }) }}</span>
          <Button type="button" size="sm" variant="secondary" @click="flow.resolveDuplicates(true)">{{ t('importAddAnyway') }}</Button>
          <Button type="button" size="sm" variant="muted-textonly" @click="flow.resolveDuplicates(false)">{{ t('importDismiss') }}</Button>
        </div>
      </template>
      <template v-else>
        <div>
          <label :for="pathId">{{ pathLabel }}</label>
          <FieldHelp :label="pathLabel" :text="t('assetPathHelp')" />
        </div>
        <template v-if="flow.sourceKind === 'host_paths'">
          <Textarea :id="pathId" v-model="flow.hostPaths" rows="4" :placeholder="t('onePathPerLine')" />
          <small>{{ t('importDirectHint') }}</small>
        </template>
        <Input v-else :id="pathId" v-model="flow.hostDirectory" :placeholder="t('absoluteLocalDirectory')" />
      </template>
      <Menu :items="choices">
        <template #trigger>
          <Button type="button" variant="muted-textonly" size="md">
            {{ t(flow.sourceKind === 'browser' ? 'importLocations' : 'source') }}
            <i class="icon-[lucide--chevron-down] size-4" aria-hidden="true" />
          </Button>
        </template>
      </Menu>
      <details v-if="supported && !flow.files.length">
        <AssetSummaryRow>{{ t('importFormats') }}</AssetSummaryRow>
        <small>{{ supported }}</small>
      </details>
    </section>
    <AssetImportFiles v-if="flow.sourceKind === 'browser' && flow.files.length" :flow />
  </template>
</template>

<style scoped>
.source, .upload, .modes { display: grid; grid-template-columns: minmax(0, 1fr); gap: .75rem; }
.source { padding-bottom: 1rem; }
.source > button { justify-self: start; }
.modes { gap: .5rem; }
.options { display: flex; gap: .125rem; background: var(--secondary); padding: .125rem; border-radius: .5rem; }
.options :deep(button) { flex: 1 1 0; min-width: 0; height: auto; min-height: 2rem; gap: .375rem; white-space: normal; padding: .25rem; font-size: .75rem; }
.options :deep([data-state="on"]) { background: var(--background); color: var(--foreground); border-radius: .375rem; }
.drop { display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 2rem .75rem; gap: .875rem; border: 1px dashed var(--border); border-radius: .75rem; }
.drop > i { width: 1.75rem; height: 1.75rem; }
.drop.filled { flex-direction: row; flex-wrap: wrap; justify-content: space-between; gap: .5rem; padding: .75rem; border-style: solid; }
.filled > i { width: 1rem; height: 1rem; }
.filled > span { flex: 1 1 9rem; min-width: 0; overflow-wrap: anywhere; }
.drop.dragging { background: var(--secondary); border-color: var(--foreground); }
.drop.dragging > * { pointer-events: none; }
.upload { padding-block: 1rem; }
.upload-meter { font-variant-numeric: tabular-nums; }
progress { width: 100%; height: .375rem; border: none; border-radius: 1rem; overflow: hidden; appearance: none; background: var(--secondary); }
progress::-webkit-progress-bar { background: var(--secondary); }
progress::-webkit-progress-value { background: var(--primary, var(--foreground)); border-radius: inherit; }
progress::-moz-progress-bar { background: var(--primary, var(--foreground)); }
small { color: var(--muted-foreground); overflow-wrap: anywhere; }
@container (width < 25rem) { .modes i { display: none; } }
</style>
