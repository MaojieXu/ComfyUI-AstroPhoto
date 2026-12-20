import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { afterEach, expect, it, vi } from 'vitest'
import { nextTick } from 'vue'
import NodeView from '@/features/nodeEditor/NodeView.vue'
import { mountNode } from '@/host/nodeWidgets'
import type { Host } from '@/host/types'

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
  document.body.replaceChildren()
  vi.useRealTimers()
})

it('binds Vue native callbacks once, debounces edits and detaches on removal', async () => {
  vi.useFakeTimers()
  const callback = vi.fn()
  const field = { name: 'factor', value: 2, callback }
  const view = { onRemove: vi.fn() }
  const node = {
    type: 'Multiply', id: 2, size: [200, 100], outputs: [{ name: 'image' }],
    widgets: [field, { name: 'astrophoto_preview' }],
    getOutputNodes: () => [], computeSize: () => [280, 300], setSize: vi.fn(),
    addDOMWidget: vi.fn((_name, _type, element) => { document.body.append(element); return view }),
  } as unknown as LGraphNode
  const host = { api: new EventTarget(), ui: { settings: new EventTarget() },
    extensionManager: { setting: { get: () => 'en' }, workflow: {} } } as unknown as Host
  const setup = () => mountNode(NodeView, host, node, vi.fn(), new Map())
  setup()
  setup()
  expect(node.addDOMWidget).toHaveBeenCalledTimes(1)
  document.querySelector('input')!.click()
  await nextTick()
  const before = vi.getTimerCount()
  field.callback()
  field.callback()
  expect(callback).toHaveBeenCalledTimes(2)
  expect(vi.getTimerCount()).toBe(before + 1)
  view.onRemove()
  expect(field.callback).toBe(callback)
  expect(vi.getTimerCount()).toBe(before)
  expect(document.querySelector('button')).toBeNull()
})

function mountFixture() {
  const graph = { isRootGraph: true, getNodeById: (id: number) => nodes.get(id) }
  const nodes = new Map<number, LGraphNode>()
  const scope = vi.fn(async () => 1)
  const graphToPrompt = vi.fn(async () => ({ output: {
    '1': { class_type: 'Source', inputs: {} },
    '2': { class_type: 'Multiply', inputs: { image: ['1', 0] } },
  } }))
  vi.stubGlobal('app', { graphToPrompt })
  const fetchApi = vi.fn(async (path: string) => {
    if (path === '/prompt') return Response.json({ prompt_id: 'job' })
    const target = { png: ['AA=='], size: ['16×16'], generation: [1], kind: ['preview'] }
    return Response.json({ job: { outputs: { astrophoto_preview_target: target } } })
  })
  const host = { api: Object.assign(new EventTarget(), { fetchApi }), ui: { settings: new EventTarget() },
    extensionManager: { setting: { get: () => 'zh' }, workflow: {} }, rootGraphOrUndefined: graph } as unknown as Host
  function add(id: number, children: object[]) {
    const field = { name: 'factor', value: 2, callback: vi.fn() }
    const view = { onRemove: vi.fn() }
    const node = {
      type: id === 1 ? 'Source' : 'Multiply', id, graph, size: [200, 100], outputs: [{ name: 'image' }],
      widgets: [field, { name: 'astrophoto_preview' }], getOutputNodes: () => children,
      computeSize: () => [280, 300], setSize: vi.fn(),
      addDOMWidget: (_name: string, _type: string, element: HTMLElement) => { document.body.append(element); return view },
    } as unknown as LGraphNode
    nodes.set(id, node)
    mountNode(NodeView, host, node, scope, new Map([['Source', [0]], ['Multiply', [0]]]))
    return { node, field, view }
  }
  return { add, scope, graphToPrompt, fetchApi }
}

it('invalidates through virtual reroutes and schedules each reachable SDK node once', async () => {
  vi.useFakeTimers()
  const { add, graphToPrompt } = mountFixture()
  const downstream = add(2, [])
  const virtual = { isVirtualNode: true, outputs: [{}], getOutputNodes: () => [downstream.node] }
  const upstream = add(1, [virtual, virtual])
  document.querySelector('button')!.click()
  await vi.advanceTimersByTimeAsync(100)
  expect(document.querySelector('img')).toBeTruthy()
  upstream.field.callback()
  await vi.advanceTimersByTimeAsync(400)
  expect(document.querySelector('img')).toBeNull()
  expect(graphToPrompt).toHaveBeenCalledTimes(1)
  document.querySelector('input')!.click()
  upstream.field.callback()
  await vi.advanceTimersByTimeAsync(400)
  expect(graphToPrompt).toHaveBeenCalledTimes(3)
  expect(document.querySelectorAll('img')).toHaveLength(2)
  upstream.view.onRemove()
  downstream.view.onRemove()
})

it('explains unavailable subgraph preview even when added after mounting', async () => {
  vi.useFakeTimers()
  const { add, scope } = mountFixture()
  const { node, field, view } = add(1, [])
  node.onAdded?.({ isRootGraph: false } as NonNullable<LGraphNode['graph']>)
  await nextTick()
  expect(document.querySelector('button')!.disabled).toBe(true)
  expect(document.body.textContent).toContain('子图内暂不支持预览')
  document.querySelector('input')!.click()
  field.callback()
  await vi.advanceTimersByTimeAsync(400)
  expect(scope).not.toHaveBeenCalled()
  view.onRemove()
})
