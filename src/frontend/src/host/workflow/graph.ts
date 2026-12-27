import { available } from '@/api/software'
import { writeParameter } from '../widgets/parameters'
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

export function registerFrameCatalog(nodeType: string, previewMarker: unknown) {
  frameCatalogByType.delete(nodeType)
  const componentLayout = Array.isArray(previewMarker) && isRecord(previewMarker[1]) && previewMarker[1].astrophoto_components
  const frameDefinition = isRecord(componentLayout) && componentLayout.frameCatalog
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
      return { type, inputs: editable, outputs }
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
    }
  })
  return { total: types.length, types: matchedNodeTypes, nodes }
}

export function point(value: unknown): [number, number] {
  if (!Array.isArray(value) || value.length !== 2 || !value.every(Number.isFinite)) throw new Error('INVALID_POINT')
  return [value[0], value[1]]
}

function configure(node: LGraphNode, args: Args) {
  const entries = Object.entries(isRecord(args.parameters) ? args.parameters : {})
  const changes = entries.map(([name, value]) => {
    const widget = required(node.widgets?.find(w => w.name === name), 'UNKNOWN_WIDGET: ' + name)
    if (widget.serialize === false || name === 'astrophoto_canvas_id' || name === 'astrophoto_preview')
      throw new Error('INVALID_WIDGET: ' + name)
    if (!(typeof value === 'string' || typeof value === 'boolean' || typeof value === 'number')
      || (widget.value != null && typeof value !== typeof widget.value)) throw new Error('INVALID_WIDGET: ' + name)
    const options = widget.options
    if (Array.isArray(options?.values) && !options.values.includes(value)
      || typeof value === 'number' && (value < (options?.min ?? -Infinity) || value > (options?.max ?? Infinity)))
      throw new Error('INVALID_WIDGET: ' + name)
    return { widget, value }
  })
  if (typeof args.title === 'string') node.title = args.title
  if (args.position) node.pos = point(args.position)
  if (args.size) node.setSize(point(args.size))
  for (const { widget, value } of changes) {
    writeParameter(node, widget, value)
  }
}

function snapshot(node: LGraphNode) {
  return { node_id: Number(node.id), node: node.serialize(),
    parameters: Object.fromEntries((node.widgets ?? []).filter(w => w.serialize !== false).map(w => [w.name, w.value])) }
}

function edits(graph: Graph) {
  const refs = new Map<string, LGraphNode>()
  function find(id: unknown) {
    const native = typeof id === 'number' ? id : refs.get(String(id))?.id
    // LiteGraph stores string IDs in memory and serializes numeric IDs to JSON.
    return required(graph.nodes.find(node => Number(node.id) === Number(native)), 'NODE_NOT_FOUND')
  }
  return (operation: string, args: Args) => {
    switch (operation) {
      case 'add_node': {
        const ref = typeof args.ref === 'string' ? args.ref : undefined
        if (ref && refs.has(ref)) throw new Error('DUPLICATE_REF')
        const node = required(window.LiteGraph?.createNode(registered(args.type)), 'NODE_CREATION_FAILED')
        configure(node, args)
        graph.add(node)
        if (ref) refs.set(ref, node)
        return snapshot(required(graph.getNodeById(node.id), 'NODE_NOT_FOUND'))
      }
      case 'update_node': {
        const node = find(args.node_id)
        configure(node, args)
        return snapshot(node)
      }
      case 'delete_node': {
        const node = find(args.node_id)
        const id = node.id
        graph.remove(node)
        if (graph.getNodeById(id)) throw new Error('REMOVE_FAILED')
        return { removed_node_id: Number(id) }
      }
      case 'connect_nodes':
      case 'connect': {
        const [a, output] = Array.isArray(args.from) ? args.from : [args.source_node_id, args.source_slot]
        const [b, input] = Array.isArray(args.to) ? args.to : [args.target_node_id, args.target_slot]
        const source = find(a)
        const target = find(b)
        if (!source.outputs[output] || !target.inputs[input]) throw new Error('INVALID_SLOT')
        if (target.inputs[input].link != null) throw new Error('INPUT_OCCUPIED')
        const link = required(source.connect(output, target, input), 'CONNECT_FAILED')
        return { link_id: Number(link.id), link: link.serialize() }
      }
      case 'disconnect_nodes':
      case 'disconnect': {
        const id = required([...graph.links.keys()].find(key => Number(key) === args.link_id), 'LINK_NOT_FOUND')
        graph.removeLink(id)
        if (graph.links.has(id)) throw new Error('DISCONNECT_FAILED')
        return { removed_link_id: id }
      }
      default: throw new Error('UNKNOWN_EDIT')
    }
  }
}

export function applyEdits(graph: Graph, operation: string, args: Args) {
  const edit = edits(graph)
  if (operation !== 'edit_workflow') return { ok: true, data: edit(operation, args) }
  if (!Array.isArray(args.operations)) throw new Error('INVALID_BATCH')
  const completed = []
  try {
    for (const item of args.operations) {
      if (!isRecord(item)) throw new Error('INVALID_EDIT')
      completed.push(edit(String(item.op), item))
    }
    return { ok: true, data: { completed } }
  } catch (error) {
    return { ok: false, error: message(error), data: { completed, failed_index: completed.length } }
  }
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : 'HOST_ERROR'
}
