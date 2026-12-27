<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import {
  loadSoftware, software,
  type SoftwareExternal, type SoftwareExternalStatus, type SoftwareItem, type SoftwarePickerOwner,
} from '@/api/software'
import FormActions from '@/shared/components/FormActions.vue'
import FormLayout from '@/shared/components/FormLayout.vue'
import ResourceDetailFields from '@/shared/components/ResourceDetailFields.vue'
import ResourceDetailHeader from '@/shared/components/ResourceDetailHeader.vue'
import SettingGroup from '@/shared/components/SettingGroup.vue'
import { Button, Switch } from '@/shared/ui'
import ExternalProgramSettings from './components/ExternalProgramSettings.vue'

type ExternalSoftwareItem = SoftwareItem & { external: SoftwareExternal }
type ProgramState = { busy: boolean; saving: boolean; canSave: boolean }

const props = defineProps<{ owner: SoftwarePickerOwner }>()
const emit = defineEmits<{ back: [] }>()
const { t, locale } = useI18n()
const language = computed<'zh' | 'en'>(() => locale.value === 'zh' ? 'zh' : 'en')
const externalStatusKeys: Record<SoftwareExternalStatus, string> = {
  ready: 'softwareExternalReady',
  not_found: 'softwareExternalNotFound',
  invalid: 'softwareExternalInvalid',
  unsupported: 'softwareExternalUnsupported',
}
const settings = useTemplateRef<InstanceType<typeof ExternalProgramSettings>>('settings')
const selected = ref('')
const detail = computed(() => software.value?.packages.find(item => item.id === selected.value))
const externalDetail = computed<ExternalSoftwareItem | undefined>(() => {
  const item = detail.value
  return item?.external ? { ...item, external: item.external } : undefined
})
const detailFields = computed(() => {
  const item = detail.value
  if (!item) return []
  return [
    { label: t('softwareStatus'), value: t(item.enabled ? 'softwareOn' : 'softwareOff') },
    { label: t('softwareBase'), value: item.count },
    { label: t('softwareBatch'), value: item.nodeIds.length - item.count },
  ]
})
const catalogBusy = ref(false)
const catalogFailed = ref(false)
const programState = ref<ProgramState>({ busy: false, saving: false, canSave: false })
let catalogRequestController: AbortController | undefined
let catalogToken = 0

function displayStatus(item: SoftwareItem) {
  return t(item.external ? externalStatusKeys[item.external.programStatus] : item.enabled ? 'softwareOn' : 'softwareOff')
}

function statusMeta(item: SoftwareItem) {
  const parts: string[] = []
  if (item.external) {
    parts.push(t(item.enabled ? 'softwareOn' : 'softwareOff'))
    if (item.external.version) parts.push(item.external.version)
  }
  parts.push(t('softwareTypes', { count: item.nodeIds.length }))
  return ' · ' + parts.join(' · ')
}

function statusTone(item: SoftwareItem) {
  if (item.external?.programStatus === 'invalid' || item.external?.programStatus === 'unsupported') return 'error'
  if (item.external?.programStatus === 'not_found') return 'warning'
  return item.available ? 'ready' : 'idle'
}

function openDetail(id: string) {
  selected.value = id
  programState.value = { busy: false, saving: false, canSave: false }
}

function closeDetail() {
  selected.value = ''
  programState.value = { busy: false, saving: false, canSave: false }
}

function back() {
  if (!detail.value) emit('back')
  else if (!programState.value.saving) closeDetail()
}

function updateProgramState(state: ProgramState) {
  programState.value = state
}

function saveProgram() {
  settings.value?.saveProgram()
}

function cancelEdit() {
  settings.value?.cancelEdit()
}

async function refresh(change?: { id: string; enabled: boolean }) {
  if (catalogBusy.value) return
  const controller = catalogRequestController = new AbortController()
  const token = ++catalogToken
  catalogBusy.value = true
  catalogFailed.value = false
  try {
    await loadSoftware(props.owner, change, controller.signal)
  } catch {
    if (controller.signal.aborted || token !== catalogToken) return
    catalogFailed.value = true
    if (change) await loadSoftware(props.owner, undefined, controller.signal).catch(() => undefined)
  } finally {
    if (token === catalogToken) {
      catalogBusy.value = false
      catalogRequestController = undefined
    }
  }
}

onMounted(() => void refresh())
onBeforeUnmount(() => {
  catalogToken++
  catalogRequestController?.abort()
})
</script>

<template>
  <section class="ap-panel software">
    <ResourceDetailHeader :title="detail?.name[language] ?? t('software')"
      :back-disabled="programState.saving" @back="back" />
    <div class="ap-scroll-body">
      <div v-if="catalogFailed" class="catalog-alert" role="alert">
        {{ t('softwareFailed') }}
        <Button variant="muted-textonly" @click="refresh()">{{ t('retry') }}</Button>
      </div>
      <p v-if="!software && !catalogFailed" role="status">{{ t('loading') }}</p>
      <p v-else-if="software && !software.packages.length">{{ t('softwareEmpty') }}</p>
      <template v-if="detail">
        <div class="detail-copy">
          <p class="description">{{ detail.description[language] }}</p>
          <FormLayout>
            <ExternalProgramSettings v-if="externalDetail" :key="externalDetail.id" ref="settings"
              :owner :item="externalDetail" :revision="software?.revision ?? 0" :language :disabled="catalogBusy"
              @program-state-changed="updateProgramState" />
            <SettingGroup v-else :title="detail.name[language]">
              <ResourceDetailFields :items="detailFields" />
            </SettingGroup>
            <SettingGroup v-if="detail.groups.length" :title="t('softwareGroups')">
              <ul class="group-list">
                <li v-for="(group, index) in detail.groups" :key="group.name.en + '-' + index">
                  <div class="group-heading">
                    <strong>{{ group.name[language] }}</strong>
                    <span>{{ group.titles.length || group.count }}</span>
                  </div>
                  <ul v-if="group.titles.length" class="group-titles">
                    <li v-for="(title, titleIndex) in group.titles" :key="title.en + '-' + titleIndex">
                      {{ title[language] }}
                    </li>
                  </ul>
                </li>
              </ul>
            </SettingGroup>
          </FormLayout>
        </div>
      </template>
      <template v-else-if="software">
        <div class="software-list">
          <article v-for="bundle in software.packages" :key="bundle.id">
            <button type="button" class="software-open" @click="openDetail(bundle.id)">
              <strong>{{ bundle.name[language] }}</strong>
              <small>{{ bundle.description[language] }}</small>
              <small class="status-line" role="status">
                <i class="status-dot" :class="statusTone(bundle)" aria-hidden="true" />
                <span>{{ displayStatus(bundle) }}{{ statusMeta(bundle) }}</span>
                <span class="chevron" aria-hidden="true">›</span>
              </small>
            </button>
            <Switch :aria-label="bundle.name[language]" :model-value="bundle.enabled" :disabled="catalogBusy || catalogFailed"
              @update:model-value="enabled => refresh({ id: bundle.id, enabled })" />
          </article>
        </div>
      </template>
    </div>
    <FormActions v-if="externalDetail" :cancel-label="t('cancel')"
      :cancel-disabled="programState.busy || catalogBusy" @cancel="cancelEdit">
      <Button type="button" variant="primary" :disabled="!programState.canSave || catalogBusy"
        :loading="programState.saving" @click="saveProgram">{{ t('save') }}</Button>
    </FormActions>
  </section>
</template>

<style scoped>
.software { display: flex; flex-direction: column; min-width: 0; }
.software > header, .software > footer { flex: none; }
.ap-scroll-body { flex: 1; min-width: 0; padding-block-end: 1rem; }
.catalog-alert { display: flex; flex-wrap: wrap; align-items: center; gap: .25rem; margin-bottom: .75rem; }
.software-list { display: grid; gap: .5rem; }
article {
  display: flex; align-items: center; gap: .75rem; min-width: 0; padding: .9rem;
  border: 1px solid var(--border); border-radius: .5rem;
}
.software-open { flex: 1; min-width: 0; text-align: start; color: inherit; background: transparent; padding: 0; border: none; cursor: pointer; }
.software-open:hover strong { text-decoration: underline; }
.software-open strong, small { overflow-wrap: anywhere; }
small, .description { color: var(--muted-foreground); }
small { display: block; margin-top: .45rem; }
.status-line { display: flex; flex-wrap: wrap; align-items: center; gap: .25rem .35rem; min-width: 0; }
.status-dot { display: inline-block; width: .5rem; height: .5rem; flex: none; border-radius: 50%; background: var(--muted-foreground); }
.status-dot.ready { background: var(--success, #39ba80); }
.status-dot.warning { background: #d99b2b; }
.status-dot.error { background: var(--destructive); }
.status-dot.idle { background: var(--muted-foreground); }
.chevron { margin-inline-start: auto; }
.detail-copy { max-width: 47.5rem; }
.description { margin: 0 0 .75rem; overflow-wrap: anywhere; }
.group-list, .group-titles { list-style: none; padding: 0; margin: 0; }
.group-list { display: grid; gap: .75rem; }
.group-list > li + li { padding-top: .75rem; border-top: 1px solid var(--border); }
.group-heading { display: flex; align-items: baseline; justify-content: space-between; gap: .75rem; }
.group-heading span { color: var(--muted-foreground); font-variant-numeric: tabular-nums; }
.group-titles { display: flex; flex-wrap: wrap; gap: .35rem; margin-top: .4rem; }
.group-titles li {
  max-width: 100%; padding: .15rem .45rem; border: 1px solid var(--border); border-radius: .375rem;
  color: var(--muted-foreground); font-size: var(--text-xs, .75rem); overflow-wrap: anywhere;
}
</style>
