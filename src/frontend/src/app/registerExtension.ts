import { hostNotifications } from '@/host/notifications'
import type { ApiClient } from '@/api/client'
import type { Host } from '@/host/types'
import { catalogSource, nodeCatalog } from '@/host/nodeCatalog'
import { sidebarLabel } from '@/i18n'
import { mountSidebar } from '@/features/sidebar/mountSidebar'

const id = 'astrophoto.sidebar'

export function registerExtension(host: Host, client: ApiClient) {
  const catalog = catalogSource(nodeCatalog(client.transport))
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    beforeRegisterVueAppNodeDefs(defs) {
      catalog.publish(defs)
    },
    setup() {
      const manager = host.extensionManager
      if (manager.getSidebarTabs().some(tab => tab.id === id)) return
      // The extension outlives the sidebar, including reconnects while it is closed.
      host.api.addEventListener('reconnected', catalog.invalidate)
      const getLocale = () => manager.setting.get('Comfy.Locale') || navigator.language
      const title = sidebarLabel(getLocale())
      let mounted: { container: HTMLElement; unmount: () => void } | undefined
      manager.registerSidebarTab({
        id,
        type: 'custom',
        title,
        tooltip: title,
        icon: 'pi pi-globe',
        render(container) {
          if (container === mounted?.container) return
          mounted?.unmount()
          const unmount = mountSidebar(container, {
            onUnmount: () => {
              if (mounted?.unmount === unmount) mounted = undefined
            },
            settings: host.ui.settings, getLocale, client,
            notify: hostNotifications(manager.toast),
            confirm: (title, message) => manager.dialog.confirm({
              key: 'astrophoto.confirm.' + crypto.randomUUID(), title, message, type: 'default',
            }),
            catalog,
            setting: manager.setting,
            events: host.api,
          })
          mounted = { container, unmount }
        },
        destroy() {
          mounted?.unmount()
          mounted = undefined
        },
      })
      // The tab remains visible when the panel is unmounted.
      host.ui.settings.addEventListener('Comfy.Locale.change', (event: Event) => {
        const tab = manager.getSidebarTabs().find(item => item.id === id)
        if (!tab) return
        const value = (event as CustomEvent<{ value?: unknown }>).detail?.value
        tab.title = sidebarLabel(value ?? getLocale())
        tab.tooltip = tab.title
      })
    },
  })
}
