import type { Control, Definition } from '@/contracts/nodeEditor'
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types'
import { afterEach, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'
import { createApiClient } from '@/api/client'
import NodeView from '@/features/nodeEditor/NodeView.vue'
import { parameterActions } from '@/host/widgets/parameters'
import { bindReceipts, invalidateNodePreviews, mountNode, restoreViews } from '@/host/widgets/mount'
import { createViewWidget, takeContainer, viewName } from '@/host/widgets/registration'
import type { Host } from '@/host/types'
import { readyStatus } from '../../tests/support/runtimeFixtures'
import { registerExtension } from './registerExtension'

const definitions = new Map<string, Definition>(['Source', 'Multiply'].map(type => [type, {
  inputs: type === 'Source' ? [] : ['image'],
  viewers: [{ id: '0', default: 0, sources: [{ direction: 'output', port: 'image', slot: 0, sequence: false }] }],
  controls: [{ id: 'factor', kind: 'number', default: 2 }],
}]))
const read = async () => ({
  buffer: new ArrayBuffer(16 * 16 * 2),
  headers: new Headers({
    'Content-Type': 'application/octet-stream',
    'X-AstroPhoto-Pixel-Format': 'uint16le',
    'X-AstroPhoto-Width': '16', 'X-AstroPhoto-Height': '16', 'X-AstroPhoto-Channels': '1',
    'X-AstroPhoto-Original-Width': '32', 'X-AstroPhoto-Original-Height': '32',
  }),
})

afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
  document.body.replaceChildren()
  vi.useRealTimers()
})

it('does not commit a loading placeholder as a graph resize between two previews', () => {
  let measure!: (height: number) => void
  vi.stubGlobal('ResizeObserver', class {
    constructor(callback: (entries: { contentRect: { height: number } }[]) => void) {
      measure = height => callback([{ contentRect: { height } }])
    }
    observe() {}
    disconnect() {}
  })
  const node = {
    graph: {}, size: [280, 140], setSize: vi.fn(), computeSize: () => [280, 300],
    addDOMWidget: () => ({ options: {} }),
  } as unknown as LGraphNode
  createViewWidget(node, viewName)
  let refreshing = false
  const observer = takeContainer(node)!.observe(() => refreshing)
  measure(300)
  refreshing = true
  measure(80)
  refreshing = false
  measure(300)
  expect(node.setSize).toHaveBeenCalledOnce()
  measure(36)
  expect(node.setSize).toHaveBeenCalledTimes(2)
  observer.disconnect()
})

it('binds Vue native callbacks once, debounces edits and detaches on removal', async () => {
  vi.useFakeTimers()
  const callback = vi.fn()
  const field = { name: 'factor', value: 2, callback }
  const view = { options: {}, onRemove: vi.fn() }
  const node = {
    type: 'Multiply', title: 'Multiply', id: 2, size: [200, 100], outputs: [{ name: 'image' }],
    widgets: [field, { name: 'astrophoto_preview' }],
    getOutputNodes: () => [], computeSize: () => [280, 300], setSize: vi.fn(),
    addDOMWidget: vi.fn((_name, _type, element) => { document.body.append(element); return view }),
  } as unknown as LGraphNode
  const host = { api: new EventTarget(), ui: { settings: new EventTarget() },
    extensionManager: {
      setting: { get: (id: string) => id === 'Comfy.Locale' ? 'en' : undefined }, workflow: {},
    } } as unknown as Host
  const setup = () => mountNode(NodeView, host, node, vi.fn(), definitions, read)
  const { widget } = createViewWidget(node, viewName)
  expect(widget).toMatchObject({ serialize: false, options: { serialize: false, socketless: true } })
  expect(document.querySelector('button.preview-toggle')).toBeNull()
  setup()
  setup()
  expect(node.addDOMWidget).toHaveBeenCalledTimes(1)
  expect(document.querySelector('[role="switch"]')).toBeNull()
  expect(document.querySelector('button.preview-toggle')).toBeTruthy()
  expect(document.querySelector<HTMLButtonElement>('[aria-label="Reset all parameters"]')!.disabled).toBe(true)
  const before = vi.getTimerCount()
  field.callback()
  field.callback()
  expect(callback).toHaveBeenCalledTimes(2)
  expect(vi.getTimerCount()).toBe(before)
  view.onRemove()
  expect(field.callback).toBe(callback)
  expect(vi.getTimerCount()).toBe(before)
  expect(document.querySelector('button')).toBeNull()
})

function mountFixture(extra: (Control & { value: unknown; disabled?: boolean })[] = []) {
  const graph = { isRootGraph: true, getNodeById: (id: number) => nodes.get(Number(id)),
    beforeChange: vi.fn(), afterChange: vi.fn(), change: vi.fn() }
  const nodes = new Map<number, LGraphNode>()
  const scope = vi.fn(async () => 1)
  const graphToPrompt = vi.fn(async () => ({ output: {
    '1': { class_type: 'Source', inputs: { factor: nodes.get(1)?.widgets?.[0].value } },
    '2': { class_type: 'Multiply', inputs: { image: ['1', 0] } },
  } }))
  vi.stubGlobal('app', { graphToPrompt })
  const events = new EventTarget()
  const fetchApi = vi.fn(async (path: string) => {
    if (path === '/prompt') {
      events.dispatchEvent(new CustomEvent('status', { detail: { exec_info: { queue_remaining: 0 } } }))
      return Response.json({ prompt_id: 'job' })
    }
    const output = (node_id: string, type: string) => ({ astrophoto_result: [{
      canvas_id: 1, node_id, type, generation: 1, kind: 'preview', trial: true,
      parameters: node_id === '1' ? { factor: nodes.get(1)?.widgets?.[0].value } : {},
      parents: {}, ports: [{ id: 'image', sequence: false, count: 1 }],
    }] })
    return Response.json({ job: { outputs: {
      astrophoto_preview_target: { generation: [1] }, '1': output('1', 'Source'), '2': output('2', 'Multiply'),
    } } })
  })
  const autoPreview = ref(false)
  const settings = new EventTarget()
  const setting = { get: (id: string) => id === 'Comfy.Locale' ? 'zh' : undefined }
  const api = Object.assign(events, {
    fetchApi,
    addCustomEventListener: (type: string, callback: ((event: CustomEvent<unknown>) => void) | null) =>
      events.addEventListener(type, callback as EventListener | null),
    removeCustomEventListener: (type: string, callback: ((event: CustomEvent<unknown>) => void) | null) =>
      events.removeEventListener(type, callback as EventListener | null),
  })
  const tabs: { id: string }[] = []
  const host = {
    api, ui: { settings }, registerExtension: vi.fn(),
    extensionManager: {
      setting, workflow: {}, getSidebarTabs: () => tabs, registerSidebarTab: (tab: { id: string }) => tabs.push(tab),
      toast: { info: vi.fn(), error: vi.fn() }, dialog: { confirm: vi.fn() },
    },
    rootGraphOrUndefined: graph,
  } as unknown as Host
  function add(id: number, children: object[]) {
    const field = { name: 'factor', value: 2, hidden: false, serialize: true, options: {}, callback: vi.fn() }
    const view = { options: {}, onRemove: vi.fn() }
    const raw = {
      type: id === 1 ? 'Source' : 'Multiply', title: 'Fixture', id, graph, size: [200, 100], outputs: [{ name: 'image' }],
      widgets: [field, ...extra.map(item => ({
        name: item.id, value: item.value, disabled: item.disabled, hidden: false, serialize: true, options: {},
      })), { name: 'astrophoto_preview' }],
      getOutputNodes: () => children, showAdvanced: false,
      computeSize: () => [280, 300], setSize: vi.fn(), setDirtyCanvas: vi.fn(), toggleAdvanced: vi.fn(),
      addDOMWidget: (_name: string, _type: string, element: HTMLElement) => { document.body.append(element); return view },
    }
    raw.toggleAdvanced.mockImplementation(() => { raw.showAdvanced = !raw.showAdvanced })
    const node = raw as unknown as LGraphNode
    nodes.set(id, node)
    const layout = new Map(definitions)
    const spec = definitions.get(node.type)!
    layout.set(node.type, { ...spec, controls: [...spec.controls, ...extra] })
    createViewWidget(node, viewName)
    mountNode(NodeView, host, node, scope, layout, read, undefined, autoPreview)
    return { node, field, view }
  }
  return {
    add, nodes, scope, graphToPrompt, fetchApi, graph, host,
    setAutoPreview(value: boolean) {
      autoPreview.value = value
    },
  }
}

it.each([false, true])('resets edited fields in one graph change with automatic preview %s', async automatic => {
  vi.useFakeTimers()
  const { add, graph, graphToPrompt, fetchApi, setAutoPreview } = mountFixture([
    { id: 'black_point', kind: 'slider', default: 0, value: .0137 },
    { id: 'midtone', kind: 'slider', default: .5, value: .41 },
    { id: 'area', kind: 'rect', default: null, value: '[1,2,3,4]' },
    { id: 'samples', kind: 'points', default: null, value: '[[1,2]]' },
    { id: 'windows', kind: 'regions', default: null, value: '[{"x":1,"y":2,"width":3,"height":4}]' },
    { id: 'source', kind: 'file-source', default: '', value: 'asset:library:37' },
    { id: 'locked', kind: 'toggle', default: false, value: true, disabled: true },
  ])
  const { node, field, view } = add(1, [])
  const reset = document.querySelector<HTMLButtonElement>('[aria-label="重置全部参数"]')!
  expect(reset.title).toBe('重置全部参数')
  expect(reset.disabled).toBe(false)
  field.value = 9
  field.callback()
  document.querySelector<HTMLButtonElement>('button.preview-toggle')!.click()
  await vi.advanceTimersByTimeAsync(100)
  graphToPrompt.mockClear()
  fetchApi.mockClear()
  setAutoPreview(automatic)
  reset.click()
  await vi.advanceTimersByTimeAsync(450)
  expect(node.widgets!.slice(0, 8).map(w => w.value)).toEqual([2, 0, .5, 'null', 'null', 'null', 'asset:library:37', true])
  expect(reset.disabled).toBe(true)
  reset.click()
  expect(graph.beforeChange).toHaveBeenCalledExactlyOnceWith(node)
  expect(graph.afterChange).toHaveBeenCalledExactlyOnceWith(node)
  expect(graph.change).toHaveBeenCalledOnce()
  expect(graphToPrompt).toHaveBeenCalledTimes(automatic ? 1 : 0)
  expect(fetchApi.mock.calls.filter(([path]) => path === '/prompt')).toHaveLength(automatic ? 1 : 0)
  if (!automatic) expect(document.body.textContent).toContain('预览已过期')
  view.onRemove()
})

it('shares reset state with the inspector and resets while collapsed', async () => {
  vi.useFakeTimers()
  const { add } = mountFixture()
  const { field, view } = add(1, [])
  const reset = document.querySelector<HTMLButtonElement>('.reset-parameters')!
  expect(reset.disabled).toBe(true)
  field.value = 4
  field.callback()
  await nextTick()
  reset.click()
  expect(field.value).toBe(2)
  expect(document.querySelector('.preview-content')).toBeNull()
  document.querySelector<HTMLButtonElement>('button.preview-toggle')!.click()
  await vi.advanceTimersByTimeAsync(100)
  document.querySelector<HTMLButtonElement>('[aria-label="打开检查器"]')!.click()
  await nextTick()
  const inspector = document.querySelector<HTMLButtonElement>('dialog .parameters button')!
  expect(inspector.disabled).toBe(true)
  field.value = 7
  field.callback()
  await nextTick()
  expect(inspector.disabled).toBe(false)
  inspector.click()
  await nextTick()
  expect(field.value).toBe(2)
  expect(reset.disabled && inspector.disabled).toBe(true)
  view.onRemove()
})

it('folds advanced native widgets on the canvas while hidden values keep serialization and reset', async () => {
  const { add } = mountFixture([
    { id: 'offset', kind: 'number', default: 0, value: 1, advanced: true },
    { id: 'mode', kind: 'select', options: ['auto', 'manual'], default: 'auto', value: 'auto' },
    { id: 'bound', kind: 'number', default: 5, value: 6,
      visibleWhen: { field: 'mode', values: ['manual'] } },
  ])
  const { node, view } = add(1, [])
  const widget = (name: string) => node.widgets!.find(item => item.name === name)!
  const offset = widget('offset')
  const mode = widget('mode')
  const bound = widget('bound')
  const setSize = vi.mocked(node.setSize)
  const dirty = vi.mocked(node.setDirtyCanvas)
  expect(node.showAdvanced).toBe(false)
  expect(offset).toMatchObject({ advanced: true, hidden: false, serialize: true, value: 1 })
  expect(bound).toMatchObject({ hidden: true, serialize: true, value: 6 })

  const toggle = document.querySelector<HTMLButtonElement>('button.advanced-toggle')!
  expect(toggle.textContent).toContain('高级参数')
  expect(toggle.getAttribute('aria-expanded')).toBe('false')
  setSize.mockClear()
  dirty.mockClear()
  toggle.click()
  await nextTick()
  expect(node.toggleAdvanced).toHaveBeenCalledOnce()
  expect(node.showAdvanced).toBe(true)
  expect(setSize).toHaveBeenCalled()
  expect(dirty).toHaveBeenCalled()
  expect(document.querySelector('button.advanced-toggle')!.getAttribute('aria-expanded')).toBe('true')
  document.querySelector<HTMLButtonElement>('button.advanced-toggle')!.click()
  await nextTick()
  expect(node.showAdvanced).toBe(false)
  expect(document.querySelector('button.advanced-toggle')!.getAttribute('aria-expanded')).toBe('false')

  setSize.mockClear()
  dirty.mockClear()
  mode.value = 'manual'
  mode.callback?.('manual')
  await nextTick()
  expect(bound.hidden).toBe(false)
  expect(setSize).toHaveBeenCalled()
  expect(dirty).toHaveBeenCalled()
  offset.value = 3
  offset.callback?.(3)
  bound.value = 7
  bound.callback?.(7)
  mode.value = 'auto'
  mode.callback?.('auto')
  await nextTick()
  expect(bound.hidden).toBe(true)
  expect(offset.hidden).toBe(false)

  const reset = document.querySelector<HTMLButtonElement>('.reset-parameters')!
  expect(reset.disabled).toBe(false)
  reset.click()
  await nextTick()
  expect(offset.value).toBe(0)
  expect(bound.value).toBe(5)
  expect(offset).toMatchObject({ advanced: true, hidden: false, serialize: true })
  expect(bound).toMatchObject({ hidden: true, serialize: true })
  view.onRemove()
})

it('invalidates through virtual reroutes and schedules each reachable SDK node once', async () => {
  vi.useFakeTimers()
  const { add, graphToPrompt, setAutoPreview } = mountFixture()
  const downstream = add(2, [])
  const virtual = { isVirtualNode: true, outputs: [{}], getOutputNodes: () => [downstream.node] }
  const upstream = add(1, [virtual, virtual])
  document.querySelector<HTMLButtonElement>('button.preview-toggle')!.click()
  await vi.advanceTimersByTimeAsync(100)
  expect(document.querySelector('canvas')).toBeTruthy()
  upstream.field.callback()
  await vi.advanceTimersByTimeAsync(400)
  expect(document.querySelector('canvas')).toBeNull()
  expect(graphToPrompt).toHaveBeenCalledTimes(1)
  document.querySelectorAll<HTMLButtonElement>('button.preview-toggle')[1].click()
  await vi.advanceTimersByTimeAsync(100)
  expect(graphToPrompt).toHaveBeenCalledTimes(2)
  setAutoPreview(true)
  upstream.field.callback()
  await vi.advanceTimersByTimeAsync(400)
  expect(graphToPrompt).toHaveBeenCalledTimes(4)
  expect(document.querySelectorAll('canvas')).toHaveLength(2)
  upstream.view.onRemove()
  downstream.view.onRemove()
})

it('explains unavailable subgraph preview even when added after mounting', async () => {
  vi.useFakeTimers()
  const { add, scope } = mountFixture()
  const { node, field, view } = add(1, [])
  node.onAdded?.({ isRootGraph: false } as NonNullable<LGraphNode['graph']>)
  await nextTick()
  expect(document.querySelector<HTMLButtonElement>('button.preview-toggle')!.disabled).toBe(true)
  expect(document.body.textContent).toContain('子图内暂不支持预览')
  field.callback()
  await vi.advanceTimersByTimeAsync(400)
  expect(scope).not.toHaveBeenCalled()
  view.onRemove()
})

it('recomputes an open automatic preview on resolution change', async () => {
  vi.useFakeTimers()
  const { add, host, fetchApi, setAutoPreview } = mountFixture()
  const { view, node } = add(1, [])
  Object.assign(host.rootGraphOrUndefined!, { nodes: [node] })
  const prompts = () => fetchApi.mock.calls.filter(([path]) => path === '/prompt')
  const toggle = document.querySelector<HTMLButtonElement>('button.preview-toggle')!
  toggle.click()
  await vi.advanceTimersByTimeAsync(100)
  expect(prompts()).toHaveLength(1)
  setAutoPreview(true)
  invalidateNodePreviews(host)
  await vi.advanceTimersByTimeAsync(100)
  expect(prompts()).toHaveLength(2)
  view.onRemove()
})

it('revalidates mounted previews only for matching software program changes', async () => {
  vi.useFakeTimers()
  const { add, host, graphToPrompt, setAutoPreview } = mountFixture()
  const { node } = add(1, [])
  Object.assign(host.rootGraphOrUndefined!, { nodes: [node] })
  document.querySelector<HTMLButtonElement>('button.preview-toggle')!.click()
  await vi.advanceTimersByTimeAsync(100)
  expect(graphToPrompt).toHaveBeenCalledTimes(1)
  setAutoPreview(true)

  const status = readyStatus()
  let softwareLoads = 0
  const transport = async (route: string) => {
    if (route.endsWith('/status')) return Response.json(status)
    if (route === '/astrophoto/v1/software') {
      softwareLoads++
      return Response.json({ revision: softwareLoads, items: [] })
    }
    return Response.json({})
  }
  registerExtension(host, createApiClient(transport))
  const register = host.registerExtension as unknown as ReturnType<typeof vi.fn>
  const extension = register.mock.calls[0][0] as { setup(): void }
  extension.setup()
  const notify = (programChanged: boolean, runtimeId = status.runtime_id) =>
    (host.api as unknown as EventTarget).dispatchEvent(new CustomEvent('astrophoto.software', {
      detail: { runtime_id: runtimeId, program_changed: programChanged },
    }))
  const flush = async () => {
    for (let index = 0; index < 6; index++) await Promise.resolve()
  }
  await flush()
  for (let attempt = 0; attempt < 5 && softwareLoads === 0; attempt++) {
    notify(false)
    await flush()
  }
  expect(softwareLoads).toBeGreaterThan(0)

  const beforeRefresh = softwareLoads
  notify(false)
  await flush()
  expect(softwareLoads).toBe(beforeRefresh + 1)
  expect(graphToPrompt).toHaveBeenCalledTimes(1)

  notify(true, 'another-runtime')
  await flush()
  expect(softwareLoads).toBe(beforeRefresh + 1)
  expect(graphToPrompt).toHaveBeenCalledTimes(1)

  notify(true)
  await flush()
  await vi.advanceTimersByTimeAsync(100)
  expect(graphToPrompt).toHaveBeenCalledTimes(2)
})

it.each(['AstroPhotoCollectResult', 'AstroPhotoCollectFolder'])('mounts %s before graph attachment and keeps import receipts on their own canvas', async type => {
  const tabs = [{ path: 'A.json' }, { path: 'B.json' }]
  const workflow = { openWorkflows: tabs, activeWorkflow: tabs[0] }
  const api = new EventTarget()
  const state = { api, ui: { settings: new EventTarget() }, extensionManager: { setting: { get: () => 'en' }, workflow },
    rootGraphOrUndefined: {} }
  const host = state as unknown as Host
  const layout = new Map<string, Definition>([[type, {
    controls: [{ id: 'catalog', kind: 'image-catalog', default: '' }], inputs: ['source'], viewers: [], importSink: true,
  }]])
  const Controls = defineComponent({ props: ['task', 'upstream'], setup: props => () => h('span', props.upstream + ':' + (props.task ?? '')) })
  const restore = bindReceipts(host, id => host.extensionManager.workflow.openWorkflows[id - 1])
  const nodes = tabs.map(tab => {
    const view = { options: {}, onRemove: vi.fn() }
    const element = document.createElement('div')
    document.body.append(element)
    const raw = {
      id: '1', type, graph: null as LGraphNode['graph'], size: [280, 150], widgets: [{ name: 'catalog', value: '' }],
      getInputNode: () => {
        if (!raw.graph) throw new Error('NullGraphError')
        return { title: tab.path }
      },
      addDOMWidget: (_name: string, _type: string, content: HTMLElement) => { element.append(content); return view },
      computeSize: () => [280, 150], setSize: vi.fn(),
    }
    const node = raw as unknown as LGraphNode
    createViewWidget(node, viewName)
    mountNode(NodeView, host, node, async () => 1, layout, read, () => ({
      component: Controls, props: {}, names: async () => [],
    }))
    const graph = { id: tab.path, isRootGraph: true, getNodeById: () => node }
    raw.graph = graph as unknown as NonNullable<LGraphNode['graph']>
    node.onAdded?.(raw.graph)
    return { element, graph, view }
  })
  workflow.activeWorkflow = tabs[1]
  state.rootGraphOrUndefined = nodes[1].graph
  api.dispatchEvent(new CustomEvent('executed', {
    detail: { node: '1', output: { astrophoto_import_task: [{ id: 42, canvas_id: 1, node_id: '1' }] } },
  }))
  api.dispatchEvent(new Event('execution_success'))
  await nextTick()
  expect(nodes[1].element.textContent).toBe('B.json:')
  workflow.activeWorkflow = tabs[0]
  state.rootGraphOrUndefined = nodes[0].graph
  restore()
  await nextTick()
  expect(nodes[0].element.textContent).toBe('A.json:42')
  nodes.forEach(({ view }) => view.onRemove())
})

it('groups slider writes in one history change and re-reads restored native values', async () => {
  vi.useFakeTimers()
  const { add, graph, host, nodes } = mountFixture()
  const { field, node, view } = add(1, [])
  const actions = parameterActions(node, [{ field: definitions.get('Source')!.controls[0], widget: node.widgets![0] }], () => false)
  actions.beginSlider()
  actions.write('factor', 3)
  actions.write('factor', 4)
  expect(field.value).toBe(4)
  expect(graph.afterChange).not.toHaveBeenCalled()
  actions.endSlider()
  expect(graph.beforeChange).toHaveBeenCalledOnce()
  expect(graph.afterChange).toHaveBeenCalledOnce()
  actions.reset(['other'])
  expect(field.value).toBe(4)
  actions.reset(['factor'])
  expect(field.value).toBe(2)
  Object.assign(graph, { nodes: [...nodes.values()] })
  for (const value of [4, 2]) {
    field.value = value
    restoreViews(host)
    await vi.advanceTimersByTimeAsync(25)
    await nextTick()
    expect(document.querySelector<HTMLButtonElement>('.reset-parameters')!.disabled).toBe(value === 2)
  }
  view.onRemove()
})
