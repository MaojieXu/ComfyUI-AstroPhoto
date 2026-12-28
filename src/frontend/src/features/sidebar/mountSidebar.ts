import { notifyKey, type Notify } from '@/host/notifications'
import type { ApiClient } from '@/api/client'
import { createApp } from 'vue'
import { confirmKey, resourceOwnerKey, type ResolveResourceOwner, type Confirm, type HostEvents } from '@/host/types'
import { createFrontendI18n, normalizeLocale } from '@/i18n'
import { catalogKey, type catalogSource } from '@/host/nodeCatalog'
import Sidebar from './Sidebar.vue'
import { nodeBookmarks, nodeBookmarksKey } from '@/host/nodeBookmarks'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import type { Host } from '@/host/types'

const storageRoutes = ['/equipment', '/equipment-setups'].flatMap(base => [
  'GET ' + base, 'POST ' + base, 'GET ' + base + '/:id', 'PATCH ' + base + '/:id',
  'DELETE ' + base + '/:id', 'GET ' + base + '/:id/usage', 'GET ' + base + '/:id/deletion-impact',
])
storageRoutes.push(
  'POST /nodes/pick-source',
  'POST /settings/environment/open-folder',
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
  'POST /asset-imports/select',
  'POST /asset-imports/preview',
  'GET /asset-imports/preview/:preview_id',
  'DELETE /asset-imports/preview/:preview_id',
  'POST /asset-imports',
  'GET /asset-imports/:operation_id',
  'POST /asset-imports/:operation_id/resume',
  'POST /asset-imports/:operation_id/retry',
  'POST /asset-imports/:operation_id/cancel',
  'GET /cache',
  'POST /storage/operations/impact',
  'POST /storage/cache/clear',
  'POST /storage/migrations',
  'GET /storage/backups',
  'PATCH /storage/backups/settings',
  'POST /storage/backups',
  'DELETE /storage/backups/:id',
  'POST /storage/backups/:id/restore',
  'POST /storage/operations/:id/cancel',
  'POST /storage/operations/:id/reconcile',
  'POST /storage/locations/:id/detach',
  'DELETE /storage/locations/:id',
  'GET /storage/archives',
  'PATCH /storage/archives/settings',
  'POST /storage/archives',
  'GET /storage/locations',
  'POST /storage/locations/select',
  'POST /storage/locations',
  'PATCH /storage/locations/:id',
  'POST /storage/locations/:id/reconnect',
  'PATCH /storage/policies/assets',
  'PATCH /storage/policies/cache',
  'GET /storage/operations',
  'GET /storage/operations/:operation_id',
  'POST /storage/operations/lookup',
  'GET /assets/:id/files/:id/deletion-impact',
  'DELETE /assets/:id/files/:id',
  'GET /assets/:id/deletion-impact',
  'DELETE /assets/:id',
  'POST /assets/:id/files/:id/repairs',
)

export function createSidebarRuntime(apiClient: ApiClient, events?: HostEvents) {
  const connection = useRuntimeStatus(apiClient.transport, storageRoutes)
  const sync = useRuntimeSync(events, connection)
  sync.checkIdentity()
  return { connection, sync }
}

interface SidebarDependencies extends ReturnType<typeof createSidebarRuntime> {
  catalog: ReturnType<typeof catalogSource>
  hostSettingEvents: EventTarget
  getLocale: () => unknown
  confirm: Confirm
  resolveResourceOwner?: ResolveResourceOwner
  notify?: Notify
  setting?: Host['extensionManager']['setting']
  events?: HostEvents
  onUnmount?: () => void
}

export function mountSidebar(container: HTMLElement, dependencies: SidebarDependencies) {
  const { hostSettingEvents, getLocale, connection, sync, confirm, setting, events } = dependencies
  const i18n = createFrontendI18n(getLocale())
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  container.classList.add('astrophoto-host-container')
  container.append(root)
  const app = createApp(Sidebar, { connection, sync, events }).use(i18n)
    .provide(confirmKey, confirm)
    .provide(catalogKey, dependencies.catalog)
  if (dependencies.resolveResourceOwner) app.provide(resourceOwnerKey, dependencies.resolveResourceOwner)
  if (dependencies.notify) app.provide(notifyKey, dependencies.notify)
  if (setting) app.provide(nodeBookmarksKey, nodeBookmarks(setting, hostSettingEvents))
  app.mount(root)
  const update = (event: Event) => {
    const selectedLocale = (event as CustomEvent<{ value?: unknown }>).detail?.value
    i18n.global.locale.value = normalizeLocale(selectedLocale ?? getLocale())
  }
  hostSettingEvents.addEventListener('Comfy.Locale.change', update)
  // ExtensionSlot can replace the host container without calling destroy().
  // Watch only direct child changes along the mount path, never the canvas subtree.
  let isSidebarUnmounted = false
  const observer = new MutationObserver(mutations => {
    if (isSidebarUnmounted) return
    if (!root.isConnected || root.parentElement !== container) unmount()
    else if (mutations.some(mutation => Array.from(mutation.removedNodes).some(node => node.contains(root)))) observePath()
  })
  function observePath() {
    observer.disconnect()
    for (let el: HTMLElement | null = container; el; el = el.parentElement)
      observer.observe(el, { childList: true })
  }
  observePath()

  function unmount() {
    if (isSidebarUnmounted) return
    isSidebarUnmounted = true
    observer.disconnect()
    hostSettingEvents.removeEventListener('Comfy.Locale.change', update)
    app.unmount()
    root.remove()
    container.classList.remove('astrophoto-host-container')
    dependencies.onUnmount?.()
  }
  return unmount
}
