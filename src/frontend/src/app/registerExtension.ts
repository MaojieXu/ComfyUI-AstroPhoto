import NodeView from '@/features/nodeEditor/NodeView.vue'
import { mountNode } from '@/host/nodeWidgets'
import { isRecord } from '@/api/errors'
import { hostNotifications } from '@/host/notifications'
import { installBridge } from '@/host/workflow/bridge'
import { observeCanvases, observeTitleCommits } from '@/host/canvasCache'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import type { ApiClient } from '@/api/client'
import type { Host } from '@/host/types'
import { catalogSource, nodeCatalog } from '@/host/nodeCatalog'
import { sidebarLabel } from '@/i18n'
import { mountSidebar } from '@/features/sidebar/mountSidebar'

const id = 'astrophoto.sidebar'

export function registerExtension(host: Host, client: ApiClient) {
  const catalog = catalogSource(nodeCatalog(client.transport))
  let cache: ReturnType<typeof observeCanvases> | undefined
  const producers = new Map<string, number[]>()
  const ownedTypes = new Set<string>()
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    afterConfigureGraph() { cache?.schedule() },
    beforeRegisterNodeDef(_, data) {
      const marker = data.input?.optional?.astrophoto_preview?.[1]
      if (isRecord(marker) && Array.isArray(marker.astrophoto_ports))
        producers.set(data.name, marker.astrophoto_ports.filter(Number.isInteger))
    },
    nodeCreated(node) {
      const scope = node.widgets?.find(widget => widget.name === 'astrophoto_canvas_id')
      if (scope) {
        scope.hidden = true
        scope.serialize = false
        scope.serializeValue = async () => {
          if (!cache) throw new Error('Canvas cache unavailable')
          return cache.scope()
        }
      }
      mountNode(NodeView, host, node, async () => {
        if (!cache) throw new Error('Canvas cache unavailable')
        return cache.scope()
      }, producers)
      cache?.schedule()
    },
    beforeRegisterVueAppNodeDefs(defs) {
      catalog.publish(defs)
      ownedTypes.clear()
      for (const node of catalog.snapshot.value ?? []) ownedTypes.add(node.id)
      cache?.schedule()
    },
    setup() {
      const manager = host.extensionManager
      if (manager.getSidebarTabs().some(tab => tab.id === id)) return
      const runtime = useRuntimeStatus(client.transport, ['POST /cache/sync', 'POST /cache/close'])
      cache = observeCanvases(host, async body => {
        if (runtime.state.value.phase !== 'ready') await runtime.refresh()
        const target = runtime.availableStorageTarget('canvas_cache')
        if (!target) throw new Error('Canvas cache unavailable')
        const path = 'nodes' in body ? '/cache/sync' : '/cache/close'
        return runtime.client.json(path, { method: 'POST', target, body })
      }, ownedTypes)
      observeTitleCommits(document, cache.schedule)
      host.api.addEventListener('reconnected', () => {
        runtime.invalidate()
        cache?.reconnect()
      })
      // The extension outlives the sidebar, including reconnects while it is closed.
      host.api.addEventListener('reconnected', catalog.invalidate)
      installBridge(host.api, runtime, cache.schedule)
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
