import {
  loadSoftware, managedNodeTypes, parseSoftwareChanged, software, type SoftwareChanged,
} from '@/api/software'
import NodeView from '@/features/nodeEditor/NodeView.vue'
import NodeResourceControls from '@/features/nodeEditor/components/NodeResourceControls.vue'
import NodeSourcePicker from '@/features/assets/components/NodeSourcePicker.vue'
import NodeImportSettings from '@/features/assets/components/NodeImportSettings.vue'
import TaskDetailDialog from '@/features/tasks/components/TaskDetailDialog.vue'
import {
  mountNode, restoreViews, bindReceipts, invalidateLibraryViews, invalidateNodePreviews, displayNodePreview, type ResourceAccess,
} from '@/host/widgets/mount'
import { nodeDefinition } from '@/host/widgets/bindings'
import { createViewWidget, needsView, viewName, viewType } from '@/host/widgets/registration'
import type { Definition } from '@/contracts/nodeEditor'
import type { ReadImage } from '@/host/nodeRender'
import { hostNotifications } from '@/host/notifications'
import { installBridge } from '@/host/workflow/bridge'
import { nodePreviewBridge } from '@/host/workflow/preview'
import { observeCanvases, observeTitleCommits } from '@/host/canvasCache'
import { useRuntimeStatus } from '@/runtime/composables/useRuntimeStatus'
import { useRuntimeSync } from '@/runtime/composables/useRuntimeSync'
import { isRecord } from '@/api/errors'
import { ref, shallowRef, watch } from 'vue'
import type { ApiClient } from '@/api/client'
import type { Host } from '@/host/types'
import { catalogSource, nodeCatalog } from '@/host/nodeCatalog'
import { sidebarLabel } from '@/i18n'
import { mountSidebar } from '@/features/sidebar/mountSidebar'

const id = 'astrophoto.sidebar'

export function registerExtension(host: Host, client: ApiClient) {
  const catalog = catalogSource(nodeCatalog(client.transport))
  let cache: ReturnType<typeof observeCanvases> | undefined
  let restoreReceipts: (() => void) | undefined
  const producers = new Map<string, Definition>()
  let read: ReadImage | undefined
  const resources = shallowRef<ResourceAccess>()
  const automatic = ref(false)
  const ownedTypes = new Set<string>()
  host.registerExtension({
    name: 'AstroPhoto.Sidebar',
    getCustomWidgets: () => ({ [viewType]: createViewWidget }),
    afterConfigureGraph() { cache?.schedule(); restoreViews(host, restoreReceipts) },
    beforeRegisterNodeDef(_, data) {
      const definition = nodeDefinition(data.input)
      if (definition) producers.set(data.name, definition)
      if (definition && needsView(definition)) {
        data.input.required[viewName] = [viewType, { socketless: true }]
      }
      if (definition?.managedSoftware) managedNodeTypes.add(data.name)
    },
    nodeCreated(node) {
      mountNode(NodeView, host, node, async () => {
        if (!cache) throw new Error('Canvas cache unavailable')
        return cache.scope()
      }, producers, (...args) => {
        if (!read) throw new Error('Renderer unavailable')
        return read(...args)
      }, () => resources.value, automatic)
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
      const runtime = useRuntimeStatus(client.transport, [
        'POST /cache/sync', 'POST /cache/close', 'POST /nodes/render', 'POST /nodes/members', 'POST /nodes/pick-source',
        'GET /assets', 'GET /assets/:id', 'GET /asset-imports/:id', 'GET /equipment', 'GET /equipment-setups',
      ])
      const sync = useRuntimeSync(host.api, runtime)
      watch(() => runtime.state.value.snapshot?.preview, (preview, previous) => {
        if (!preview) return
        automatic.value = preview.node_auto_preview
        if (previous && preview.preview_compute_factor !== previous.preview_compute_factor)
          invalidateNodePreviews(host)
      })
      sync.checkIdentity()
      watch(() => sync.changeCount('library'), () => invalidateLibraryViews(host))
      resources.value = {
        component: NodeResourceControls,
        props: { owner: runtime, sync, sourcePicker: NodeSourcePicker, importSettings: NodeImportSettings, taskDetail: TaskDetailDialog },
        async names(ref, signal) {
          if (runtime.state.value.phase !== 'ready') await runtime.refresh()
          const target = runtime.availableStorageTarget('canvas_cache')
          if (!target) throw new Error('Canvas cache unavailable')
          const result = await runtime.client.json('/nodes/members', { target, signal, method: 'POST', body: ref })
          if (!isRecord(result) || !Array.isArray(result.names) || !result.names.every(name => typeof name === 'string'))
            throw new TypeError('Invalid member list')
          return result.names
        },
      }
      read = async (source, baseline, mode, linked, signal) => {
        if (runtime.state.value.phase !== 'ready') await runtime.refresh()
        const target = runtime.availableStorageTarget('canvas_cache')
        if (!target) throw new Error('Canvas cache unavailable')
        return runtime.client.binary('/nodes/render', {
          target, signal, body: { source, baseline, mode, linked }, timeoutMs: null, cache: 'no-store',
        })
      }
      cache = observeCanvases(host, async body => {
        if (runtime.state.value.phase !== 'ready') await runtime.refresh()
        const target = runtime.availableStorageTarget('canvas_cache')
        if (!target) throw new Error('Canvas cache unavailable')
        const path = 'nodes' in body ? '/cache/sync' : '/cache/close'
        return runtime.client.json(path, { method: 'POST', target, body })
      }, ownedTypes)
      restoreReceipts = bindReceipts(host, id => cache?.owner(id))
      observeTitleCommits(document, cache.schedule)
      host.api.addEventListener('reconnected', () => {
        software.value = undefined
        runtime.invalidate()
        cache?.reconnect()
      })
      // The extension outlives the sidebar, including reconnects while it is closed.
      host.api.addEventListener('reconnected', catalog.invalidate)
      const refreshSoftware = () => loadSoftware(runtime).then(() => undefined)
        .catch(error => console.warn('AstroPhoto software', error))
      host.api.addCustomEventListener('astrophoto.software', ({ detail }: CustomEvent<unknown>) => {
        let change: SoftwareChanged
        try {
          change = parseSoftwareChanged(detail)
        } catch {
          return
        }
        if (runtime.state.value.snapshot?.runtime_id !== change.runtimeId) return
        if (change.programChanged) invalidateNodePreviews(host)
        void refreshSoftware()
      })
      installBridge(host.api, runtime, cache.schedule, refreshSoftware, nodePreviewBridge(host, producers, cache.scope, id => {
        const node = host.rootGraphOrUndefined?.getNodeById(id as LGraphNode['id'])
        if (node) displayNodePreview(node)
      }))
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
            previewChanged: runtime.applyPreview,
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
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
