import type { Host } from '@/host/types'
import { sidebarLabel } from '@/i18n'
import { mountSidebar } from '@/features/sidebar/mountSidebar'

const id = 'astrophoto.sidebar'

export function registerExtension(host: Host) {
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    setup() {
      const manager = host.extensionManager
      if (manager.getSidebarTabs().some(tab => tab.id === id)) return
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
          mounted = { container, unmount: mountSidebar(container, host.ui.settings, getLocale) }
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
