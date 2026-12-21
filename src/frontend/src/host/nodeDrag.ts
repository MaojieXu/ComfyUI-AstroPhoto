import { available } from '@/api/software'
import { onDeactivated, onScopeDispose, shallowRef } from 'vue'

// Adapted from Comfy-Org/ComfyUI_frontend c62d747 (GPL-3.0):
// useNodePreviewAndDrag, useNodeDragToCanvas and litegraphService.addNodeOnGraph.
const nodeMime = 'application/x-comfy-node'

type NodeDragItem = { id: string; title: string; source?: string }

export function useNodeDrag(failed: () => void) {
  const preview = shallowRef<{ id: string; title: string; x: number; y: number }>()
  let drag: AbortController | undefined
  const cancel = () => drag?.abort()
  onScopeDispose(cancel)
  onDeactivated(cancel)

  function start(event: DragEvent, item: NodeDragItem) {
    cancel()
    drag = startNodeDrag(event, item, failed)
    if (!drag) return
    preview.value = { id: item.id, title: item.title, x: event.clientX, y: event.clientY }
    drag.signal.addEventListener('abort', () => { preview.value = undefined }, { once: true })
  }

  return { start, cancel, preview }
}

function startNodeDrag(event: DragEvent, { id, title, source }: NodeDragItem, failed: () => void) {
  const transfer = event.dataTransfer
  const app = window.app
  if (!transfer || !app?.isGraphReady || !app.canvas.graph || app.canvas.state.readOnly || app.canvas.selectOnly) {
    event.preventDefault()
    return
  }
  transfer.effectAllowed = 'copy'
  transfer.setData(nodeMime, id)
  // Suppress the browser's duplicate tree-row image, as in useNodePreviewAndDrag.
  const blank = document.createElement('div')
  blank.style.cssText = 'position:absolute;left:-9999px;top:-9999px;width:1px;height:1px'
  document.body.append(blank)
  transfer.setDragImage(blank, 0, 0)
  requestAnimationFrame(() => blank.remove())
  const canvas = app.canvas
  const graph = canvas.graph
  const controller = new AbortController()
  const cancel = () => controller.abort()
  const options = { capture: true, signal: controller.signal }
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') cancel()
  }, options)
  window.addEventListener('blur', cancel, { signal: controller.signal })

  function overCanvas(e: DragEvent) {
    if (canvas.graph !== graph || canvas.state.readOnly || canvas.selectOnly) return false
    const rect = canvas.canvas.getBoundingClientRect()
    return e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom
      && e.target instanceof Element && (e.target === canvas.canvas ||
        !!e.target.closest('#graph-canvas-container [data-testid="transform-pane"] .lg-node'))
  }

  // Only accept this sidebar's native drag. A cancelled dragend never inserts a node.
  document.addEventListener('dragover', e => {
    if (!overCanvas(e)) return
    e.preventDefault()
    if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy'
  }, options)
  document.addEventListener('drop', e => {
    cancel()
    if (!overCanvas(e) || e.dataTransfer?.getData(nodeMime) !== id) return
    e.preventDefault()
    e.stopPropagation()
    if (!available(id)) return failed()
    const pos = canvas.convertEventToCanvasOffset(e)
    const node = window.LiteGraph?.createNode(id, title, { pos })
    if (!node || !graph) return failed()
    if (source !== undefined) {
      const widget = node.widgets?.find(item => item.name === 'source')
      if (!widget) return failed()
      widget.value = source
    }
    graph.add(node)
    canvas.selectItems([node])
    // Native drag completion does not fire the host's mouseup history listener.
    app.extensionManager.workflow.activeWorkflow?.changeTracker.captureCanvasState()
    canvas.canvas.focus({ preventScroll: true })
  }, options)
  document.addEventListener('dragend', cancel, options)
  return controller
}
