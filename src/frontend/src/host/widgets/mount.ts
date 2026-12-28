import { available } from '@/api/software'
import { hostNotifications } from '../notifications'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { createApp, h, ref, watch, type Component, type Ref } from 'vue'
import { isFieldVisible, resourceControls, type Definition, type Field, type NodeViewProps } from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import type { Host } from '../types'
import { previewSession, remember, forgetResult, forgetResults, inputMembers } from '../nodePreviewSession'
import { readReceipt, readImportTask, type ReadImage, type Reference, type Receipt } from '../nodeRender'
import { parameterActions, parameterValue } from './parameters'
import { bindNodeWidgets } from './bindings'
import { takeContainer } from './registration'
import { sourceCapacityByNode, sourcePreparationByNode } from '../sourcePreparation'
import labels from '../../../../../locales/zh/nodeDefs.json'

type Mount = {
  viewElement: HTMLElement
  update(upstream: boolean): void
  display(): void
  invalidate(): void
  refreshFields(): void
  showImportTask?(id: number): void
}
const mounted = new WeakMap<LGraphNode, Mount>()
const owned = new WeakSet<Element>()
const translations: Record<string, { inputs?: Record<string, { name?: string }>; outputs?: Record<string, { name?: string }> }> = labels

export function displayNodePreview(node: LGraphNode) {
  mounted.get(node)?.display()
}

export function invalidateNodePreviews(host: Host) {
  forgetResults()
  for (const node of host.rootGraphOrUndefined?.nodes ?? []) mounted.get(node)?.invalidate()
}

function notify(node: LGraphNode, upstream = false, seen = new Set<LGraphNode>(), invalidate = false) {
  if (seen.has(node)) return
  seen.add(node)
  if (invalidate) forgetResult(node)
  mounted.get(node)?.update(upstream)
  for (let i = 0; i < node.outputs.length; i++) {
    for (const child of node.getOutputNodes(i) ?? []) if (mounted.has(child) || child.isVirtualNode) notify(child, true, seen, invalidate)
  }
}

// Nodes 2.0 may retain the previous container when undo replaces a node with the same ID.
export function restoreViews(host: Host, restored?: () => void) {
  requestAnimationFrame(() => {
    const graph = host.rootGraphOrUndefined
    if (!graph) return
    const containers = new Map<string, HTMLElement>()
    for (const element of document.querySelectorAll<HTMLElement>('[data-astrophoto-view]')) {
      if (owned.has(element)) containers.set(element.dataset.astrophotoView!, element)
    }
    for (const node of graph.nodes) {
      const view = mounted.get(node)
      if (!view) continue
      view.refreshFields()
      const el = view.viewElement
      const old = el.dataset.astrophotoView && containers.get(el.dataset.astrophotoView)
      if (!el.isConnected && old && old.isConnected) {
        el.classList.add(...old.classList)
        old.replaceWith(el)
      }
    }
    restored?.()
  })
}

type Workflow = Host['extensionManager']['workflow']['openWorkflows'][number]

export function bindReceipts(host: Host, owner: (canvas: number) => Workflow | undefined) {
  let pending = new WeakMap<Workflow, Map<string, Receipt | number>>()
  host.api.addEventListener('executed', ({ detail }) => {
    const operation = readImportTask(detail.output)
    const receipt = operation ?? readReceipt(detail.output)
    if (receipt && 'kind' in receipt && owner(receipt.canvas_id) && receipt.warnings?.length)
      hostNotifications(host.extensionManager.toast)('warning', receipt.warnings.join('\n'))
    if (!receipt || ('kind' in receipt && (receipt.kind !== 'output' || receipt.trial))) return
    const workflow = owner(receipt.canvas_id)
    if (!workflow) return
    let items = pending.get(workflow)
    if (!items) pending.set(workflow, items = new Map())
    items.set(receipt.node_id, 'kind' in receipt ? receipt : receipt.id)
  })
  function flush() {
    const workflow = host.extensionManager.workflow.activeWorkflow
    const graph = host.rootGraphOrUndefined
    if (!workflow || !graph || host.configuringGraph) return
    const items = pending.get(workflow)
    if (!items) return
    pending.delete(workflow)
    const updated = []
    for (const [id, result] of items) {
      const node = graph.getNodeById(id as LGraphNode['id'])
      const view = node && mounted.get(node)
      if (!node || !view) continue
      if (typeof result === 'number') view.showImportTask?.(result)
      else if (node.type === result.type) {
        remember(node, result)
        updated.push(view)
      }
    }
    for (const view of updated) view.display()
  }
  host.api.addEventListener('execution_success', flush)
  host.api.addEventListener('execution_error', flush)
  host.api.addEventListener('execution_interrupted', flush)
  host.api.addEventListener('reconnecting', () => {
    pending = new WeakMap()
    forgetResults()
  })
  return flush
}

export function invalidateLibraryViews(host: Host) {
  const seen = new Set<LGraphNode>()
  for (const node of host.rootGraphOrUndefined?.nodes ?? []) {
    if (mounted.has(node) && node.widgets?.some(widget => widget.name === 'source' && String(widget.value).startsWith('asset:')))
      notify(node, true, seen, true)
  }
}

export type ResourceAccess = {
  controlsComponent: Component
  controlProps: Record<string, unknown>
  readResourceWaitStatus?(ownerKey: string, signal: AbortSignal): Promise<import('@/contracts/previewResources').ResourceWaitStatus | undefined>
  listMemberNames(ref: Reference, signal: AbortSignal): Promise<string[]>
}

export function mountNode(NodeView: Component, host: Host, node: LGraphNode, scope: () => Promise<number>,
  definitions: Map<string, Definition>, read: ReadImage, resources?: () => ResourceAccess | undefined, automatic: Ref<boolean> = ref(false)) {
  if (mounted.has(node)) return
  const binding = bindNodeWidgets(node, definitions, scope)
  if (!binding) return
  const { type, definition, controls } = binding
  const container = takeContainer(node)
  if (!container) return
  const { element, widget: view } = container
  owned.add(element)
  const isChineseLocale = () => String(host.extensionManager.setting.get('Comfy.Locale') || navigator.language).startsWith('zh')
  const zh = ref(isChineseLocale())
  const i18n = createFrontendI18n(zh.value ? 'zh' : 'en')
  const revision = ref(0)
  const upstream = ref<string>()
  const importTask = ref<number>()
  const isNodeDisabled = () => !available(type)
  const subgraph = ref(node.graph?.isRootGraph === false)
  const fields = ref<Field[]>([])
  const advancedOpen = ref(node.showAdvanced === true)
  const isCanvasLocked = () => !!window.app?.canvas?.state.readOnly || !!window.app?.canvas?.selectOnly
  const actions = parameterActions(node, controls, () => isNodeDisabled() || isCanvasLocked())
  const sessions = definition.viewers.map(viewer => previewSession({
    node, host, definitions, scope, read, zh, automatic, actions, disabled: () => isNodeDisabled() || subgraph.value,
    readResourceWaitStatus: resources?.()?.readResourceWaitStatus,
  }, viewer))
  function refreshFields() {
    const names = zh.value ? translations[type] : undefined
    const sourceLink = definition.importSink && node.graph ? node.getInputLink(0) : undefined
    const sourceType = sourceLink && node.getInputNode(0)?.outputs[sourceLink.origin_slot]?.type
    const isSequence = sourceType === 'FOLDER_PATH' || sourceType === 'ASTROPHOTO_SEQUENCE'
    const nextFields = controls.map(({ field: controlField, widget }) => {
      const controlValue = parameterValue(controlField, widget.value)
      return { ...controlField, kind: isSequence && controlField.kind === 'image-catalog' ? 'folder-catalog' as const : controlField.kind,
        value: controlValue, disabled: !!widget.disabled || isCanvasLocked() || isNodeDisabled(),
        label: names?.inputs?.[controlField.id]?.name ?? widget.label ?? widget.name }
    })
    fields.value = nextFields
    advancedOpen.value = node.showAdvanced === true
    let layoutChanged = false
    for (const { field: controlField, widget, hidden } of controls) {
      if (!controlField.visibleWhen) continue
      const nextHidden = hidden || !isFieldVisible(controlField, nextFields)
      if (widget.hidden === nextHidden) continue
      widget.hidden = nextHidden
      layoutChanged = true
    }
    if (layoutChanged && node.graph) {
      node.setSize([node.size[0], node.computeSize()[1]])
      node.setDirtyCanvas(true, true)
    }
    if (definition.importSink) upstream.value = node.graph ? node.getInputNode(0)?.title : undefined
    sessions.forEach(({ state: viewerState }, i) => {
      viewerState.sources = definition.viewers[i].sources.map(viewerSource => {
        const isInputPort = viewerSource.direction === 'input'
        const port = isInputPort ? node.inputs.find(inputPort => inputPort.name === viewerSource.port) : node.outputs[viewerSource.slot]
        const translated = isInputPort ? names?.inputs?.[viewerSource.port] : names?.outputs?.[String(viewerSource.slot)]
        return { ...viewerSource, sequence: definition.importSink && isInputPort ? isSequence : viewerSource.sequence,
          label: translated?.name || port?.label || port?.localized_name || port?.name || viewerSource.port }
      })
    })
  }
  function toggleAdvanced() {
    if (!node.graph || !controls.some(({ field }) => field.advanced)) return
    node.toggleAdvanced()
    advancedOpen.value = node.showAdvanced === true
    node.setSize([node.size[0], node.computeSize()[1]])
    node.setDirtyCanvas(true, true)
  }
  function language() {
    zh.value = isChineseLocale()
    i18n.global.locale.value = zh.value ? 'zh' : 'en'
    refreshFields()
  }
  function stop() { for (const session of sessions) session.close() }
  mounted.set(node, { viewElement: element, refreshFields, showImportTask: definition.importSink ? id => { importTask.value = id } : undefined,
    update(upstream) { refreshFields(); if (upstream) revision.value++; sessions.forEach(s => s.changed(upstream)) },
    display() { sessions.forEach(s => void s.display()) },
    invalidate() { sessions.forEach(s => s.invalidate()) },
  })
  const unwatch = watch(isNodeDisabled, value => {
    if (value) stop()
    refreshFields()
  })
  host.ui.settings.addEventListener('Comfy.Locale.change', language)
  host.api.addEventListener('reconnecting', stop)
  const restore = controls.map(({ widget }) => {
    const callback = widget.callback
    widget.callback = function (...args) {
      callback?.apply(this, args)
      notify(node)
    }
    return () => { widget.callback = callback }
  })
  const connection = node.onConnectionsChange
  node.onConnectionsChange = function (...args) {
    connection?.apply(this, args)
    if (args[0] === 1) notify(this, true)
  }
  function attach(graph = node.graph) {
    subgraph.value = graph?.isRootGraph === false
    element.dataset.astrophotoView = JSON.stringify([graph?.id, node.id])
    refreshFields()
  }
  const added = node.onAdded
  node.onAdded = function (graph) {
    added?.call(this, graph)
    attach(graph)
  }
  attach()
  const root = createApp(() => {
    const resource = resources?.()
    const resourceFields = fields.value.filter(field => resourceControls.includes(field.kind))
    return h('div', [
      resource && resourceFields.length ? h(resource.controlsComponent, {
        fields: resourceFields, revision: revision.value, task: importTask.value, upstream: upstream.value,
        sourcePreparation: sourcePreparationByNode.get(node),
        sourceCapacity: sourceCapacityByNode.get(node),
        ...resource.controlProps, write: actions.write,
        loadResourceMembers: (inputPort: string, signal: AbortSignal) => inputMembers({ node, host, scope, definitions }, inputPort, resource.listMemberNames, signal),
      }) : undefined,
      ...sessions.map(({ state, actions }, i) => h(NodeView, {
        title: node.title, viewerId: definition.viewers[i].id, zh: zh.value,
        disabled: isNodeDisabled(), subgraph: subgraph.value, state, actions, fields: fields.value,
        advancedOpen: advancedOpen.value, toggleAdvanced,
      } satisfies NodeViewProps)),
    ])
  }).use(i18n)
  root.mount(element)
  const observer = container.observe(() => sessions.some(({ state }) =>
    state.expanded && (state.busy || (automatic.value && state.stale && !state.status)),
  ))
  const remove = view.onRemove
  view.onRemove = () => {
    stop()
    observer.disconnect()
    unwatch()
    mounted.delete(node)
    host.api.removeEventListener('reconnecting', stop)
    host.ui.settings.removeEventListener('Comfy.Locale.change', language)
    root.unmount()
    restore.forEach(dispose => dispose())
    node.onAdded = added
    node.onConnectionsChange = connection
    remove?.call(view)
  }
  node.setSize([Math.max(280, node.size[0]), node.computeSize()[1]])
}
