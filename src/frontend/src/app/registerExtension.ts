import {
  loadSoftware, managedNodeTypes, parseSoftwareChanged, software, type SoftwareChanged,
} from '@/api/software'
import { parseResourceStatus, readResourceSnapshot } from '@/api/resources'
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
import { registerFrameCatalog } from '@/host/workflow/graph'
import { installBridge } from '@/host/workflow/bridge'
import { nodePreviewBridge } from '@/host/workflow/preview'
import { observeCanvases, observeTitleCommits } from '@/host/canvasCache'
import { isRecord } from '@/api/errors'
import { ref, shallowRef, watch } from 'vue'
import type { ApiClient } from '@/api/client'
import type { Host } from '@/host/types'
import { catalogSource, nodeCatalog } from '@/host/nodeCatalog'
import { sidebarLabel } from '@/i18n'
import { createSidebarRuntime, mountSidebar } from '@/features/sidebar/mountSidebar'

const id = 'astrophoto.sidebar'

export function registerExtension(host: Host, apiClient: ApiClient) {
  const catalog = catalogSource(nodeCatalog(apiClient.transport))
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
      registerFrameCatalog(data.name, data.input.optional?.astrophoto_preview, definition)
      if (definition) producers.set(data.name, definition)
      if (definition && needsView(definition)) {
        data.input.required[viewName] = [viewType, { socketless: true }]
      }
      if (definition?.managedSoftware) managedNodeTypes.add(data.name)
    },
    nodeCreated(node) {
      mountNode(NodeView, host, node, async () => {
        if (!cache) throw new Error('Canvas cache unavailable')
        return cache.getScope()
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
      const { connection, sync } = createSidebarRuntime(apiClient, host.api)
      const runtime = {
        ...connection,
        client: connection.createScopedClient([
          'POST /cache/sync', 'POST /cache/close', 'POST /nodes/render', 'POST /nodes/members',
          'GET /assets', 'GET /assets/:id', 'GET /asset-imports/:id', 'GET /equipment', 'GET /equipment-setups',
        ]),
      }
      watch(() => runtime.state.value.snapshot?.preview, (preview) => {
        if (!preview) return
        automatic.value = preview.node_auto_preview
      })
      watch(() => sync.changeCount('library'), () => invalidateLibraryViews(host))
      resources.value = {
        controlsComponent: NodeResourceControls,
        controlProps: { owner: runtime, sync, sourcePicker: NodeSourcePicker, importSettings: NodeImportSettings, taskDetail: TaskDetailDialog },
        async readResourceWaitStatus(ownerKey, signal) {
          const runtimeTarget = runtime.runtimeTarget()
          const resourceUsage = await readResourceSnapshot(runtimeTarget, signal, () => runtime.client.json('/resources/status', {
            target: runtimeTarget, cache: 'no-store', parse: parseResourceStatus,
          }))
          return resourceUsage.waitingTasks.find(waitEntry => waitEntry.ownerKey === ownerKey)
        },
        async listMemberNames(ref, signal) {
          if (runtime.state.value.phase !== 'ready') await runtime.refresh()
          const cacheTarget = runtime.availableStorageTarget('canvas_cache')
          if (!cacheTarget) throw new Error('Canvas cache unavailable')
          const memberResponse = await runtime.client.json('/nodes/members', { target: cacheTarget, signal, method: 'POST', body: ref })
          if (!isRecord(memberResponse) || !Array.isArray(memberResponse.names) || !memberResponse.names.every(name => typeof name === 'string'))
            throw new TypeError('Invalid member list')
          return memberResponse.names
        },
      }
      read = async (source, baseline, mode, linked, signal, viewport, level) => {
        if (runtime.state.value.phase !== 'ready') await runtime.refresh()
        const target = runtime.availableStorageTarget('canvas_cache')
        if (!target) throw new Error('Canvas cache unavailable')
        return runtime.client.binary('/nodes/render', {
          target, signal, body: { source, baseline, mode, linked, viewport, level }, timeoutMs: null, cache: 'no-store',
        })
      }
      cache = observeCanvases(host, async body => {
        if (runtime.state.value.phase !== 'ready') await runtime.refresh()
        const target = runtime.availableStorageTarget('canvas_cache')
        if (!target) throw new Error('Canvas cache unavailable')
        const path = 'nodes' in body ? '/cache/sync' : '/cache/close'
        return runtime.client.json(path, { method: 'POST', target, body,
          ...('nodes' in body && body.nodes?.some(node => node.asset_locator) ? { timeoutMs: null } : {}),
        })
      }, ownedTypes)
      restoreReceipts = bindReceipts(host, id => cache?.findOwner(id))
      observeTitleCommits(document, cache.schedule)
      watch(sync.connectionEvent, event => {
        if (event === 'disconnected') {
          software.value = undefined
          cache?.disconnect()
        } else {
          catalog.invalidate()
          cache?.reconnect()
        }
      }, { flush: 'sync' })
      const softwareOwner = { softwareClient: runtime.client, getRuntimeTarget: runtime.runtimeTarget }
      const refreshSoftware = () => loadSoftware(softwareOwner).then(() => undefined)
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
      installBridge(host.api, {
        workflowClient: runtime.client, getRuntimeTarget: runtime.runtimeTarget,
      }, cache.schedule, async () => {
        if (runtime.state.value.phase !== 'ready') await runtime.refresh()
        await refreshSoftware()
      }, nodePreviewBridge(host, producers, cache.getScope, id => {
        const node = host.rootGraphOrUndefined?.getNodeById(id as LGraphNode['id'])
        if (node) displayNodePreview(node)
      }, resources.value.listMemberNames))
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
            hostSettingEvents: host.ui.settings, getLocale, connection, sync,
            resolveResourceOwner: (canvasId, nodeId) => cache?.resolveResourceOwner(canvasId, nodeId),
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
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
