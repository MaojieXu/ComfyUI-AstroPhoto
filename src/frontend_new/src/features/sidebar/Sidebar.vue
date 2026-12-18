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
import ProjectsPage from '../projects/ProjectsPage.vue'
import SettingsPage from '../settings/SettingsPage.vue'
import TaskBar from '../tasks/TaskBar.vue'
import SidebarLayout from './SidebarLayout.vue'

defineOptions({ name: 'AstroPhotoSidebar' })
const props = defineProps<{ client: ApiClient; events?: HostEvents }>()
const connection = useRuntimeStatus(props.client.transport, [], props.client.report)
const sync = props.events && useRuntimeSync(props.events, connection)
const { state: runtime } = connection
function refreshStatus() {
  if (sync) sync.checkIdentity()
  else void connection.refresh().catch(() => { /* The owner exposes the failure to the view. */ })
}
refreshStatus()
onUnmounted(() => {
  if (sync) sync.dispose()
  else connection.dispose()
})
const { t } = useI18n()
const tabs = ['nodes', 'projects', 'assets', 'devices'] as const
type TabId = typeof tabs[number]
const active = ref<TabId>('nodes')
const settings = ref<'settings' | 'software' | null>(null)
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
  if (!close && settings.value === 'software') {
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
          <ProjectsPage v-else-if="!settings && active === key && key === 'projects'" />
          <AssetsPage v-else-if="!settings && active === key && key === 'assets'" />
          <EquipmentPage v-else-if="!settings && active === key && key === 'devices'"
            ref="equipment" :client :runtime :offline="connection.offline.value" @refresh="refreshStatus" @top="scrollToTop"
          />
        </KeepAlive>
      </div>
      <SettingsPage v-if="settings" :key="settings" :software="settings === 'software'" @back="back()" @open-software="settings = 'software'" />
      <template #footer><TaskBar :client :enabled="runtime.phase === 'ready' && runtime.snapshot.capabilities.tasks?.available === true" /></template>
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
