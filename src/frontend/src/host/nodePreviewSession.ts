import { reactive, type Ref } from 'vue'
import { getInterfaceMessages } from '@/i18n'
import type { PreviewRequestActivity } from '@/contracts/previewResources'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import type { Definition, Picture, Size, Viewer, ViewState, ViewerActions } from '@/contracts/nodeEditor'
import type { Host } from './types'
import { limitPreviewReads, picture, reference, type ReadImage, type Reference, type Results, type Receipt } from './nodeRender'
import { runTrial, trialPrompt, type Operation } from './nodeTrial'

export const NODE_PREVIEW_DEBOUNCE_MS = 50
const PREVIEW_CONFIRMATION_MS = 2200

type Link = [string, number]
type Graph = Record<string, Operation>
type Context = {
  host: Host
  node: LGraphNode
  scope: () => Promise<number>
  definitions: Map<string, Definition>
  read: ReadImage
  readResourceWaitStatus?: (ownerKey: string, signal: AbortSignal) => Promise<import('@/contracts/previewResources').ResourceWaitStatus | undefined>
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
  const readPreview = limitPreviewReads(ctx.read)
  const state = reactive<ViewState>({
    expanded: false, inspector: false, sources: [], selected: viewer.default, sharedStretch: false,
    comparison: viewer.compareInputs === false ? -1 : viewer.sources.findIndex(source => source.direction === 'input'),
    frame: 0, count: 1, mode: viewer.linearDisplay ? 'none' : 'normal', linked: true, busy: false, status: '', stale: false,
  })
  const isPreviewVisible = () => (state.expanded || state.inspector) && !ctx.disabled()
  let waitingForInput = false
  let revision = 0
  let previewController: AbortController | undefined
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
    previewController?.abort()
    state.busy = false
    state.previewActivity = undefined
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

  async function loadNodePreview(canRunTrial: boolean, shouldRefreshTrial = false, shouldDetectRegions = false, isOpeningInspector = false) {
    stop()
    const app = window.app
    const requestWorkflow = host.extensionManager.workflow.activeWorkflow
    if (!isPreviewVisible() || !app || !node.graph || node.graph !== host.rootGraphOrUndefined) return
    const { signal } = previewController = new AbortController()
    const previousTrial = pendingTrial
    let resourceWaitTimer: ReturnType<typeof setTimeout> | undefined
    const isPreviewRequestCurrent = () => !signal.aborted && isPreviewVisible() && requestWorkflow === host.extensionManager.workflow.activeWorkflow
      && !!node.graph && node.graph === host.rootGraphOrUndefined && node.graph.getNodeById(node.id) === node
    state.busy = true
    const startedAtMs = performance.now()
    const requestActivity = reactive<PreviewRequestActivity>({ phase: 'waiting', startedAtMs })
    state.previewActivity = requestActivity
    state.status = ''
    waitingForInput = false
    let producerNode: LGraphNode | null | undefined
    const requestRevision = revision
    const regionSettings = regionControl()
    const detectionInput = shouldDetectRegions ? regionSettings?.regions?.autoFilter : undefined
    // Keep initial input display independent of an unfinished selection. Explicit
    // refresh in the editor must run the fit while continuing to show the input.
    const shouldMeasureInput = shouldRefreshTrial && !!regionSettings && state.sources[state.selected]?.direction === 'input' && !!state.image
    try {
      await previousTrial
      if (!isPreviewRequestCurrent()) return
      const canvasId = await ctx.scope()
      const { output: promptGraph } = await app.graphToPrompt()
      if (!isPreviewRequestCurrent()) return
      const selectedSource = state.sources[state.selected]
      const viewerNodeId = String(node.id)
      const viewerPrompt = promptGraph[viewerNodeId]
      if (!viewerPrompt) throw new Error('NODE_UNAVAILABLE')
      const sourceLink: Link | undefined = selectedSource.direction === 'input'
        ? link(viewerPrompt, selectedSource.port) : [viewerNodeId, selectedSource.slot]
      if (!sourceLink) throw new Error('MISSING_INPUT ' + selectedSource.port)
      const [producerNodeId, outputSlot] = sourceLink
      const trialNodeId = shouldMeasureInput ? viewerNodeId : producerNodeId
      if (ctx.readResourceWaitStatus) {
        const previewOwner = 'node:' + canvasId + ':' + trialNodeId
        const refreshResourceWait = async () => {
          if (!isPreviewRequestCurrent() || !state.busy) return
          const waitStatus = await ctx.readResourceWaitStatus?.(previewOwner, signal).catch(() => undefined)
          if (!isPreviewRequestCurrent() || !state.busy || !state.previewActivity) return
          requestActivity.resourceWaitStatus = waitStatus
          resourceWaitTimer = setTimeout(refreshResourceWait, 1200)
        }
        resourceWaitTimer = setTimeout(refreshResourceWait, 800)
      }
      producerNode = node.graph?.getNodeById(producerNodeId as LGraphNode['id'])
      const frameIndex = selectedSource.sequence ? state.frame : 0
      let resultsByNodeId = readGraph(host, definitions, promptGraph, canvasId, sourceLink)
      let producerResult = resultsByNodeId.get(producerNodeId)
      if ((shouldRefreshTrial || !producerResult || !reference(producerResult, outputSlot, frameIndex)) && canRunTrial) {
        const trialBody = trialPrompt(promptGraph, trialNodeId, shouldMeasureInput ? 0 : outputSlot, canvasId, definitions, frameIndex,
          !!definitions.get(node.type)?.dynamicInputs)
        // Apply the detection policy to this copied prompt only, never the workflow.
        if (shouldMeasureInput && detectionInput) trialBody.prompt[viewerNodeId].inputs[detectionInput] = true
        const trialRequest = runTrial(host.api, trialBody, signal, phase => {
          if (isPreviewRequestCurrent() && state.previewActivity) state.previewActivity.phase = phase
        })
        pendingTrial = trialRequest.then(() => undefined, () => undefined)
        const completedTrial = await trialRequest
        if (!isPreviewRequestCurrent()) return
        resultsByNodeId = completedTrial.results
        producerResult = resultsByNodeId.get(producerNodeId)
        if (!producerResult || resultsByNodeId.get(trialNodeId)?.generation !== completedTrial.generation) throw new Error('PREVIEW_FAILED')
        for (const [resultNodeId, nodeResult] of resultsByNodeId) {
          if (detectionInput && resultNodeId === viewerNodeId) continue
          const resultNode = host.rootGraphOrUndefined?.getNodeById(resultNodeId as LGraphNode['id'])
          if (resultNode && nodeResult.canvas_id === canvasId && resultNode.type === nodeResult.type) remember(resultNode, nodeResult)
        }
      }
      const sourceFrame = producerResult && reference(producerResult, outputSlot, frameIndex)
      if (!producerResult || !sourceFrame) {
        state.stale = true
        state.status = getInterfaceMessages(zh.value).nodePreviewStale
        state.previewActivity = undefined
        return
      }
      if (producerResult.ports[outputSlot].canPreview === false) {
        clear()
        state.stale = false
        state.status = getInterfaceMessages(zh.value).nodePreviewSer
        state.previewActivity = undefined
        return
      }
      state.previewActivity.phase = 'loading'
      state.count = producerResult.ports[outputSlot].count
      const comparisonSource = state.sources[state.comparison]
      const comparisonLink = state.inspector && selectedSource.direction === 'output' && comparisonSource && link(viewerPrompt, comparisonSource.port)
      const comparisonResult = comparisonLink ? resultsByNodeId.get(comparisonLink[0]) : undefined
      const baseline = comparisonLink && comparisonResult ? reference(comparisonResult, comparisonLink[1], frameIndex) : undefined
      // A shared baseline changes the rendered pixels even at the same generation.
      const curveSource = state.sharedStretch && state.mode !== 'none' ? baseline : undefined
      const renderRequest = JSON.stringify([sourceFrame, curveSource, state.mode, state.linked])
      const cachedPicture = isOpeningInspector && !state.stale && displayedRequest === renderRequest ? state.image : undefined
      const pixelRatio = window.devicePixelRatio || 1
      const previewSize: Size = [Math.ceil((node.size?.[0] || 320) * pixelRatio), Math.ceil(320 * pixelRatio)]
      let comparisonPicture: Promise<Picture> | undefined
      if (baseline && comparisonResult) {
        comparisonPicture = picture(readPreview, baseline, undefined, state.mode, state.linked, signal, comparisonResult.kind === 'output', previewSize)
      } else if (state.inspector && !comparisonSource && selectedSource.direction === 'output') {
        const comparisonMode = state.mode === 'none' ? 'normal' : 'none'
        comparisonPicture = picture(readPreview, sourceFrame, undefined, comparisonMode, state.linked, signal, producerResult.kind === 'output', previewSize)
      }
      const [previewImage, comparisonImage] = await Promise.all([
        cachedPicture ?? picture(readPreview, sourceFrame, curveSource, state.mode, state.linked, signal, producerResult.kind === 'output', previewSize),
        comparisonPicture,
      ])
      if (!isPreviewRequestCurrent()) return
      if (regionSettings && requestRevision === revision) {
        const regionResult = detectionInput ? resultsByNodeId.get(viewerNodeId) : selectedSource.direction === 'output' ? producerResult
          : readGraph(host, definitions, promptGraph, canvasId, [viewerNodeId, 0]).get(viewerNodeId)
        if (regionResult?.region_report && reference(regionResult, 0, frameIndex)) {
          previewImage.detected = !!detectionInput
          previewImage.reports = regionResult.region_report
          previewImage.samplingSize = regionResult.sampling_size
        }
      }
      displayedRequest = renderRequest
      state.image = previewImage
      state.before = comparisonImage
      const messages = getInterfaceMessages(zh.value)
      const originalSize = previewImage.original.join('×')
      state.status = previewImage.formal ? messages.nodePreviewFormal.replace('{size}', originalSize) : originalSize
      if (previewImage.independent) state.status = messages.nodePreviewIndependent.replace('{size}', state.status)
      state.stale = false
      if (cachedPicture) state.previewActivity = undefined
      else state.previewActivity.phase = 'painting'
    } catch (error) {
      if (!isPreviewRequestCurrent()) return
      state.previewActivity = { phase: 'failed', startedAtMs }
      const reason = error instanceof Error ? error.message : String(error)
      if (!shouldMeasureInput && (reason === 'RESOURCE_NOT_FOUND' || reason.startsWith('MISSING_INPUT '))) clear()
      else if (state.image) state.stale = true
      if (reason.startsWith('MISSING_INPUT ')) {
        state.previewActivity = undefined
        waitingForInput = true
        const port = reason.slice('MISSING_INPUT '.length)
        const label = state.sources.find(s => s.direction === 'input' && s.port === port)?.label ?? port
        state.status = getInterfaceMessages(zh.value).nodePreviewMissingInput.replace('{port}', () => label)
      } else if (reason === 'PREVIEW_REMOVED') {
        state.status = getInterfaceMessages(zh.value).nodePreviewRemoved
      } else {
        if (reason === 'RESOURCE_NOT_FOUND' && producerNode) published.delete(producerNode)
        state.status = getInterfaceMessages(zh.value).nodePreviewFailed.replace('{reason}', () => reason)
      }
    } finally {
      clearTimeout(resourceWaitTimer)
      if (!signal.aborted) {
        requestActivity.resourceWaitStatus = undefined
        state.busy = false
        if (!isPreviewRequestCurrent()) state.previewActivity = undefined
      }
    }
  }

  const actions: ViewerActions = {
    ...ctx.actions,
    confirmPreviewPaint(picture) {
      const activity = state.previewActivity
      if (activity?.phase !== 'painting' || state.image !== picture || !isPreviewVisible()) return
      activity.elapsedMs = performance.now() - activity.startedAtMs
      activity.phase = 'updated'
      timer = setTimeout(() => {
        if (state.previewActivity === activity) state.previewActivity = undefined
      }, PREVIEW_CONFIRMATION_MS)
    },
    expand(isExpanded) {
      state.expanded = isExpanded
      if (!isPreviewVisible()) close()
      else if (isExpanded && !state.image) void loadNodePreview(true)
    },
    inspect(isInspectorOpen) {
      state.inspector = isInspectorOpen
      if (!isPreviewVisible()) close()
      else if (state.busy || state.previewActivity?.phase === 'waiting'
        || state.previewActivity?.phase === 'failed' || state.previewActivity?.phase === 'manual') {
        // Opening or closing the inspector must not cancel the canvas preview job.
        if (!isInspectorOpen) state.before = undefined
      } else if (isInspectorOpen) void loadNodePreview(!state.image, false, false, true)
      else {
        stop()
        state.before = undefined
        if (state.sharedStretch && state.mode !== 'none' && state.expanded && !state.stale) void loadNodePreview(false)
      }
    },
    select(sourceIndex) {
      if (state.selected === sourceIndex) return
      state.selected = sourceIndex
      state.frame = 0
      state.count = 1
      clear()
      void loadNodePreview(true)
    },
    compare(comparisonIndex) {
      if (viewer.compareInputs === false) return
      state.comparison = comparisonIndex
      void loadNodePreview(false)
    },
    frame(frameIndex) { state.frame = frameIndex; clear(); void loadNodePreview(true) },
    display(mode, linked, sharedStretch = state.sharedStretch) {
      state.mode = mode
      state.linked = linked
      state.sharedStretch = sharedStretch
      void loadNodePreview(false)
    },
    refresh() { void loadNodePreview(true, true) },
    detectRegions() { void loadNodePreview(true, true, true) },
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
        if (filter && automatic.value && isPreviewVisible() && !host.configuringGraph
          && node.widgets?.some(widget => widget.name === filter && widget.value === true)) {
          if (delay === 0) void loadNodePreview(true, true)
          else timer = setTimeout(() => { if (automatic.value) void loadNodePreview(true, true) }, delay)
        }
      }
      return
    }
    stop()
    if (upstream) { clear(); state.frame = 0; state.count = 1 }
    state.stale = true
    state.status = ''
    state.previewActivity = { phase: 'manual', startedAtMs: performance.now() }
    if (isPreviewVisible() && (waitingForInput || automatic.value) && !host.configuringGraph) {
      if (delay === 0) void loadNodePreview(true)
      else {
        state.previewActivity.phase = 'waiting'
        timer = setTimeout(() => {
          if (waitingForInput || automatic.value) void loadNodePreview(true)
          else if (state.previewActivity) state.previewActivity.phase = 'manual'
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
    if (isPreviewVisible() && automatic.value && !host.configuringGraph) void loadNodePreview(true)
  }

  return { state, actions, changed, invalidate, close, display: () => loadNodePreview(false) }
}
