import { notifyKey, type Notify } from '@/host/notifications'
import type { ApiClient } from '@/api/client'
import { createApp } from 'vue'
import { confirmKey, type Confirm, type HostEvents } from '@/host/types'
import { createFrontendI18n, normalizeLocale } from '@/i18n'
import { catalogKey, type catalogSource } from '@/host/nodeCatalog'
import Sidebar from './Sidebar.vue'
import { nodeBookmarks, nodeBookmarksKey } from '@/host/nodeBookmarks'
import type { PreviewPreferences } from '@/runtime/services/runtimeStatus'
import type { Host } from '@/host/types'

interface SidebarDependencies {
  catalog: ReturnType<typeof catalogSource>
  settings: EventTarget
  getLocale: () => unknown
  client: ApiClient
  confirm: Confirm
  notify?: Notify
  setting?: Host['extensionManager']['setting']
  events?: HostEvents
  previewChanged?: (value: PreviewPreferences) => void
  onUnmount?: () => void
}

export function mountSidebar(container: HTMLElement, dependencies: SidebarDependencies) {
  const { settings, getLocale, client, confirm, setting, events } = dependencies
  const i18n = createFrontendI18n(getLocale())
  const root = document.createElement('div')
  root.className = 'astrophoto-ui'
  container.classList.add('astrophoto-host-container')
  container.append(root)
  const app = createApp(Sidebar, { client, events, previewChanged: dependencies.previewChanged }).use(i18n)
    .provide(confirmKey, confirm)
    .provide(catalogKey, dependencies.catalog)
  if (dependencies.notify) app.provide(notifyKey, dependencies.notify)
  if (setting) app.provide(nodeBookmarksKey, nodeBookmarks(setting, settings))
  app.mount(root)
  const update = (event: Event) => {
    const value = (event as CustomEvent<{ value?: unknown }>).detail?.value
    i18n.global.locale.value = normalizeLocale(value ?? getLocale())
  }
  settings.addEventListener('Comfy.Locale.change', update)
  // ExtensionSlot can replace the host container without calling destroy().
  // Watch only direct child changes along the mount path, never the canvas subtree.
  let released = false
  const observer = new MutationObserver(records => {
    if (released) return
    if (!root.isConnected || root.parentElement !== container) unmount()
    else if (records.some(record => Array.from(record.removedNodes).some(node => node.contains(root)))) observePath()
  })
  function observePath() {
    observer.disconnect()
    for (let el: HTMLElement | null = container; el; el = el.parentElement)
      observer.observe(el, { childList: true })
  }
  observePath()

  function unmount() {
    if (released) return
    released = true
    observer.disconnect()
    settings.removeEventListener('Comfy.Locale.change', update)
    app.unmount()
    root.remove()
    container.classList.remove('astrophoto-host-container')
    dependencies.onUnmount?.()
  }
  return unmount
}
