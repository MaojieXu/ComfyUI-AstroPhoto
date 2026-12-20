import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'

type Widget = NonNullable<LGraphNode['widgets']>[number]

export function writeParameter(node: LGraphNode, widget: Widget, value: Widget['value']) {
  const previous = widget.value
  if (Object.is(previous, value)) return
  widget.value = value
  widget.callback?.(value, window.app?.canvas, node, node.pos)
  node.onWidgetChanged?.(widget.name, widget.value, previous, widget)
}
