import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { resourceControls, type Definition } from '@/contracts/nodeEditor'

export const viewName = 'astrophoto_view'
export const viewType = 'ASTROPHOTO_VIEW'

export function needsView(definition: Definition) {
  return definition.viewers.length > 0 || definition.controls.some(field => resourceControls.includes(field.kind))
}

const containers = new WeakMap<LGraphNode, ReturnType<typeof createContainer>>()

function createContainer(node: LGraphNode, name: string) {
  const element = document.createElement('div')
  element.className = 'astrophoto-ui ap-declared-node'
  let height = 44
  const widget = node.addDOMWidget(name, 'astrophoto-view', element, {
    serialize: false, socketless: true, hideOnZoom: false,
    getMinHeight: () => height, getMaxHeight: () => height,
  })
  widget.serialize = false
  widget.options.serialize = false
  widget.options.socketless = true
  function observe(refreshing: () => boolean) {
    const observer = new ResizeObserver(([entry]) => {
      const next = Math.ceil(entry.contentRect.height) + 8
      if (next <= 8 || next === height || !node.graph) return
      // A transient loading row must not become a separate undoable graph resize.
      if (next < height && refreshing()) return
      height = next
      node.setSize([node.size[0], node.computeSize()[1]])
    })
    observer.observe(element.firstElementChild ?? element)
    return observer
  }
  return { widget, element, observe }
}

// Construction can precede later inputs. Bind only when nodeCreated fires.
export function createViewWidget(node: LGraphNode, name: string) {
  const container = createContainer(node, name)
  containers.set(node, container)
  return { widget: container.widget }
}

export function takeContainer(node: LGraphNode) {
  const container = containers.get(node)
  containers.delete(node)
  return container
}
