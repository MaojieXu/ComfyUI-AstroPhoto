import { reactive, type Ref } from 'vue'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Definition, Picture, Viewer, ViewState, ViewerActions } from '@/contracts/nodeEditor'
import type { Host } from './types'
import { picture, reference, type ReadImage, type Reference, type Results, type Receipt } from './nodeRender'
import { runTrial, trialPrompt, type Operation } from './nodeTrial'

type Link = [string, number]
type Graph = Record<string, Operation>
type Context = {
  host: Host
  node: LGraphNode
  scope: () => Promise<number>
  definitions: Map<string, Definition>
  read: ReadImage
  zh: Ref<boolean>
  automatic: Ref<boolean>
  disabled: () => boolean
  actions: Pick<ViewerActions, 'write' | 'reset' | 'auto'>
}

// A receipt describes the actual inputs the producer consumed, including their exact generations.
let published = new WeakMap<LGraphNode, Receipt>()
export function forgetResults() {
  published = new WeakMap<LGraphNode, Receipt>()
}
export function forgetResult(node: LGraphNode) {
  published.delete(node)
}
export function remember(node: LGraphNode, data: Receipt) {
  published.set(node, data)
}
export function link(op: Operation, port: string): Link | undefined {
  const value = op.inputs[port]
  if (Array.isArray(value) && typeof value[0] === 'string' && Number.isInteger(value[1]))
    return [value[0], value[1]]
}

export async function inputMembers(ctx: Pick<Context, 'host' | 'node' | 'scope' | 'definitions'>,
  port: string, read: (ref: Reference, signal: AbortSignal) => Promise<string[]>, signal: AbortSignal) {
  const app = window.app
  if (!app || ctx.node.graph !== ctx.host.rootGraphOrUndefined) throw new Error('CANVAS_UNAVAILABLE')
  const canvas = await ctx.scope()
  const { output } = await app.graphToPrompt()
  signal.throwIfAborted()
  const parent = output[String(ctx.node.id)]
  const edge = parent && link(parent, port)
  if (!edge) throw new Error('MISSING_INPUT ' + port)
  const trial = await runTrial(ctx.host.api, trialPrompt(output, edge[0], edge[1], canvas, ctx.definitions, -1, true), signal)
  const result = trial.results.get(edge[0])
  const ref = result && result.generation === trial.generation ? reference(result, edge[1], 0) : undefined
  if (!ref) throw new Error('PREVIEW_FAILED')
  return read(ref, signal)
}

export function hasPreviewReceipt(node: LGraphNode) {
  return published.has(node)
}

export function readGraph(host: Pick<Host, 'rootGraphOrUndefined'>, definitions: ReadonlyMap<string, Definition>, graph: Graph, canvas: number, target: Link) {
  const results: Results = new Map()
  const visiting = new Set<string>()
  function visit(key: string): Receipt | undefined {
    if (results.has(key)) return results.get(key)
    if (visiting.has(key)) return
    visiting.add(key)
    const current = host.rootGraphOrUndefined?.getNodeById(key as LGraphNode['id'])
    const saved = current && published.get(current)
    const op = graph[key]
    if (!op || !saved || saved.canvas_id !== canvas || saved.type !== op.class_type) return
    if (Object.entries(saved.parameters).some(([name, value]) => value !== op.inputs[name])) return
    const dynamic = definitions.get(op.class_type)?.dynamicInputs ?? []
    if (Object.keys(op.inputs).some(name => dynamic.some(group => name.startsWith(group + '.'))
      && link(op, name) && !Object.hasOwn(saved.parents, name))) return
    for (const [name, [parent, generation, port]] of Object.entries(saved.parents)) {
      const edge = link(op, name)
      if (!edge || edge[0] !== parent) return
      const previous = visit(parent)
      if (!previous || previous.generation !== generation || previous.ports[edge[1]]?.id !== port) return
    }
    results.set(key, saved)
    return saved
  }
  visit(target[0])
  return results
}

function release(image?: Picture) {
  if (image) URL.revokeObjectURL(image.url)
}

export function previewSession(ctx: Context, viewer: Viewer) {
  const { node, host, zh, automatic, definitions } = ctx
  const state = reactive<ViewState>({
    expanded: false, inspector: false, sources: [], selected: viewer.default,
    comparison: viewer.compareInputs === false ? -1 : viewer.sources.findIndex(source => source.direction === 'input'),
    frame: 0, count: 1, mode: 'normal', linked: true, busy: false, status: '', stale: false,
  })
  const text = (cn: string, en: string) => zh.value ? cn : en
  const visible = () => (state.expanded || state.inspector) && !ctx.disabled()
  let native = false
  let waitingForInput = false
  let request: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined

  function clear() {
    release(state.image)
    release(state.before)
    state.image = state.before = undefined
  }

  function stop() {
    clearTimeout(timer)
    request?.abort()
    state.busy = false
  }

  function close() {
    stop()
    native = false
    state.inspector = false
    waitingForInput = false
    clear()
    state.status = ''
    state.stale = false
  }

  async function load(compute: boolean, refresh = false) {
    stop()
    const app = window.app
    const owner = host.extensionManager.workflow.activeWorkflow
    if (!visible() || !app || !node.graph || node.graph !== host.rootGraphOrUndefined) return
    const { signal } = request = new AbortController()
    const active = () => !signal.aborted && visible() && owner === host.extensionManager.workflow.activeWorkflow
      && !!node.graph && node.graph === host.rootGraphOrUndefined && node.graph.getNodeById(node.id) === node
    state.busy = true
    state.status = ''
    waitingForInput = false
    let next: Picture | undefined
    let before: Picture | undefined
    let producer: LGraphNode | null | undefined
    try {
      const canvas = await ctx.scope()
      const { output: graph } = await app.graphToPrompt()
      if (!active()) return
      const selected = state.sources[state.selected]
      const id = String(node.id)
      const op = graph[id]
      if (!op) throw new Error('NODE_UNAVAILABLE')
      const target: Link | undefined = selected.direction === 'input' ? link(op, selected.port) : [id, selected.slot]
      if (!target) throw new Error('MISSING_INPUT ' + selected.port)
      const [key, slot] = target
      producer = node.graph?.getNodeById(key as LGraphNode['id'])
      const frame = selected.sequence ? state.frame : 0
      let results = readGraph(host, definitions, graph, canvas, target)
      let entry = results.get(key)
      if ((refresh || !entry || !reference(entry, slot, frame)) && compute) {
        const body = trialPrompt(graph, key, slot, canvas, definitions, frame, !!definitions.get(node.type)?.dynamicInputs)
        const trial = await runTrial(host.api, body, signal)
        if (!active()) return
        results = trial.results
        entry = results.get(key)
        if (!entry || entry.generation !== trial.generation) throw new Error('PREVIEW_FAILED')
        for (const [key, data] of results) {
          const current = host.rootGraphOrUndefined?.getNodeById(key as LGraphNode['id'])
          if (current && data.canvas_id === canvas && current.type === data.type) remember(current, data)
        }
      }
      const source = entry && reference(entry, slot, frame)
      if (!entry || !source) {
        state.stale = true
        state.status = text('参数或输入已变化，请刷新预览。', 'Parameters or inputs changed. Refresh the preview.')
        return
      }
      if (entry.ports[slot].previewable === false) {
        clear()
        state.stale = false
        state.status = text('该来源是 SER 视频，图像预览不可用。', 'Image preview is unavailable for this SER video.')
        return
      }
      state.count = entry.ports[slot].count
      const comparison = state.sources[state.comparison]
      const edge = state.inspector && selected.direction === 'output' && comparison && link(op, comparison.port)
      const base = edge ? results.get(edge[0]) : undefined
      const baseline = edge && base ? reference(base, edge[1], frame) : undefined
      if (baseline && base) {
        before = await picture(ctx.read, baseline, undefined, state.mode, state.linked, signal, base.kind === 'output', native)
      } else if (state.inspector && !comparison && selected.direction === 'output') {
        const mode = state.mode === 'none' ? 'normal' : 'none'
        before = await picture(ctx.read, source, undefined, mode, state.linked, signal, entry.kind === 'output', native)
      }
      next = await picture(ctx.read, source, baseline, state.mode, state.linked, signal, entry.kind === 'output', native)
      if (!active()) return
      clear()
      state.image = next
      state.before = before
      const kind = next.formal ? text('正式', 'Full') : text('试算', 'Trial')
      state.status = kind + ' · ' + next.width + '×' + next.height + ' · #' + next.generation
      if (next.independent) state.status += text(' · 通道不同，独立拉伸', ' · Different channels, independent stretch')
      next = before = undefined
      state.stale = false
    } catch (error) {
      if (!active()) return
      clear()
      const reason = error instanceof Error ? error.message : String(error)
      if (reason.startsWith('MISSING_INPUT ')) {
        waitingForInput = true
        const port = reason.slice('MISSING_INPUT '.length)
        const label = state.sources.find(s => s.direction === 'input' && s.port === port)?.label ?? port
        state.status = text('请连接输入 · ', 'Connect input · ') + label
      } else if (reason === 'PREVIEW_REMOVED') {
        state.status = text('预览任务已移除，可重新预览。', 'Preview job removed. Try again.')
      } else {
        if (reason === 'RESOURCE_NOT_FOUND' && producer) published.delete(producer)
        state.status = text('预览失败，请刷新 · ', 'Preview failed. Refresh · ') + reason
      }
    } finally {
      release(next)
      release(before)
      if (!signal.aborted) state.busy = false
    }
  }

  const actions: ViewerActions = {
    ...ctx.actions,
    expand(value) {
      state.expanded = value
      if (!visible()) close()
      else if (value && !state.image) void load(true)
    },
    inspect(value) {
      state.inspector = value
      if (!visible()) close()
      else if (value) void load(!state.image)
      else {
        stop()
        release(state.before)
        state.before = undefined
        if (native) {
          native = false
          void load(false)
        }
      }
    },
    select(index) {
      if (state.selected === index) return
      state.selected = index
      state.frame = 0
      state.count = 1
      clear()
      void load(true)
    },
    compare(index) {
      if (viewer.compareInputs === false) return
      state.comparison = index
      void load(false)
    },
    frame(index) { state.frame = index; clear(); void load(true) },
    display(mode, linked) { state.mode = mode; state.linked = linked; void load(false) },
    native() {
      if (native) return
      native = true
      void load(false)
    },
    refresh() { void load(true, true) },
  }

  function changed(upstream: boolean) {
    if (!upstream && state.sources[state.selected]?.direction === 'input') return
    stop()
    if (upstream) { clear(); state.frame = 0; state.count = 1 }
    state.stale = true
    state.status = ''
    if (visible() && (waitingForInput || automatic.value) && !host.configuringGraph) {
      timer = setTimeout(() => {
        if (waitingForInput || automatic.value) void load(true)
      }, 300)
    }
  }
  return { state, actions, changed, close, display: () => load(false) }
}
