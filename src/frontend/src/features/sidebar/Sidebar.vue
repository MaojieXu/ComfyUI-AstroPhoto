<script setup lang="ts">
import { nextTick, onUnmounted, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import type { ApiClient } from '@/api/client'
import { Button, Tab, TabList, TooltipProvider } from '@/shared/ui'
import AssetsPage from '../assets/AssetsPage.vue'
import EquipmentPage from '../equipment/EquipmentPage.vue'
import McpConnectionPopover from '../mcp/components/McpConnectionPopover.vue'
import type { HostEvents } from '@/host/types'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import NodesPage from '../nodes/NodesPage.vue'
import ProjectsPage from '../assets/projects/ProjectsPage.vue'
import SettingsPage from '../settings/SettingsPage.vue'
import TaskBar from '../tasks/TaskBar.vue'
import SidebarLayout from './SidebarLayout.vue'

defineOptions({ name: 'AstroPhotoSidebar' })
const props = defineProps<{ client: ApiClient; events?: HostEvents }>()
const storageRoutes = ['/equipment', '/equipment-setups'].flatMap(base => [
  'GET ' + base, 'POST ' + base, 'GET ' + base + '/:id', 'PATCH ' + base + '/:id',
  'DELETE ' + base + '/:id', 'GET ' + base + '/:id/usage', 'GET ' + base + '/:id/deletion-impact',
])
storageRoutes.push(
  'POST /settings/environment/open-folder',
  'GET /projects', 'POST /projects', 'GET /projects/:id', 'PATCH /projects/:id', 'DELETE /projects/:id',
  'POST /projects/:id/folders', 'PATCH /projects/:id/folders/:id', 'DELETE /projects/:id/folders/:id',
  'POST /projects/:id/folders/:id/assets', 'DELETE /projects/:id/folders/:id/assets/:id',
  'GET /assets',
  'GET /assets/:id',
  'GET /assets/:id/preview',
  'GET /assets/:id/files',
  'PATCH /assets/:id',
  'PATCH /assets/:id/files/:id',
  'GET /assets/:id/references',
  'GET /assets/:id/provenance',
  'GET /media/capabilities',
  'PUT /asset-uploads/:upload_uuid',
  'POST /asset-uploads/release',
  'POST /asset-imports/preview',
  'GET /asset-imports/preview/:preview_id',
  'DELETE /asset-imports/preview/:preview_id',
  'POST /asset-imports',
  'GET /asset-imports/:operation_id',
  'POST /asset-imports/:operation_id/retry',
  'POST /asset-imports/:operation_id/cancel',
  'POST /asset-export-destinations',
  'POST /assets/:id/exports',
  'GET /asset-exports/:operation_id',
  'POST /asset-exports/:operation_id/cancel',
  'POST /asset-exports/:operation_id/verify',
  'GET /storage/operations',
  'GET /storage/operations/:operation_id',
  'POST /storage/operations/lookup',
  'POST /assets/:id/open-folder',
  'GET /assets/:id/files/:id/deletion-impact',
  'DELETE /assets/:id/files/:id',
  'GET /assets/:id/deletion-impact',
  'DELETE /assets/:id',
  'POST /assets/:id/files/:id/repairs',
)
const connection = useRuntimeStatus(props.client.transport, storageRoutes)
const sync = useRuntimeSync(props.events, connection)
sync.checkIdentity()
onUnmounted(sync.dispose)
const { t } = useI18n()
const tabs = ['nodes', 'projects', 'assets', 'devices'] as const
type TabId = typeof tabs[number]
const active = ref<TabId>('nodes')
const taskRefreshKey = ref(0)
const settingsPage = useTemplateRef('settingsPage')
const settings = ref<'environment' | 'settings' | 'software' | null>(null)
const equipment = useTemplateRef('equipment')
const panels = useTemplateRef('panels')
let trigger: HTMLElement | null = null
let switching = false

async function navigate(target: string) {
  if (target === active.value || switching) return
  switching = true
  try {
    const focus = document.activeElement
    if (active.value === 'devices' && !await equipment.value?.[0]?.canLeave()) return
    if (target === 'settings') {
      trigger = focus instanceof HTMLElement ? focus : null
      settings.value = target
    } else if (tabs.some(tab => tab === target)) {
      active.value = target as TabId
    }
  } finally {
    switching = false
  }
}

async function back(close = false) {
  if (settingsPage.value && !await settingsPage.value.canLeave()) return
  if (!close && (settings.value === 'software' || settings.value === 'environment')) {
    settings.value = 'settings'
    return
  }
  settings.value = null
  await nextTick()
  trigger?.focus({ preventScroll: true })
}

function scrollToTop() {
  const panel = panels.value?.find(el => el.id === 'tabpanel-devices')
  if (panel) panel.scrollTop = 0
}

function operationAccepted() {
  taskRefreshKey.value++
}
</script>

<template>
  <TooltipProvider>
    <SidebarLayout :title="t('title')">
      <template #actions>
        <McpConnectionPopover :owner="connection" :events="props.events" />
        <Button
          size="icon" variant="muted-textonly" icon="icon-[lucide--settings]"
          :title="t('settings')" :aria-label="t('settings')" :aria-pressed="!!settings"
          @click="settings ? back(true) : navigate('settings')"
        />
      </template>
      <template #navigation>
        <TabList v-show="!settings" :model-value="active" class="ap-tabs" :aria-label="t('gallery')" @update:model-value="navigate">
          <Tab v-for="key in tabs" :key="key" :value="key">{{ t(key) }}</Tab>
        </TabList>
      </template>
      <div
        v-for="key in tabs"
        v-show="!settings && active === key"
        :id="'tabpanel-' + key"
        :key="key"
        ref="panels"
        data-tree-scroll
        class="ap-panel"
        :class="{ 'ap-assets-panel': key === 'assets' }"
        role="tabpanel"
        :aria-labelledby="'tab-' + key"
      >
        <KeepAlive>
          <NodesPage v-if="!settings && active === key && key === 'nodes'" />
          <ProjectsPage v-else-if="!settings && active === key && key === 'projects'" :owner="connection" :sync @operation-accepted="operationAccepted" />
          <AssetsPage v-else-if="!settings && active === key && key === 'assets'" :owner="connection" :sync @operation-accepted="operationAccepted" />
          <EquipmentPage v-else-if="!settings && active === key && key === 'devices'"
            ref="equipment" :owner="connection" :sync @top="scrollToTop"
          />
        </KeepAlive>
      </div>
      <SettingsPage v-if="settings" :key="settings" ref="settingsPage" :owner="connection" :page="settings"
        @open-environment="settings = 'environment'" @cancel="settings = 'settings'" @back="back()" @open-software="settings = 'software'" />
      <template #footer><TaskBar :owner="connection" :sync :refresh-key="taskRefreshKey" /></template>
    </SidebarLayout>
  </TooltipProvider>
</template>

<style scoped>
.ap-panel.ap-assets-panel { overflow: hidden; padding-bottom: 0; }
.ap-tabs {
  display: flex;
  flex: none;
  align-items: center;
  min-height: 2.75rem;
  gap: 0.25rem;
  box-sizing: border-box;
  padding: 0.375rem 1rem;
  flex-wrap: wrap;
}
@container (width < 20rem) {
  .ap-tabs { padding-inline: 0.5rem; gap: 0; }
  .ap-tabs :deep([role="tab"]) { padding-inline: 0.375rem; }
}
</style>
