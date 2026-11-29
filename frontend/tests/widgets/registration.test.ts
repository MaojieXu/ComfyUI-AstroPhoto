import { expect, test, vi } from 'vitest'
import { app, drawStroke } from '../host'

test('built widget mounts Vue and i18n on a native DOM widget', async () => {
  await import('../../../js/main.js')
  const extension = app.registerExtension.mock.calls[0][0]
  expect(extension.name).toBe('vue-basic')
  const removed = vi.fn()
  const node = {
    comfyClass: 'vue-basic', size: [100, 100], widgets: [] as any[],
    setSize(size: number[]) { this.size = size },
    addDOMWidget(name: string, type: string, element: HTMLElement, options: object) {
      document.body.append(element)
      const widget = { node: this, name, type, element, options, onRemove: removed }
      this.widgets.push(widget)
      return widget
    },
  }
  const { widget } = extension.getCustomWidgets(app).CUSTOM_VUE_COMPONENT_BASIC(node)
  extension.nodeCreated(node)
  expect(node.size).toEqual([300, 670])
  expect(node.widgets).toEqual([widget])
  expect(widget.name).toBe('custom_vue_component_basic')
  expect(widget.element.querySelector('h1').textContent).toBe('Vue Basic Example')
  expect(document.head.querySelector('link[href$="/assets/main.css"]')).not.toBeNull()
  expect(widget.element.querySelector('.toolbar button')?.getAttribute('aria-pressed')).toBe('true')
  const canvas = widget.element.querySelector('canvas')
  drawStroke(canvas)
  expect(await widget.serializeValue(node, 0)).toEqual({ image: 'threed/drawing.png [temp]' })
  expect(app.api.fetchApi).toHaveBeenCalledTimes(1)
  widget.onRemove()
  expect(removed).toHaveBeenCalledTimes(1)
  expect(widget.element.querySelector('canvas')).toBeNull()
})

test('upload error survives replacement of the same graph node and clears on removal', async () => {
  await import('../../../js/main.js?drawing-state')
  const extension = app.registerExtension.mock.calls.find(([item]) => item.name === 'vue-basic')![0]
  const graph: any = { nodes: [] }
  const createNode = () => {
    const node: any = { id: 42, comfyClass: 'vue-basic', graph: null, widgets: [],
      addDOMWidget(name: string, type: string, element: HTMLElement, options: object) {
        document.body.append(element)
        const widget = { node: this, name, type, element, options, onRemove: vi.fn() }
        this.widgets.push(widget)
        return widget
      } }
    const { widget } = extension.getCustomWidgets(app).CUSTOM_VUE_COMPONENT_BASIC(node)
    node.graph = graph
    graph.nodes = [node]
    node.onAdded(graph)
    return { node, widget }
  }
  const first = createNode()
  app.api.fetchApi.mockRejectedValueOnce(new Error('offline'))
  await expect(first.widget.serializeValue()).rejects.toThrow('Image upload failed')
  const replacement = createNode()
  first.widget.onRemove()
  await expect.poll(() => replacement.widget.element.querySelector('[role=alert]')?.textContent).toContain('Image upload failed')
  await replacement.widget.serializeValue()
  await expect.poll(() => replacement.widget.element.querySelector('[role=alert]')).toBeNull()
  app.api.fetchApi.mockRejectedValueOnce(new Error('offline again'))
  await expect(replacement.widget.serializeValue()).rejects.toThrow('Image upload failed')
  graph.nodes = []
  replacement.widget.onRemove()
  await new Promise(resolve => setTimeout(resolve, 0))
  const fresh = createNode()
  expect(fresh.widget.element.querySelector('[role=alert]')).toBeNull()
  fresh.widget.onRemove()
})
