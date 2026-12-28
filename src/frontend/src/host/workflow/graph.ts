import { available } from '@/api/software'
import { parameterValue, serializeControlValue, writeParameter } from '../widgets/parameters'
import type { Control, Definition } from '@/contracts/nodeEditor'
import { viewName, viewType } from '../widgets/registration'
import type { ComfyApp, LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { isRecord } from '@/api/errors'

type Graph = NonNullable<ComfyApp['rootGraphOrUndefined']>
export type Args = Record<string, unknown>

export function required<T>(value: T | null | undefined, reason: string): T {
  if (value == null) throw new Error(reason)
  return value
}

function registered(type: unknown) {
  const registry = required(window.LiteGraph?.registered_node_types, 'REGISTRY_UNAVAILABLE')
  if (typeof type !== 'string' || !Object.hasOwn(registry, type)) throw new Error('UNKNOWN_NODE_TYPE')
  if (!available(type)) throw new Error('SOFTWARE_DISABLED')
  return type
}

type FrameCatalogEntry = {
  trial_policy?: string
  title: string
  description: string
  inputs: Record<string, { type: string }>
  outputs: Record<string, { type: string }>
  parameters: Record<string, unknown>
}

const frameCatalogByType = new Map<string, { en: FrameCatalogEntry; zh: FrameCatalogEntry; aliases: string[] }>()

function isFrameCatalogEntry(catalogCandidate: unknown): catalogCandidate is FrameCatalogEntry {
  return isRecord(catalogCandidate) && typeof catalogCandidate.title === 'string' && typeof catalogCandidate.description === 'string'
    && isRecord(catalogCandidate.parameters) && [catalogCandidate.inputs, catalogCandidate.outputs].every(ports =>
      isRecord(ports) && Object.values(ports).every(port => isRecord(port) && typeof port.type === 'string'))
}

const workflowControls = new Map<string, Control[]>()
const librarySinkTypes = new Set<string>()

export function isLibrarySink(nodeType: string) {
  return nodeType === 'AstroPhotoCollectResult' || librarySinkTypes.has(nodeType)
}

export function registerFrameCatalog(nodeType: string, previewMarker: unknown, nodeDefinition?: Definition) {
  workflowControls.delete(nodeType)
  frameCatalogByType.delete(nodeType)
  const componentLayout = Array.isArray(previewMarker) && isRecord(previewMarker[1]) && previewMarker[1].astrophoto_components
  const frameDefinition = isRecord(componentLayout) && componentLayout.frameCatalog
  if (isRecord(componentLayout) && componentLayout.importSink === true) librarySinkTypes.add(nodeType)
  else librarySinkTypes.delete(nodeType)
  if (nodeDefinition) workflowControls.set(nodeType, nodeDefinition.controls)
  if (isRecord(frameDefinition) && isFrameCatalogEntry(frameDefinition.en) && isFrameCatalogEntry(frameDefinition.zh)
    && Array.isArray(frameDefinition.aliases) && frameDefinition.aliases.every(alias => typeof alias === 'string'))
    frameCatalogByType.set(nodeType, { en: frameDefinition.en, zh: frameDefinition.zh, aliases: frameDefinition.aliases })
}

export function catalog(operation: string, args: Args, language: 'zh' | 'en' = 'en') {
  const registry = required(window.LiteGraph?.registered_node_types, 'REGISTRY_UNAVAILABLE')
  if (operation === 'get_node_definition') {
    const type = registered(args.type)
    const frameDefinition = frameCatalogByType.get(type)?.[language]
    if (frameDefinition) return { type, ...frameDefinition }
    const info: unknown = registry[type]?.nodeData
    if (!isRecord(info)) return { type }
    const { inputs, outputs } = info
    if (isRecord(inputs) && isRecord(inputs[viewName]) && inputs[viewName].type === viewType) {
      const editable = { ...inputs }
      delete editable[viewName]
      return { type, inputs: editable, outputs, controls: workflowControls.get(type) }
    }
    return { type, inputs, outputs }
  }
  const search = String(args.search ?? '').toLowerCase()
  const start = Number(args.offset ?? 0)
  const types = Object.keys(registry).filter(id => {
    if (!available(id)) return false
    if (id.toLowerCase().includes(search)) return true
    const frameDefinition = frameCatalogByType.get(id)
    return frameDefinition && [frameDefinition.en.title, frameDefinition.zh.title, ...frameDefinition.aliases].some(label => label.toLowerCase().includes(search))
  }).sort()
  const matchedNodeTypes = types.slice(start, start + Number(args.limit ?? 10))
  const nodes = matchedNodeTypes.map(nodeType => {
    const frameDefinition = frameCatalogByType.get(nodeType)?.[language]
    if (!frameDefinition) return { type: nodeType }
    return {
      type: nodeType, title: frameDefinition.title, description: frameDefinition.description.split(/(?<=。)|(?<=\.)\s/)[0],
      inputs: Object.values(frameDefinition.inputs).map(port => port.type),
      outputs: Object.values(frameDefinition.outputs).map(port => port.type),
      ...(frameDefinition.trial_policy ? { trial_policy: frameDefinition.trial_policy } : {}),
    }
  })
  return { total: types.length, types: matchedNodeTypes, nodes }
}

export function point(value: unknown): [number, number] {
  if (!Array.isArray(value) || value.length !== 2 || !value.every(Number.isFinite)) throw new Error('INVALID_POINT')
  return [value[0], value[1]]
}

function resolveWorkflowParameter(controlField: Control | undefined, suppliedValue: unknown) {
  if (!controlField || !['rect', 'points', 'regions', 'members'].includes(controlField.kind)) return suppliedValue
  if (controlField.kind === 'rect' && isRecord(suppliedValue))
    suppliedValue = [suppliedValue.x, suppliedValue.y, suppliedValue.width, suppliedValue.height]
  let parsed: unknown = suppliedValue
  if (typeof suppliedValue === 'string') {
    try { parsed = JSON.parse(suppliedValue) } catch { throw new Error('INVALID_WIDGET: ' + controlField.id) }
  }
  const hasValidCoordinates = (tuple: unknown, length: number) => Array.isArray(tuple) && tuple.length === length
    && tuple.every((pixel, coordinateIndex) => Number.isSafeInteger(pixel) && pixel >= (coordinateIndex < 2 ? 0 : 1))
  if (!Array.isArray(parsed) || (controlField.kind === 'rect' && !hasValidCoordinates(parsed, 4))
    || (controlField.kind === 'points' && !parsed.every(point => hasValidCoordinates(point, 2)))
    || (controlField.kind === 'regions' && !parsed.every(region => isRecord(region)
      && hasValidCoordinates([region.x, region.y, region.width, region.height], 4)))
    || (controlField.kind === 'members' && (new Set(parsed).size !== parsed.length
      || !parsed.every(name => typeof name === 'string' && name.length > 0))))
    throw new Error('INVALID_WIDGET: ' + controlField.id)
  return serializeControlValue(controlField, parsed)
}

export function listSequenceControls(nodeType: string) {
  return workflowControls.get(nodeType)?.filter(memberControl => memberControl.kind === 'members' || memberControl.kind === 'member') ?? []
}

function applyWorkflowNodeChanges(node: LGraphNode, args: Args, isValidationOnly = false) {
  const parameterEntries = Object.entries(isRecord(args.parameters) ? args.parameters : {})
  const changes = parameterEntries.map(([name, requestedValue]) => {
    const controlField = workflowControls.get(node.type)?.find(declaration => declaration.id === name)
    if (controlField?.visibleWhen) {
      const dependency = controlField.visibleWhen.field
      const dependencyValue = isRecord(args.parameters) && Object.hasOwn(args.parameters, dependency)
        ? args.parameters[dependency] : node.widgets?.find(widget => widget.name === dependency)?.value
      if (!controlField.visibleWhen.values.some(allowedValue => allowedValue === dependencyValue)) throw new Error('INACTIVE_WIDGET: ' + name)
    }
    const widgetValue = resolveWorkflowParameter(controlField, requestedValue)
    const widget = required(node.widgets?.find(candidate => candidate.name === name), 'UNKNOWN_WIDGET: ' + name)
    if (widget.serialize === false || widget.disabled || name.startsWith('astrophoto_'))
      throw new Error('INVALID_WIDGET: ' + name)
    if (!(typeof widgetValue === 'string' || typeof widgetValue === 'boolean' || typeof widgetValue === 'number')
      || (widget.value != null && typeof widgetValue !== typeof widget.value)) throw new Error('INVALID_WIDGET: ' + name)
    const widgetOptions = widget.options
    if (Array.isArray(widgetOptions?.values) && !widgetOptions.values.includes(widgetValue)
      || typeof widgetValue === 'number' && (widgetValue < (widgetOptions?.min ?? -Infinity) || widgetValue > (widgetOptions?.max ?? Infinity)))
      throw new Error('INVALID_WIDGET: ' + name)
    return { widget, widgetValue }
  })
  if (isValidationOnly) return
  if (typeof args.title === 'string') node.title = args.title
  if (args.position) node.pos = point(args.position)
  if (args.size) node.setSize(point(args.size))
  for (const { widget, widgetValue } of changes) writeParameter(node, widget, widgetValue)
}

export function readWorkflowParameters(node: LGraphNode) {
  const controls = workflowControls.get(node.type)
  return Object.fromEntries((node.widgets ?? []).filter(widget => widget.serialize !== false).map(widget => {
    const controlField = controls?.find(declaration => declaration.id === widget.name)
    if (controlField?.kind === 'members' && typeof widget.value === 'string') {
      try { return [widget.name, JSON.parse(widget.value)] } catch { return [widget.name, widget.value] }
    }
    return [widget.name, controlField ? parameterValue(controlField, widget.value) : widget.value]
  }))
}

function serializeWorkflowNode(node: LGraphNode) {
  return { node_id: Number(node.id), node: node.serialize(), parameters: readWorkflowParameters(node) }
}

function createWorkflowEditHandler(workflowGraph: Graph, preparedNodes: Map<Args, LGraphNode>) {
  const refs = new Map<string, LGraphNode>()
  function find(id: unknown) {
    const native = typeof id === 'number' ? id : refs.get(String(id))?.id
    // LiteGraph stores string IDs in memory and serializes numeric IDs to JSON.
    return required(workflowGraph.nodes.find(node => Number(node.id) === Number(native)), 'NODE_NOT_FOUND')
  }
  return (operation: string, args: Args) => {
    switch (operation) {
      case 'add_node': {
        const ref = typeof args.ref === 'string' ? args.ref : undefined
        if (ref && refs.has(ref)) throw new Error('DUPLICATE_REF')
        const node = required(preparedNodes.get(args) ?? window.LiteGraph?.createNode(registered(args.type)), 'NODE_CREATION_FAILED')
        applyWorkflowNodeChanges(node, args)
        workflowGraph.add(node)
        if (ref) refs.set(ref, node)
        return { ...serializeWorkflowNode(required(workflowGraph.getNodeById(node.id), 'NODE_NOT_FOUND')), ref }
      }
      case 'update_node': {
        const node = find(args.node_id)
        applyWorkflowNodeChanges(node, args)
        return serializeWorkflowNode(node)
      }
      case 'delete_node': {
        const node = find(args.node_id)
        const id = node.id
        workflowGraph.remove(node)
        if (workflowGraph.getNodeById(id)) throw new Error('REMOVE_FAILED')
        return { removed_node_id: Number(id) }
      }
      case 'connect_nodes':
      case 'connect': {
        const [sourceId, outputSlot] = Array.isArray(args.from) ? args.from : [args.source_node_id, args.source_slot]
        const [targetId, inputSlot] = Array.isArray(args.to) ? args.to : [args.target_node_id, args.target_slot]
        const sourceNode = find(sourceId)
        const targetNode = find(targetId)
        if (!sourceNode.outputs[outputSlot] || !targetNode.inputs[inputSlot]) throw new Error('INVALID_SLOT')
        if (targetNode.inputs[inputSlot].link != null) throw new Error('INPUT_OCCUPIED')
        const link = required(sourceNode.connect(outputSlot, targetNode, inputSlot), 'CONNECT_FAILED')
        return { link_id: Number(link.id), link: link.serialize() }
      }
      case 'disconnect_nodes':
      case 'disconnect': {
        const id = required([...workflowGraph.links.keys()].find(key => Number(key) === args.link_id), 'LINK_NOT_FOUND')
        workflowGraph.removeLink(id)
        if (workflowGraph.links.has(id)) throw new Error('DISCONNECT_FAILED')
        return { removed_link_id: id }
      }
      default: throw new Error('UNKNOWN_EDIT')
    }
  }
}

export function applyEdits(graph: Graph, operation: string, args: Args) {
  const preparedNodes = new Map<Args, LGraphNode>()
  const edit = createWorkflowEditHandler(graph, preparedNodes)
  if (operation !== 'edit_workflow') return { ok: true, data: edit(operation, args) }
  if (!Array.isArray(args.operations)) throw new Error('INVALID_BATCH')
  const completed = []
  const nodes = new Map<unknown, LGraphNode>(graph.nodes.map(node => [Number(node.id), node]))
  const occupiedInputs = new Set(graph.nodes.flatMap(node => (node.inputs ?? []).filter(inputPort => inputPort.link != null)))
  const links = new Map([...graph.links.values()].map(link => [Number(link.id), link]))
  const releaseLink = (linkId: number) => {
    const link = required(links.get(linkId), 'LINK_NOT_FOUND')
    const inputPort = nodes.get(Number(link.target_id))?.inputs[link.target_slot]
    if (inputPort) occupiedInputs.delete(inputPort)
    links.delete(linkId)
  }
  let failedIndex = 0
  try {
    for (const batchEdit of args.operations) {
      if (!isRecord(batchEdit)) throw new Error('INVALID_EDIT')
      if (batchEdit.op === 'add_node') {
        if (batchEdit.ref && nodes.has(batchEdit.ref)) throw new Error('DUPLICATE_REF')
        const node = required(window.LiteGraph?.createNode(registered(batchEdit.type)), 'NODE_CREATION_FAILED')
        applyWorkflowNodeChanges(node, batchEdit, true)
        preparedNodes.set(batchEdit, node)
        if (batchEdit.ref) nodes.set(batchEdit.ref, node)
      } else if (batchEdit.op === 'connect') {
        if (!Array.isArray(batchEdit.from) || !Array.isArray(batchEdit.to)) throw new Error('INVALID_SLOT')
        const sourceNode = required(nodes.get(batchEdit.from[0]), 'NODE_NOT_FOUND')
        const targetNode = required(nodes.get(batchEdit.to[0]), 'NODE_NOT_FOUND')
        const inputPort = required(targetNode.inputs[batchEdit.to[1]], 'INVALID_SLOT')
        const outputPort = required(sourceNode.outputs[batchEdit.from[1]], 'INVALID_SLOT')
        if (window.LiteGraph?.isValidConnection?.(outputPort.type, inputPort.type) === false) throw new Error('INVALID_SLOT_TYPE')
        if (occupiedInputs.has(inputPort)) throw new Error('INPUT_OCCUPIED')
        occupiedInputs.add(inputPort)
      } else if (batchEdit.op === 'disconnect') {
        releaseLink(Number(batchEdit.link_id))
      } else {
        const node = required(nodes.get(batchEdit.node_id), 'NODE_NOT_FOUND')
        if (batchEdit.op === 'update_node') applyWorkflowNodeChanges(node, batchEdit, true)
        else if (batchEdit.op === 'delete_node') {
          nodes.delete(batchEdit.node_id)
          for (const [linkId, link] of links) {
            if (Number(link.origin_id) === Number(node.id) || Number(link.target_id) === Number(node.id)) releaseLink(linkId)
          }
        } else throw new Error('UNKNOWN_EDIT')
      }
      failedIndex++
    }
    failedIndex = 0
    for (const batchEdit of args.operations) {
      completed.push(edit(String(batchEdit.op), batchEdit))
      failedIndex++
    }
    return { ok: true, data: { completed } }
  } catch (error) {
    return { ok: false, error: message(error), data: { completed, failed_index: failedIndex } }
  }
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : 'HOST_ERROR'
}
