import { reactive, type Ref } from 'vue'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Definition, Picture, Size, Viewer, ViewState, ViewerActions } from '@/contracts/nodeEditor'
import type { Host } from './types'
import { picture, reference, type ReadImage, type Reference, type Results, type Receipt } from './nodeRender'
import { runTrial, trialPrompt, type Operation } from './nodeTrial'

export const NODE_PREVIEW_DEBOUNCE_MS = 50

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
  actions: Pick<ViewerActions, 'write' | 'reset' | 'beginSlider' | 'endSlider'>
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
    const definition = definitions.get(op.class_type)
    if (Object.keys(op.inputs).some(name => (definition?.inputs.includes(name)
      || definition?.dynamicInputs?.some(group => name.startsWith(group + '.')))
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

export function previewSession(ctx: Context, viewer: Viewer) {
  const { node, host, zh, automatic, definitions } = ctx
  const state = reactive<ViewState>({
    expanded: false, inspector: false, sources: [], selected: viewer.default, sharedStretch: false,
    comparison: viewer.compareInputs === false ? -1 : viewer.sources.findIndex(source => source.direction === 'input'),
    frame: 0, count: 1, mode: viewer.linearDisplay ? 'none' : 'normal', linked: true, busy: false, status: '', stale: false,
  })
  const text = (cn: string, en: string) => zh.value ? cn : en
  const visible = () => (state.expanded || state.inspector) && !ctx.disabled()
  let waitingForInput = false
  let revision = 0
  let request: AbortController | undefined
  let timer: ReturnType<typeof setTimeout> | undefined
  let pendingTrial = Promise.resolve()
  let displayedRequest: string | undefined
  let lastChangeAt = -Infinity

  function clear() {
    displayedRequest = undefined
    state.image = state.before = undefined
  }

  function stop() {
    clearTimeout(timer)
    request?.abort()
    state.busy = false
  }

  function close() {
    stop()
    state.inspector = false
    waitingForInput = false
    clear()
    state.status = ''
    state.stale = false
  }

  function regionControl() {
    const port = state.sources[state.selected]?.port
    return definitions.get(node.type)?.controls.find(field => field.kind === 'regions'
      && (!field.view || field.view === viewer.id) && (!field.relativeTo || field.relativeTo === port))
  }

  async function load(compute: boolean, refresh = false, detect = false, openingInspector = false) {
    stop()
    const app = window.app
    const owner = host.extensionManager.workflow.activeWorkflow
    if (!visible() || !app || !node.graph || node.graph !== host.rootGraphOrUndefined) return
    const { signal } = request = new AbortController()
    const previousTrial = pendingTrial
    const active = () => !signal.aborted && visible() && owner === host.extensionManager.workflow.activeWorkflow
      && !!node.graph && node.graph === host.rootGraphOrUndefined && node.graph.getNodeById(node.id) === node
    state.busy = true
    state.status = ''
    waitingForInput = false
    let producer: LGraphNode | null | undefined
    const snapshot = revision
    const regions = regionControl()
    const filter = detect ? regions?.regions?.autoFilter : undefined
    // Keep initial input display independent of an unfinished selection. Explicit
    // refresh in the editor must run the fit while continuing to show the input.
    const measure = refresh && regions && state.sources[state.selected]?.direction === 'input' && !!state.image
    try {
      await previousTrial
      if (!active()) return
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
        const body = trialPrompt(graph, measure ? id : key, measure ? 0 : slot, canvas, definitions, frame,
          !!definitions.get(node.type)?.dynamicInputs)
        // Apply the detection policy to this copied prompt only, never the workflow.
        if (measure && filter) body.prompt[id].inputs[filter] = true
        const trialRequest = runTrial(host.api, body, signal)
        pendingTrial = trialRequest.then(() => undefined, () => undefined)
        const trial = await trialRequest
        if (!active()) return
        results = trial.results
        entry = results.get(key)
        if (!entry || results.get(measure ? id : key)?.generation !== trial.generation) throw new Error('PREVIEW_FAILED')
        for (const [key, data] of results) {
          if (filter && key === id) continue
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
      // A shared baseline changes the rendered pixels even at the same generation.
      const curveSource = state.sharedStretch && state.mode !== 'none' ? baseline : undefined
      const renderRequest = JSON.stringify([source, curveSource, state.mode, state.linked])
      const existing = openingInspector && !state.stale && displayedRequest === renderRequest ? state.image : undefined
      const dpr = window.devicePixelRatio || 1
      const size: Size | undefined = node.size?.[0] ? [Math.ceil(node.size[0] * dpr), Math.ceil(320 * dpr)] : undefined
      let before: Picture | undefined
      if (baseline && base) {
        before = await picture(ctx.read, baseline, undefined, state.mode, state.linked, signal, base.kind === 'output', size)
      } else if (state.inspector && !comparison && selected.direction === 'output') {
        const mode = state.mode === 'none' ? 'normal' : 'none'
        before = await picture(ctx.read, source, undefined, mode, state.linked, signal, entry.kind === 'output', size)
      }
      const next = existing ?? await picture(ctx.read, source, curveSource, state.mode, state.linked, signal, entry.kind === 'output', size)
      if (!active()) return
      if (regions && snapshot === revision) {
        const own = filter ? results.get(id) : selected.direction === 'output' ? entry
          : readGraph(host, definitions, graph, canvas, [id, 0]).get(id)
        if (own?.region_report && reference(own, 0, frame)) {
          next.detected = !!filter
          next.reports = own.region_report
          next.samplingSize = own.sampling_size
        }
      }
      displayedRequest = renderRequest
      state.image = next
      state.before = before
      const prefix = next.formal ? text('正式 · ', 'Full · ') : ''
      state.status = prefix + next.original.join('×')
      if (next.independent) state.status += text(' · 通道不同，独立拉伸', ' · Different channels, independent stretch')
      state.stale = false
    } catch (error) {
      if (!active()) return
      if (!measure) clear()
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
      else if (value) void load(!state.image, false, false, true)
      else {
        stop()
        state.before = undefined
        if (state.sharedStretch && state.mode !== 'none' && state.expanded && !state.stale) void load(false)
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
    display(mode, linked, sharedStretch = state.sharedStretch) {
      state.mode = mode
      state.linked = linked
      state.sharedStretch = sharedStretch
      void load(false)
    },
    refresh() { void load(true, true) },
    detectRegions() { void load(true, true, true) },
  }

  function changed(upstream: boolean) {
    revision++
    const now = performance.now()
    const delay = now - lastChangeAt < NODE_PREVIEW_DEBOUNCE_MS ? NODE_PREVIEW_DEBOUNCE_MS : 0
    lastChangeAt = now
    if (state.image?.reports) {
      delete state.image.detected
      delete state.image.reports
      delete state.image.samplingSize
    }
    if (!upstream && state.sources[state.selected]?.direction === 'input') {
      const control = regionControl()
      if (state.image && control) {
        stop()
        const filter = control.regions?.autoFilter
        if (filter && automatic.value && visible() && !host.configuringGraph
          && node.widgets?.some(widget => widget.name === filter && widget.value === true)) {
          if (delay === 0) void load(true, true)
          else timer = setTimeout(() => { if (automatic.value) void load(true, true) }, delay)
        }
      }
      return
    }
    stop()
    if (upstream) { clear(); state.frame = 0; state.count = 1 }
    state.stale = true
    state.status = ''
    if (visible() && (waitingForInput || automatic.value) && !host.configuringGraph) {
      if (delay === 0) void load(true)
      else {
        timer = setTimeout(() => {
          if (waitingForInput || automatic.value) void load(true)
        }, delay)
      }
    }
  }

  function invalidate() {
    revision++
    stop()
    clear()
    state.status = ''
    state.stale = true
    if (visible() && automatic.value && !host.configuringGraph) void load(true)
  }

  return { state, actions, changed, invalidate, close, display: () => load(false) }
}
