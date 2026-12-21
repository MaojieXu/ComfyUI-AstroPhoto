import { available } from '@/api/software'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { createApp, h, ref, watch, type Component } from 'vue'
import { resourceControls, type Control, type Definition, type Field, type ViewProps } from '@/contracts/nodeEditor'
import { createFrontendI18n } from '@/i18n'
import type { Host } from './types'
import { previewSession, remember, forgetResult, forgetResults, inputMembers } from './nodePreviewSession'
import { readReceipt, readImportTask, type ReadImage, type Reference, type Receipt } from './nodeRender'
import { writeParameter } from './nodeParameters'
import { bindNodeWidgets } from './nodeBindings'
import labels from '../../../../locales/zh/nodeDefs.json'

const setting = 'AstroPhoto.Node.AutoPreview'
const automatic = ref(false)
type Mount = {
  element: HTMLElement
  update(upstream: boolean): void
  display(): void
  sync(): void
  task?(id: number): void
}
const mounted = new WeakMap<LGraphNode, Mount>()
const owned = new WeakSet<Element>()
const translations: Record<string, { inputs?: Record<string, { name?: string }>; outputs?: Record<string, { name?: string }> }> = labels

export function displayNodePreview(node: LGraphNode) {
  mounted.get(node)?.display()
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
      view.sync()
      const el = view.element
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
      if (typeof result === 'number') view.task?.(result)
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

function geometry(field: Control) {
  return field.kind === 'rect' || field.kind === 'points'
}

export type ResourceAccess = {
  component: Component
  props: Record<string, unknown>
  names(ref: Reference, signal: AbortSignal): Promise<string[]>
}

export function mountNode(NodeView: Component, host: Host, node: LGraphNode, scope: () => Promise<number>,
  definitions: Map<string, Definition>, read: ReadImage, resources?: () => ResourceAccess | undefined) {
  if (mounted.has(node)) return
  const binding = bindNodeWidgets(node, definitions, scope)
  if (!binding) return
  const { type, definition, controls } = binding
  if (!definition.viewers.length && !definition.controls.some(control => resourceControls.includes(control.kind))) return
  const element = document.createElement('div')
  element.className = 'astrophoto-ui ap-declared-node'
  owned.add(element)
  let height = 44
  const view = node.addDOMWidget('astrophoto_view', 'astrophoto-view', element, {
    serialize: false, hideOnZoom: false, getMinHeight: () => height, getMaxHeight: () => height,
  })
  view.serialize = false
  const locale = () => String(host.extensionManager.setting.get('Comfy.Locale') || navigator.language).startsWith('zh')
  const zh = ref(locale())
  const i18n = createFrontendI18n(zh.value ? 'zh' : 'en')
  const revision = ref(0)
  const upstream = ref<string>()
  const importTask = ref<number>()
  automatic.value = localStorage.getItem(setting) === 'true'
  const disabled = () => !available(type)
  const subgraph = ref(node.graph?.isRootGraph === false)
  const fields = ref<Field[]>([])
  const locked = () => !!window.app?.canvas?.state.readOnly || !!window.app?.canvas?.selectOnly
  function apply(id?: string, value?: unknown) {
    const graph = node.graph
    if (!graph || disabled() || locked()) return
    let started = false
    try {
      for (const { field, widget } of controls) {
        if ((id && id !== field.id) || widget.disabled) continue
        if (!id && resourceControls.includes(field.kind)) continue
        const next = id ? value : field.default
        const serialized = geometry(field) ? JSON.stringify(next) : next
        if (serialized === undefined || Object.is(widget.value, serialized)) continue
        if (!started) { graph.beforeChange(node); started = true }
        writeParameter(node, widget, serialized as typeof widget.value)
      }
    } finally {
      if (started) { graph.afterChange(node); graph.change() }
    }
  }
  const actions = {
    write: apply, reset: () => apply(),
    auto(value: boolean) { automatic.value = value; localStorage.setItem(setting, String(value)) },
  }
  const sessions = definition.viewers.map(viewer => previewSession({
    node, host, definitions, scope, read, zh, automatic, actions, disabled: () => disabled() || subgraph.value,
  }, viewer))
  function sync() {
    const names = zh.value ? translations[type] : undefined
    fields.value = controls.map(({ field, widget }) => {
      let value: unknown = widget.value
      if (geometry(field) && typeof value === 'string') {
        try { value = JSON.parse(value) } catch { value = null }
      }
      return { ...field, value, disabled: !!widget.disabled || locked() || disabled(),
        label: names?.inputs?.[field.id]?.name ?? widget.label ?? widget.name }
    })
    if (definition.importSink) upstream.value = node.graph ? node.getInputNode(0)?.title : undefined
    sessions.forEach(({ state }, i) => {
      state.sources = definition.viewers[i].sources.map(source => {
        const input = source.direction === 'input'
        const port = input ? node.inputs.find(item => item.name === source.port) : node.outputs[source.slot]
        const translated = input ? names?.inputs?.[source.port] : names?.outputs?.[String(source.slot)]
        return { ...source, label: translated?.name || port?.label || port?.localized_name || port?.name || source.port }
      })
    })
  }
  function language() {
    zh.value = locale()
    i18n.global.locale.value = zh.value ? 'zh' : 'en'
    sync()
  }
  function stop() { for (const session of sessions) session.close() }
  mounted.set(node, { element, sync, task: definition.importSink ? id => { importTask.value = id } : undefined,
    update(upstream) { sync(); if (upstream) revision.value++; sessions.forEach(s => s.changed(upstream)) },
    display() { sessions.forEach(s => void s.display()) },
  })
  const unwatch = watch(disabled, value => {
    if (value) stop()
    sync()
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
    sync()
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
      resource && resourceFields.length ? h(resource.component, {
        fields: resourceFields, revision: revision.value, task: importTask.value, upstream: upstream.value,
        ...resource.props, write: actions.write,
        members: (port: string, signal: AbortSignal) => inputMembers({ node, host, scope, definitions }, port, resource.names, signal),
      }) : undefined,
      ...sessions.map(({ state, actions }, i) => h(NodeView, {
        title: node.title, viewerId: definition.viewers[i].id, zh: zh.value, automatic: automatic.value,
        disabled: disabled(), subgraph: subgraph.value, state, actions, fields: fields.value,
      } satisfies ViewProps)),
    ])
  }).use(i18n)
  root.mount(element)
  const observer = new ResizeObserver(([entry]) => {
    const next = Math.ceil(entry.contentRect.height) + 8
    if (next > 8 && next !== height && node.graph) {
      height = next
      node.setSize([node.size[0], node.computeSize()[1]])
    }
  })
  observer.observe(element.firstElementChild ?? element)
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
