import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { createApp, h, ref } from 'vue'
import type { Component } from 'vue'
import type { Host } from './types'
import { runTrial, trialPrompt } from './nodeTrial'
import { writeParameter } from './nodeParameters'

const setting = 'AstroPhoto.Node.AutoPreview'
const automatic = ref(false)
const mounted = new WeakMap<LGraphNode, () => void>()

function notify(node: LGraphNode, seen = new Set<LGraphNode>()) {
  if (seen.has(node)) return
  seen.add(node)
  mounted.get(node)?.()
  for (let i = 0; i < node.outputs.length; i++) {
    for (const child of node.getOutputNodes(i) ?? []) if (mounted.has(child) || child.isVirtualNode) notify(child, seen)
  }
}

export function mountNode(NodeView: Component, host: Host, node: LGraphNode, scope: () => Promise<number>, producers: Map<string, number[]>) {
  const marker = node.widgets?.find(w => w.name === 'astrophoto_preview')
  if (!marker || mounted.has(node)) return
  marker.hidden = true
  marker.serialize = false
  marker.serializeValue = () => false
  const ports = producers.get(node.type) ?? node.outputs.map((_, i) => i)
  const fields = node.widgets?.filter(w => w.serialize !== false) ?? []
  const defaults = fields.map(w => w.value)
  const element = document.createElement('div')
  const view = node.addDOMWidget('astrophoto_view', 'astrophoto-view', element, {
    serialize: false, hideOnZoom: false, getMinHeight: () => 225, getMaxHeight: () => 225,
  })
  view.serialize = false
  const locale = () => String(host.extensionManager.setting.get('Comfy.Locale') || navigator.language).startsWith('zh')
  const zh = ref(locale())
  const language = () => { zh.value = locale() }
  host.ui.settings.addEventListener('Comfy.Locale.change', language)
  automatic.value = localStorage.getItem(setting) === 'true'
  const subgraph = ref(node.graph?.isRootGraph === false)
  const added = node.onAdded
  node.onAdded = function (graph) {
    added?.call(this, graph)
    subgraph.value = graph.isRootGraph === false
    stop()
  }
  const status = ref('')
  const image = ref('')
  let port = 0
  let request: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  function stop() {
    clearTimeout(timer)
    request?.abort()
    status.value = ''
    image.value = ''
  }
  async function run(index: number) {
    stop()
    port = index
    const app = window.app
    const owner = host.extensionManager.workflow.activeWorkflow
    const active = () => !!node.graph && node.graph === host.rootGraphOrUndefined
      && node.graph.getNodeById(node.id) === node && owner === host.extensionManager.workflow.activeWorkflow
    if (subgraph.value || !app || !active()) return
    const { signal } = request = new AbortController()
    status.value = zh.value ? '正在预览…' : 'Previewing…'
    try {
      const canvas = await scope()
      const { output } = await app.graphToPrompt()
      if (!active() || signal.aborted) return
      const body = trialPrompt(output, String(node.id), ports[index], canvas, new Set(producers.keys()))
      const data = await runTrial(host.api, body, signal)
      if (!active() || signal.aborted) return
      image.value = data.url
      const kind = data.formal ? (zh.value ? '正式' : 'Full') : (zh.value ? '试算' : 'Trial')
      status.value = kind + ' · ' + data.size + ' · #' + data.generation
    } catch (error) {
      if (signal.aborted || !active()) return
      status.value = error instanceof Error && error.message === 'PREVIEW_REMOVED'
        ? (zh.value ? '预览任务已移除，可重新预览。' : 'Preview job removed. Try again.')
        : (zh.value ? '预览失败 ' : 'Preview failed ') + String(error)
    }
  }
  function changed() {
    stop()
    if (!subgraph.value && automatic.value && !host.configuringGraph)
      timer = setTimeout(() => { if (automatic.value) void run(port) }, 300)
  }
  mounted.set(node, changed)
  host.api.addEventListener('reconnecting', stop)
  // Vue native widgets call callback directly. LiteGraph also emits onWidgetChanged.
  const restore = fields.map(widget => {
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
    if (args[0] === 1) notify(this)
  }
  const reset = () => {
    const graph = node.graph
    if (!graph || window.app?.canvas.state.readOnly) return
    graph.beforeChange(node)
    try { fields.forEach((w, i) => writeParameter(node, w, defaults[i])) }
    finally { graph.afterChange(node); graph.change() }
  }
  const root = createApp(() => h(NodeView, {
    subgraph: subgraph.value, zh: zh.value, automatic: automatic.value, status: status.value, image: image.value,
    ports: ports.map(i => node.outputs[i]?.label || node.outputs[i]?.localized_name || node.outputs[i]?.name || String(i)),
    onAuto(value: boolean) { automatic.value = value; localStorage.setItem(setting, String(value)) },
    onRun: run, onReset: reset, onSelect(index: number) { port = index; changed() },
  }))
  root.mount(element)
  const remove = view.onRemove
  view.onRemove = () => {
    stop()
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
