import { isRecord } from '@/api/errors'
import { resourceControls } from '@/contracts/nodeEditor'
import type { Definition, Source, Control, Viewer } from '@/contracts/nodeEditor'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'

type Inputs = { required?: Record<string, unknown>; optional?: Record<string, unknown> }

function isSource(value: unknown): value is Source {
  return isRecord(value) && (value.direction === 'input' || value.direction === 'output')
    && typeof value.port === 'string' && Number.isInteger(value.slot) && typeof value.sequence === 'boolean'
}

function isViewer(value: unknown): value is Viewer {
  return isRecord(value) && typeof value.id === 'string' && Array.isArray(value.sources)
    && value.sources.every(isSource) && typeof value.default === 'number' && !!value.sources[value.default]
}

export function nodeDefinition(input: Inputs | undefined): Definition | undefined {
  const marker = input?.optional?.astrophoto_preview
  const layout: unknown = Array.isArray(marker) && isRecord(marker[1]) && marker[1].astrophoto_components
  if (!isRecord(layout) || !Array.isArray(layout.viewers) || !layout.viewers.every(isViewer)
    || !Array.isArray(layout.inputs) || !layout.inputs.every((key: unknown) => typeof key === 'string')
    || !Array.isArray(layout.controls)) return
  const controls: Control[] = []
  for (const item of layout.controls) {
    if (!isRecord(item) || typeof item.id !== 'string' || typeof item.kind !== 'string'
      || !['rect', 'points', 'slider', 'number', 'toggle', 'select', ...resourceControls].includes(item.kind)) return
    const field = input?.required?.[item.id]
    if (!Array.isArray(field) || !isRecord(field[1])) return
    const meta = field[1]
    const options: unknown = Array.isArray(field[0]) ? field[0] : meta.options
    controls.push({
      id: item.id, kind: item.kind as Control['kind'],
      default: item.kind === 'rect' || item.kind === 'points' ? null : meta.default,
      min: typeof meta.min === 'number' ? meta.min : undefined,
      max: typeof meta.max === 'number' ? meta.max : undefined,
      step: typeof meta.step === 'number' ? meta.step : undefined,
      options: Array.isArray(options) ? options.map(String) : undefined,
      view: typeof item.view === 'string' ? item.view : undefined,
      relativeTo: typeof item.relativeTo === 'string' ? item.relativeTo : undefined,
      cropOutput: typeof item.cropOutput === 'string' ? item.cropOutput : undefined,
    })
  }
  const dynamic = layout.dynamicInputs
  if (dynamic !== undefined && (!Array.isArray(dynamic) || !dynamic.every(key => typeof key === 'string'))) return
  return { viewers: layout.viewers, controls, inputs: layout.inputs, dynamicInputs: dynamic, importSink: layout.importSink === true,
    managedSoftware: layout.managedSoftware === true,
    batch: typeof layout.batch === 'string' ? layout.batch : undefined }
}

export function bindNodeWidgets(node: Pick<LGraphNode, 'comfyClass' | 'type' | 'widgets'>,
  definitions: ReadonlyMap<string, Definition>, scope: () => Promise<number>) {
  // ComfyUI calls nodeCreated inside the constructor, before LiteGraph assigns node.type.
  const type = node.comfyClass || node.type
  const definition = definitions.get(type)
  const widgets = node.widgets ?? []
  for (const widget of widgets) {
    if (widget.name === 'astrophoto_canvas_id') {
      widget.hidden = true
      widget.serialize = false
      widget.serializeValue = scope
    } else if (definition && ['astrophoto_preview', 'astrophoto_readonly', 'astrophoto_frame'].includes(widget.name)) {
      widget.hidden = true
      widget.serialize = false
      const value = widget.name === 'astrophoto_frame' ? -1 : false
      widget.serializeValue = () => value
    }
  }
  if (!definition) return
  const controls = definition.controls.flatMap(field => {
    const widget = widgets.find(item => item.name === field.id)
    if (!widget) return []
    if (field.kind === 'rect' || field.kind === 'points' || resourceControls.includes(field.kind)) {
      // The component edits the same value that the native widget persists.
      widget.hidden = true
      widget.computeSize = () => [0, 0]
    }
    return [{ field, widget }]
  })
  return { type, definition, controls }
}
