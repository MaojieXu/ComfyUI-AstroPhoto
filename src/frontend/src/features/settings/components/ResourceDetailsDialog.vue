<script setup lang="ts">
import DisclosureRow from '@/shared/components/DisclosureRow.vue'
import { computed, inject, onUnmounted, ref, shallowRef, watch } from 'vue'
import { resourceOwnerKey } from '@/host/types'
import { useI18n } from 'vue-i18n'
import { parseResourceDetails, parseResourceTraceStatus } from '@/api/resources'
import type { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import ResourceDialog from '@/shared/components/ResourceDialog.vue'
import FormItem from '@/shared/components/FormItem.vue'
import { Button, Switch, Tab, TabList } from '@/shared/ui'
import InlineFeedback from '@/shared/components/InlineFeedback.vue'
import { formatSize } from '@/shared/formatSize'
function selectResourceView(viewName: string) {
  const nextView = resourceViews.find(resourceView => resourceView === viewName)
  if (!nextView || nextView === selectedView.value) return
  selectedView.value = nextView
  selectedResourceId.value = undefined
  pageCursor.value = ''
}


const props = defineProps<{
  owner: ReturnType<typeof useRuntimeStatus>
  releaseFeedback: string
  isReclamationPending: boolean
}>()
defineEmits<{ close: []; release: []; openCache: [] }>()
const { t, locale } = useI18n()
const resourceViews = ['memory', 'disk', 'process'] as const
const selectedView = ref<typeof resourceViews[number]>('memory')
const pageCursor = ref('')
const selectedResourceId = ref<number>()
const resourcePage = shallowRef<ReturnType<typeof parseResourceDetails>>()
const isTracePending = ref(false)
const hasRequestFailure = ref(false)
const dialogController = new AbortController()
let pageController: AbortController | undefined
let refreshTimer: ReturnType<typeof setTimeout> | undefined

const resolveResourceOwner = inject(resourceOwnerKey, undefined)
function formatResourceOwner(resourceOwner: { canvasId: number | null; operationId: number | null; assetId: number | null; nodeId?: string }) {
  if (resourceOwner.assetId !== null) return t('resourceAsset', { id: resourceOwner.assetId })
  if (resourceOwner.canvasId !== null) {
    const titles = resolveResourceOwner?.(resourceOwner.canvasId, resourceOwner.nodeId)
    if (titles?.workflowTitle && titles.nodeTitle) return titles.workflowTitle + ' · ' + titles.nodeTitle
    return t('resourceNode', {
      canvas: [resourceOwner.canvasId, titles?.workflowTitle].filter(Boolean).join(' '),
      node: [resourceOwner.nodeId ?? '—', titles?.nodeTitle].filter(Boolean).join(' '),
    })
  }
  return resourceOwner.operationId === null ? t('resourceShared') : t('resourceTask', { id: resourceOwner.operationId })
}
const resourceGroups = computed(() => {
  const groupedResources = new Map<string, ReturnType<typeof parseResourceDetails>['items']>()
  for (const resourceItem of resourcePage.value?.items ?? []) {
    const ownerKey = JSON.stringify([resourceItem.assetId, resourceItem.canvasId, resourceItem.nodeId, resourceItem.operationId])
    const ownerResources = groupedResources.get(ownerKey)
    if (ownerResources) ownerResources.push(resourceItem)
    else groupedResources.set(ownerKey, [resourceItem])
  }
  return groupedResources
})
function formatOwnerUsage(resources: ReturnType<typeof parseResourceDetails>['items']) {
  if (selectedResourceId.value || pageCursor.value || resourcePage.value?.nextCursor || resources.length < 2) return
  if (resources.some(resource => resource.resourceKind === 'mmap' || resource.allocatedBytes === null || resource.parentResourceId)) return
  return formatSize(resources.reduce((sum, resource) => sum + (resource.allocatedBytes ?? 0), 0))
}

async function refreshDetails() {
  clearTimeout(refreshTimer)
  pageController?.abort()
  if (dialogController.signal.aborted || isTracePending.value) return
  const requestController = new AbortController()
  pageController = requestController
  try {
    if (document.hidden) return
    const runtimeTarget = props.owner.runtimeTarget()
    const query = new URLSearchParams({ view: selectedView.value })
    if (selectedResourceId.value) query.set('resource_id', String(selectedResourceId.value))
    if (pageCursor.value) query.set('cursor', pageCursor.value)
    const nextPage = await props.owner.client.json('/resources/details?' + query, {
      target: runtimeTarget, signal: requestController.signal, cache: 'no-store', parse: parseResourceDetails,
    })
    if (requestController.signal.aborted || runtimeTarget !== props.owner.runtimeTarget() || nextPage.runtimeId !== runtimeTarget.runtimeId) return
    resourcePage.value = nextPage
    hasRequestFailure.value = false
  } catch {
    if (!requestController.signal.aborted) hasRequestFailure.value = true
  } finally {
    if (!requestController.signal.aborted) refreshTimer = setTimeout(refreshDetails, 1500)
  }
}

async function setResourceTrace(isEnabled: boolean) {
  if (isTracePending.value) return
  isTracePending.value = true
  pageController?.abort()
  try {
    const traceStatus = await props.owner.client.json('/resources/trace', {
      target: props.owner.runtimeTarget(), method: 'POST', body: { enabled: isEnabled },
      signal: dialogController.signal, parse: parseResourceTraceStatus,
    })
    if (resourcePage.value) resourcePage.value = { ...resourcePage.value, diagnostics: traceStatus }
  } catch {
    hasRequestFailure.value = true
  } finally {
    isTracePending.value = false
    void refreshDetails()
  }
}

watch([selectedView, selectedResourceId, pageCursor], () => {
  resourcePage.value = undefined
  hasRequestFailure.value = false
  void refreshDetails()
}, { immediate: true })
onUnmounted(() => {
  clearTimeout(refreshTimer)
  pageController?.abort()
  dialogController.abort()
})
</script>

<template>
  <ResourceDialog open :title="t('resourceDetails')" :close-label="t('close')" @close="$emit('close')">
    <slot />
    <TabList :model-value="selectedView" class="ap-tools" :aria-label="t('resourceDetails')" @update:model-value="selectResourceView">
      <Tab v-for="viewName in resourceViews" :key="viewName" :value="viewName">{{ t('resourceView_' + viewName) }}</Tab>
    </TabList>
    <div role="tabpanel" :id="'tabpanel-' + selectedView" :aria-labelledby="'tab-' + selectedView">
    <Button v-if="selectedResourceId" size="sm" variant="muted-textonly" @click="selectedResourceId = undefined; pageCursor = ''">{{ t('resourceBackToList') }}</Button>
    <InlineFeedback v-if="hasRequestFailure" severity="error" :message="t('resourceReadFailed')">
      <Button size="sm" variant="secondary" @click="refreshDetails">{{ t('retry') }}</Button>
    </InlineFeedback>
    <template v-else-if="resourcePage">
      <div class="ap-scroll-body entries">
        <p v-if="!resourceGroups.size" class="empty hint">{{ t('resourceEmpty_' + selectedView) }}</p>
        <section v-for="[ownerKey, ownerResources] in resourceGroups" :key="ownerKey">
          <h4 class="ap-heading">{{ formatResourceOwner(ownerResources[0]!) }} <span class="hint">{{ formatOwnerUsage(ownerResources) }}</span></h4>
          <details v-for="resourceItem in ownerResources" :key="resourceItem.resourceId" :open="!!selectedResourceId">
            <DisclosureRow>
              {{ resourceItem.softwareName ?? t('resourceKind_' + resourceItem.resourceKind) }} · {{ t('resourceState_' + resourceItem.resourceState) }}
              <template #extra><span v-if="resourceItem.resourceKind === 'mmap'">{{ t('resourceMapped') }} </span>{{ resourceItem.allocatedBytes === null ? t('envUnavailable') : formatSize(resourceItem.allocatedBytes) }}</template>
            </DisclosureRow>
            <small v-if="resourceItem.canvasId !== null">{{ t('resourceNode', { canvas: resourceItem.canvasId, node: resourceItem.nodeId ?? '—' }) }}</small>
            <small>#{{ resourceItem.resourceId }} · {{ t('resourceExecution', { id: resourceItem.executionId }) }} · {{ t('resourceReaders', { count: resourceItem.readerCount }) }}</small>
            <Button v-if="resourceItem.readerCount && !selectedResourceId" size="sm" variant="muted-textonly" @click="selectedResourceId = resourceItem.resourceId; pageCursor = ''">{{ t('resourceViewReaders') }}</Button>
            <div v-if="resourceItem.parentResourceId">{{ t('resourceSource', { id: resourceItem.parentResourceId }) }}</div>
            <div v-if="resourceItem.processGeneration">{{ t('resourceProcessGeneration', { id: resourceItem.processGeneration }) }}</div>
            <div v-for="reader in resourceItem.readers" :key="reader.borrowId">{{ formatResourceOwner(reader) }} · {{ t('resourceExecution', { id: reader.executionId }) }}</div>
          </details>
        </section>
      </div>
      <Button v-if="pageCursor" size="sm" variant="muted-textonly" @click="pageCursor = ''">{{ t('resourceFirst') }}</Button>
      <Button v-if="resourcePage.nextCursor" size="sm" variant="secondary" @click="pageCursor = resourcePage.nextCursor">{{ t('resourceNext') }}</Button>
      <details>
        <DisclosureRow>{{ t('resourceDiagnostics') }}</DisclosureRow>
          <p class="hint">{{ t('resourceHint_' + selectedView) }}</p>
          <small class="hint">{{ t('resourceLastSample', { time: new Date(resourcePage.sampledAt).toLocaleTimeString(locale) }) }}</small>
      <FormItem id="resource-trace" v-slot="{ control: traceControl }" size="compact" :label="t('resourceTrace')" :tooltip="t('resourceTraceHelp')">
        <Switch v-bind="traceControl" :disabled="isTracePending" :model-value="resourcePage.diagnostics.isEnabled" @update:model-value="setResourceTrace" />
      </FormItem>
      </details>
      <small v-if="!resourcePage.diagnostics.isAvailable">{{ t('resourceTraceFailed') }}</small>
      <small v-if="resourcePage.diagnostics.droppedCount">{{ t('resourceDropped', { count: resourcePage.diagnostics.droppedCount }) }}</small>
    </template>
    <p v-else-if="!hasRequestFailure">{{ t('resourceLoading') }}</p>
    </div>
    <small role="status">{{ releaseFeedback || t('resourceReleaseHint') }}</small>
    <template #actions>
      <Button v-if="selectedView === 'disk'" variant="secondary" @click="$emit('openCache')">{{ t('storageTab_cache') }}</Button>
      <Button variant="secondary" :disabled="isReclamationPending" @click="$emit('release')">{{ t(isReclamationPending ? 'resourcesReleasing' : 'resourcesRelease') }}</Button>
    </template>
  </ResourceDialog>
</template>

<style scoped>
.ap-tools { margin-block: 1rem .5rem; }
.empty { padding: 1rem 0; text-align: center; }
.entries { margin-block: .75rem; overflow-wrap: anywhere; }
.ap-heading { display: flex; justify-content: space-between; gap: .5rem; }
.hint, small { font-weight: 400; }
small { display: block; margin-block: .375rem; }
section { border-top: 1px solid var(--border); padding-block: .75rem; }
.hint, small { color: var(--muted-foreground); }
</style>
