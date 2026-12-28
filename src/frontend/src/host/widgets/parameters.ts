import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { isResettable, type Control } from '@/contracts/nodeEditor'
import type { bindNodeWidgets } from './bindings'

type Widget = NonNullable<LGraphNode['widgets']>[number]

export function writeParameter(node: LGraphNode, widget: Widget, value: Widget['value']) {
  const previous = widget.value
  if (Object.is(previous, value)) return
  widget.value = value
  widget.callback?.(value, window.app?.canvas, node, node.pos)
  node.onWidgetChanged?.(widget.name, widget.value, previous, widget)
}

function geometry(field: Control) {
  return field.kind === 'rect' || field.kind === 'points' || field.kind === 'regions'
}

export function parameterValue(field: Control, value: unknown): unknown {
  if (!geometry(field) || typeof value !== 'string') return value
  try { return JSON.parse(value) } catch { return null }
}

export function serializeControlValue(controlField: Control, parameterValue: unknown) {
  return geometry(controlField) || (controlField.kind === 'members' && Array.isArray(parameterValue))
    ? JSON.stringify(parameterValue) : parameterValue
}

type ParameterBindings = NonNullable<ReturnType<typeof bindNodeWidgets>>['controls']

export function parameterActions(node: LGraphNode, controls: ParameterBindings, locked: () => boolean) {
  let sliding = false
  let editing: LGraphNode['graph'] = null
  function endSlider() {
    sliding = false
    const graph = editing
    editing = null
    if (graph) { graph.afterChange(node); graph.change() }
  }
  function apply(id?: string, value?: unknown, ids?: string[]) {
    const graph = node.graph
    if (!graph || locked()) return
    let started = false
    try {
      for (const { field, widget } of controls) {
        if ((id && id !== field.id) || widget.disabled) continue
        if (!id && (!isResettable(field) || (ids && !ids.includes(field.id)))) continue
        const next = id ? value : field.default
        const serialized = serializeControlValue(field, next)
        if (serialized === undefined || Object.is(widget.value, serialized)) continue
        if (sliding && id) {
          if (!editing) { graph.beforeChange(node); editing = graph }
        } else if (!started) { graph.beforeChange(node); started = true }
        writeParameter(node, widget, serialized as typeof widget.value)
      }
    } finally {
      if (started) { graph.afterChange(node); graph.change() }
    }
  }
  return {
    write: apply, reset: (ids?: string[]) => apply(undefined, undefined, ids),
    beginSlider() { sliding = true }, endSlider,
  }
}
