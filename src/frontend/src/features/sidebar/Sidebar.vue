<script setup lang="ts">
import { nextTick, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { Button, Tab, TabList, TooltipProvider } from '@/shared/ui'
import AssetsPage from '../assets/AssetsPage.vue'
import EquipmentPage from '../equipment/EquipmentPage.vue'
import McpConnectionPopover from '../mcp/components/McpConnectionPopover.vue'
import type { HostEvents } from '@/host/types'
import type { createSidebarRuntime } from './mountSidebar'
import NodesPage from '../nodes/NodesPage.vue'
import SettingsPage from '../settings/SettingsPage.vue'
import TaskBar from '../tasks/TaskBar.vue'
import SidebarLayout from './SidebarLayout.vue'

defineOptions({ name: 'AstroPhotoSidebar' })
const props = defineProps<{
  connection: ReturnType<typeof createSidebarRuntime>['connection']
  sync: ReturnType<typeof createSidebarRuntime>['sync']
  events?: HostEvents
}>()
const { connection, sync } = props
const { t } = useI18n()
const tabs = ['nodes', 'assets', 'devices'] as const
type TabId = typeof tabs[number]
const active = ref<TabId>('nodes')
const taskRefreshKey = ref(0)
const settingsPage = useTemplateRef('settingsPage')
const settingsPageName = ref<InstanceType<typeof SettingsPage>['$props']['settingsPageName'] | null>(null)
const assetsPage = useTemplateRef('assetsPage')
async function openImportedAsset(assetId: number) {
  const storageTarget = connection.availableStorageTarget('assets')
  if (!storageTarget) return
  if (settingsPageName.value) await back(true)
  if (settingsPageName.value) return
  await navigate('assets')
  await nextTick()
  if (active.value === 'assets' && connection.availableStorageTarget('assets')?.instanceId === storageTarget.instanceId)
    assetsPage.value?.[0]?.openImportedAsset(assetId)
}
const equipment = useTemplateRef('equipment')
const panels = useTemplateRef('panels')
let trigger: HTMLElement | null = null
let isSwitchingTab = false

async function navigate(destination: string) {
  if (destination === active.value || isSwitchingTab) return
  isSwitchingTab = true
  try {
    const focus = document.activeElement
    if (active.value === 'devices' && !await equipment.value?.[0]?.canLeave()) return
    if (destination === 'settings') {
      trigger = focus instanceof HTMLElement ? focus : null
      settingsPageName.value = destination
    } else if (tabs.some(tab => tab === destination)) {
      active.value = destination as TabId
    }
  } finally {
    isSwitchingTab = false
  }
}

async function back(shouldCloseSettings = false) {
  if (settingsPage.value && !await settingsPage.value.canLeave()) return
  if (!shouldCloseSettings && settingsPageName.value && settingsPageName.value !== 'settings') {
    returnToSettingsParent()
    return
  }
  settingsPageName.value = null
  await nextTick()
  trigger?.focus({ preventScroll: true })
}

function returnToSettingsParent() {
  settingsPageName.value = settingsPageName.value === 'library' ? 'storage' : 'settings'
}

function scrollToTop() {
  const equipmentPanel = panels.value?.find(el => el.id === 'tabpanel-devices')
  if (equipmentPanel) equipmentPanel.scrollTop = 0
}

async function openStorageSettings() {
  if (settingsPageName.value && !await settingsPage.value?.canLeave()) return
  if (!settingsPageName.value) await navigate('settings')
  if (settingsPageName.value) settingsPageName.value = 'storage'
}

function refreshAcceptedOperations() {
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
          :title="t('settings')" :aria-label="t('settings')" :aria-pressed="!!settingsPageName"
          @click="settingsPageName ? back(true) : navigate('settings')"
        />
      </template>
      <template #navigation>
        <TabList v-show="!settingsPageName" :model-value="active" class="ap-tabs" :aria-label="t('gallery')" @update:model-value="navigate">
          <Tab v-for="key in tabs" :key="key" :value="key">{{ t(key) }}</Tab>
        </TabList>
      </template>
      <div
        v-for="key in tabs"
        v-show="!settingsPageName && active === key"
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
          <NodesPage v-if="!settingsPageName && active === key && key === 'nodes'" />
          <AssetsPage ref="assetsPage" v-else-if="!settingsPageName && active === key && key === 'assets'" :owner="connection" :sync @operation-accepted="refreshAcceptedOperations" />
          <EquipmentPage v-else-if="!settingsPageName && active === key && key === 'devices'"
            ref="equipment" :owner="connection" :sync @scroll-to-top="scrollToTop"
          />
        </KeepAlive>
      </div>
      <SettingsPage v-if="settingsPageName" :key="settingsPageName" ref="settingsPage" :owner="connection" :settings-page-name="settingsPageName"
        @open-page="settingsPageName = $event" @cancel="returnToSettingsParent" @back="back()">
        <template #connection><McpConnectionPopover is-inline :owner="connection" :events="props.events" /></template>
      </SettingsPage>
      <template #footer><TaskBar @open-imported-asset="openImportedAsset" @open-storage="openStorageSettings" :owner="connection" :sync :refresh-key="taskRefreshKey" /></template>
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
