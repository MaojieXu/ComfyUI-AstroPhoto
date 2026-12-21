import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { isResettable, type Control } from '@/contracts/nodeEditor'

type Widget = NonNullable<LGraphNode['widgets']>[number]

export function writeParameter(node: LGraphNode, widget: Widget, value: Widget['value']) {
  const previous = widget.value
  if (Object.is(previous, value)) return
  widget.value = value
  widget.callback?.(value, window.app?.canvas, node, node.pos)
  node.onWidgetChanged?.(widget.name, widget.value, previous, widget)
}

function geometry(field: Control) {
  return field.kind === 'rect' || field.kind === 'points'
}

export function parameterValue(field: Control, value: unknown): unknown {
  if (!geometry(field) || typeof value !== 'string') return value
  try { return JSON.parse(value) } catch { return null }
}

export function parameterActions(node: LGraphNode, controls: { field: Control; widget: Widget }[], locked: () => boolean) {
  function apply(id?: string, value?: unknown) {
    const graph = node.graph
    if (!graph || locked()) return
    let started = false
    try {
      for (const { field, widget } of controls) {
        if ((id && id !== field.id) || widget.disabled) continue
        if (!id && !isResettable(field)) continue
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
  return { write: apply, reset: () => apply() }
}
