import { catalogSource } from '@/host/nodeCatalog'
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createApiClient } from '@/api/client'
import { mountTestSidebar } from '../../../tests/support/mountTestSidebar'
import { bookmarkSetting } from '@/host/nodeBookmarks'
import '@/styles/index.css'

const catalog = [
  { id: 'Z', categories: ['Core'], title: 'Zulu', aliases: [] },
  { id: 'A', categories: ['Core'], title: 'Alpha', aliases: [] },
  { id: 'S', categories: ['Tools', 'Group'], title: 'Sample', aliases: [] },
]
const sortKey = 'AstroPhoto.NodeLibrary.SortBy'
// Leave room beside the 380px sidebar for the host preview.
beforeAll(async () => {
  const { innerWidth, innerHeight } = window
  await page.viewport(952, 974)
  return () => page.viewport(innerWidth, innerHeight)
})
let dispose: (() => void) | undefined
afterEach(() => {
  dispose?.()
  dispose = undefined
  vi.unstubAllGlobals()
})

function setup(extra = 0, catalogItems = catalog, locale = 'en') {
  const oldDirection = localStorage.getItem(sortKey + '.direction')
  const oldOrder = localStorage.getItem(sortKey)
  localStorage.removeItem(sortKey)
  localStorage.removeItem(sortKey + '.direction')
  const panel = document.createElement('aside')
  // Model the host utility layer without bundling ComfyUI's stylesheet.
  const typography = document.createElement('style')
  typography.textContent = `@layer utilities {
    .text-xs { font-size: 0.75rem; line-height: 1rem }
    #tabpanel-nodes .flex { display: flex }
    #tabpanel-nodes .items-center { align-items: center }
    #tabpanel-nodes .overflow-hidden { overflow: hidden }
  }`
  panel.append(typography)
  panel.style.cssText = 'width: 380px; height: 660px;'
  document.body.append(panel)
  const hostSettingEvents = new EventTarget()
  let paths = ['Foreign', 'Folder/', 'Folder/S', 'Folder/Other']
  const extraRows = Array.from({ length: extra }, (_, i) => ({
    id: 'Extra' + i, title: 'Extra ' + i, aliases: [], categories: ['Core'],
  }))
  paths.push(...extraRows.map(node => node.id))
  const set = vi.fn((key: string, next: unknown) => {
    expect(key).toBe(bookmarkSetting)
    paths = next as string[]
  })
  const apiClient = createApiClient(async () => Response.json({ operations: [] }))
  const destroy = mountTestSidebar(panel, {
    hostSettingEvents, getLocale: () => locale, apiClient, confirm: async () => false,
    catalog: catalogSource(async () => [...catalogItems, ...extraRows]), setting: { get: <T,>() => paths as T, set },
  })
  dispose = () => {
    destroy()
    panel.remove()
    if (oldDirection === null) localStorage.removeItem(sortKey + '.direction')
    else localStorage.setItem(sortKey + '.direction', oldDirection)
    if (oldOrder === null) localStorage.removeItem(sortKey)
    else localStorage.setItem(sortKey, oldOrder)
  }
  return { set, panel, setExternalBookmarks(bookmarkPaths: string[]) {
    paths = bookmarkPaths
    hostSettingEvents.dispatchEvent(new CustomEvent(bookmarkSetting + '.change', { detail: { value: bookmarkPaths } }))
  } }
}

it('shows the same definition in the catalog and bookmarks and dismisses it on leave or Escape', async () => {
  const { setExternalBookmarks } = setup()
  setExternalBookmarks(['A'])
  const nodeData = {
    description: 'Inspect the sky.',
    inputs: { value: { type: 'STRING', default: 'Orion' }, secret: { type: 'INT', hidden: true } },
    outputs: [{ name: 'image', type: 'IMAGE' }],
  }
  vi.stubGlobal('app', { widgets: { STRING: vi.fn() } })
  vi.stubGlobal('LiteGraph', { registered_node_types: { A: { nodeData } } })
  const folder = page.getByText('Core', { exact: true })
  await folder.click()
  const tip = page.getByRole('tooltip')
  for (const name of ['All nodes', 'Bookmarked nodes']) {
    await page.getByRole('tree', { name }).getByRole('treeitem', { name: /Alpha/ }).hover()
    await expect.element(tip).toBeVisible()
    const box = tip.element()
    const mini = box.querySelector('.preview-card')!.getBoundingClientRect()
    expect(box.getBoundingClientRect().width).toBe(200)
    expect(mini.width).toBe(175)
    expect(box.querySelector('h3')!.getBoundingClientRect().top - mini.bottom).toBeCloseTo(16, 0)
    expect(getComputedStyle(box.querySelector('h3')!).fontSize).toBe('12px')
    expect(getComputedStyle(box.querySelector('p')!).fontSize).toBe('10px')
    expect(getComputedStyle(box.querySelector('.spec')!).justifyContent).toBe('space-between')
    for (const text of ['Inspect the sky.', 'Orion', 'Inputs', 'STRING', 'Outputs', 'IMAGE'])
      await expect.element(tip.getByText(text, { exact: true })).toBeVisible()
    expect(tip.element().textContent).not.toContain('secret')
    await expect.element(tip).toHaveStyle({ pointerEvents: 'none' })
    await folder.hover()
    await expect.element(tip).not.toBeInTheDocument()
  }
  await page.getByRole('tree', { name: 'All nodes' }).getByRole('treeitem', { name: /Alpha/ }).hover()
  await userEvent.keyboard('{Escape}')
  await expect.element(tip).not.toBeInTheDocument()
})

it('localizes the hover description and fields using the host node translations', async () => {
  setup(0, [{ id: 'AstroPhotoFileSource', title: 'Image Source', categories: [], aliases: [] }], 'zh')
  const nodeData = { inputs: { source: { type: 'STRING' } }, outputs: ['IMAGE_PATH'] }
  vi.stubGlobal('LiteGraph', { registered_node_types: { AstroPhotoFileSource: { nodeData } } })
  await page.getByRole('treeitem', { name: /图像来源/ }).hover()
  const tip = page.getByRole('tooltip')
  await expect.element(tip).toBeVisible()
  expect(tip.element().querySelector('p')?.textContent).toBe('从素材库选择一张图像或序列中的一帧。')
  expect(tip.element().querySelector('.spec span')?.textContent).toBe('source')
  await expect.element(tip.getByRole('heading', { name: '输入' })).toBeVisible()
  await expect.element(tip.getByRole('heading', { name: '输出' })).toBeVisible()
})

it('floats a half-size schema preview without creating a node and removes it on cancellation', async () => {
  setup()
  const createNode = vi.fn()
  const nodeData = {
    inputs: {
      image: { type: 'IMAGE' }, value: { type: 'STRING', default: 'Sky' },
      hidden: { type: 'STRING', advanced: true }, mode: { type: 'COMBO', options: ['Fast', 'Full'] },
    },
    outputs: [{ name: 'MASK' }],
  }
  vi.stubGlobal('app', {
    isGraphReady: true, canvas: { graph: {}, state: {}, canvas: document.createElement('canvas') },
    widgets: { STRING: vi.fn(), COMBO: vi.fn() },
  })
  vi.stubGlobal('LiteGraph', { createNode, registered_node_types: { A: { nodeData } } })
  await page.getByText('Core', { exact: true }).click()
  const row = page.getByRole('treeitem', { name: /Alpha/ }).element()
  const dataTransfer = new DataTransfer()
  const hideImage = vi.spyOn(dataTransfer, 'setDragImage')
  const start = () => row.dispatchEvent(new DragEvent('dragstart', { bubbles: true, dataTransfer, clientX: 70, clientY: 110 }))
  const preview = () => document.querySelector<HTMLElement>('.astrophoto-node-drag-preview')
  await userEvent.hover(row)
  await expect.element(page.getByRole('tooltip')).toBeVisible()
  start()
  await expect.element(page.getByRole('tooltip')).not.toBeInTheDocument()
  await expect.poll(() => preview()?.textContent).toBe('AlphaimageMASKvalueSkymodeFast')
  expect(hideImage).toHaveBeenCalledOnce()
  expect(dataTransfer.getData('application/x-comfy-node')).toBe('A')
  const card = preview()!.firstElementChild!
  expect(card.getBoundingClientRect().width).toBe(175)
  expect(getComputedStyle(card).opacity).toBe('0.8')
  expect(getComputedStyle(preview()!).pointerEvents).toBe('none')
  expect(preview()!.getBoundingClientRect()).toMatchObject({ x: 82, y: 122 })
  for (const x of [90, 200, 240]) {
    row.dispatchEvent(new DragEvent('dragover', { bubbles: true, clientX: x, clientY: 130 }))
  }
  await expect.poll(() => preview()?.getBoundingClientRect().x).toBe(252)
  expect(preview()!.getBoundingClientRect().y).toBe(142)
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
  await expect.poll(preview).toBeNull()
  start()
  await expect.poll(preview).not.toBeNull()
  row.dispatchEvent(new DragEvent('dragend', { bubbles: true }))
  await expect.poll(preview).toBeNull()
  expect(createNode).not.toHaveBeenCalled()
})

it('drags catalog and bookmark leaves onto the current canvas exactly once per drop', async () => {
  const { panel, setExternalBookmarks } = setup()
  const canvas = document.createElement('canvas')
  canvas.tabIndex = 0
  canvas.style.cssText = 'position:fixed;right:0;top:0;width:130px;height:180px;'
  panel.append(canvas)
  const graph = { add: vi.fn() }
  const changeTracker = { captureCanvasState: vi.fn() }
  const extensionManager = { workflow: { activeWorkflow: { changeTracker } } }
  const node = { id: 42 }
  const createNode = vi.fn(() => node)
  const selectItems = vi.fn()
  const convertEventToCanvasOffset = vi.fn(() => [25, 70])
  vi.stubGlobal('app', { isGraphReady: true, extensionManager, canvas: { canvas, graph, state: {}, selectItems, convertEventToCanvasOffset } })
  vi.stubGlobal('LiteGraph', { createNode })
  const folder = page.getByRole('treeitem', { name: 'Core', exact: true })
  await expect.element(folder).not.toHaveAttribute('draggable')
  await folder.click()
  const row = page.getByRole('treeitem', { name: /Alpha/ })
  await expect.element(row).toHaveAttribute('draggable', 'true')
  await userEvent.dragAndDrop(row, folder)
  expect(createNode).not.toHaveBeenCalled()
  await userEvent.dragAndDrop(row, canvas)
  expect(document.querySelector('.astrophoto-node-drag-preview')).toBeNull()
  expect(createNode).toHaveBeenCalledExactlyOnceWith('A', 'Alpha', { pos: [25, 70] })
  expect(graph.add).toHaveBeenCalledExactlyOnceWith(node)
  expect(selectItems).toHaveBeenCalledExactlyOnceWith([node])
  expect(document.activeElement).toBe(canvas)
  setExternalBookmarks(['A'])
  const saved = page.getByRole('tree', { name: 'Bookmarked nodes' }).getByText('Alpha')
  await expect.element(saved).toBeVisible()
  await userEvent.dragAndDrop(saved, canvas)
  expect(graph.add).toHaveBeenCalledTimes(2)
  expect(changeTracker.captureCanvasState).toHaveBeenCalledTimes(2)
})

it('allows dragging the same nested leaf again when the canvas becomes editable', async () => {
  const { panel } = setup()
  const canvas = panel.appendChild(document.createElement('canvas'))
  canvas.style.cssText = 'position:fixed;right:0;top:0;width:130px;height:180px'
  const graph = { add: vi.fn() }
  const host = {
    isGraphReady: false, extensionManager: { workflow: {} },
    canvas: { canvas, graph, state: { readOnly: false }, selectOnly: false,
      selectItems: vi.fn(), convertEventToCanvasOffset: () => [0, 0] },
  }
  const createNode = vi.fn(() => ({}))
  vi.stubGlobal('app', host)
  vi.stubGlobal('LiteGraph', { createNode })
  await page.getByText('Tools', { exact: true }).click()
  await page.getByText('Group', { exact: true }).click()
  const label = page.getByRole('tree', { name: 'All nodes' }).getByText('Sample', { exact: true })
  await userEvent.dragAndDrop(label, canvas)
  host.isGraphReady = true
  host.canvas.state.readOnly = true
  await userEvent.dragAndDrop(label, canvas)
  host.canvas.state.readOnly = false
  host.canvas.selectOnly = true
  await userEvent.dragAndDrop(label, canvas)
  expect(createNode).not.toHaveBeenCalled()
  host.canvas.selectOnly = false
  await userEvent.dragAndDrop(label, canvas)
  expect(createNode).toHaveBeenCalledExactlyOnceWith('S', 'Sample', { pos: [0, 0] })
  expect(graph.add).toHaveBeenCalledOnce()
})

it('rejects host panels over the canvas but allows the Vue node layer', async () => {
  const { panel } = setup()
  const container = panel.appendChild(document.createElement('div'))
  container.id = 'graph-canvas-container'
  container.style.cssText = 'position:fixed;right:0;top:0;width:130px;height:180px'
  const canvas = container.appendChild(document.createElement('canvas'))
  canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%'
  const overlay = container.appendChild(document.createElement('div'))
  overlay.style.cssText = 'position:absolute;inset:0'
  const graph = { add: vi.fn() }
  const createNode = vi.fn(() => ({}))
  const captureCanvasState = vi.fn()
  vi.stubGlobal('app', {
    isGraphReady: true, extensionManager: { workflow: { activeWorkflow: { changeTracker: { captureCanvasState } } } },
    canvas: { canvas, graph, state: {}, selectItems: vi.fn(), convertEventToCanvasOffset: () => [0, 0] },
  })
  vi.stubGlobal('LiteGraph', { createNode })
  await page.getByText('Core', { exact: true }).click()
  const row = page.getByRole('treeitem', { name: /Alpha/ })
  for (const id of ['bottom-panel', 'graph-canvas-panel']) {
    overlay.id = id
    await userEvent.dragAndDrop(row, overlay)
    expect(createNode).not.toHaveBeenCalled()
    expect(captureCanvasState).not.toHaveBeenCalled()
  }
  overlay.id = ''
  overlay.dataset.testid = 'transform-pane'
  const target = overlay.appendChild(document.createElement('div'))
  target.className = 'lg-node'
  target.style.height = '100%'
  await userEvent.dragAndDrop(row, target)
  expect(graph.add).toHaveBeenCalledOnce()
  expect(captureCanvasState).toHaveBeenCalledOnce()
})

it('bookmarks a node and reflects external changes in the favorites panel', async () => {
  const { set, setExternalBookmarks, panel } = setup()
  await page.getByText('Core', { exact: true }).click()
  const row = page.getByRole('treeitem', { name: /Alpha/ })
  const bookmark = row.getByRole('button', { name: 'Bookmark node' })
  ;(row.element() as HTMLElement).focus()
  await userEvent.keyboard('{Tab}')
  await expect.element(bookmark).toHaveFocus()
  await expect.element(bookmark).toHaveStyle({ opacity: '1' })
  await row.hover()
  await row.getByRole('button', { name: 'Bookmark node' }).click()
  await expect.poll(() => page.getByRole('treeitem', { name: /Alpha/ }).elements().length).toBe(2)
  await page.getByRole('treeitem', { name: /Zulu/ }).click({ button: 'right' })
  await expect.element(page.getByRole('menu').getByText('Bookmark node')).toBeVisible()
  await userEvent.keyboard('{Escape}')
  setExternalBookmarks(['Foreign'])
  await expect.element(page.getByText('No bookmarks')).toBeVisible()
  const heading = panel.querySelector('#tabpanel-nodes h3')!
  const empty = page.getByText('No bookmarks').element()
  const readTypography = (el: Element) => [getComputedStyle(el).fontSize, getComputedStyle(el).lineHeight]
  expect(readTypography(heading)).toEqual(readTypography(empty))
  expect(readTypography(heading)).toEqual(['12px', '16px'])
  expect(readTypography(panel.querySelector('h2')!)).toEqual(['16px', '24px'])
  expect(set).toHaveBeenCalledOnce()
})

it('only opens the context menu for a leaf in the current tree', async () => {
  const { set } = setup()
  const all = page.getByRole('tree', { name: 'All nodes', exact: true })
  await expect.element(page.getByRole('tree', { name: 'Bookmarked nodes' })).toBeVisible()
  await all.getByText('Core', { exact: true }).click()
  const row = all.getByRole('treeitem', { name: /Alpha/ })
  await row.click({ button: 'right' })
  await expect.element(page.getByRole('menu')).toBeVisible()
  await userEvent.keyboard('{Escape}')
  await expect.element(page.getByRole('menu')).not.toBeInTheDocument()
  // Target the tree padding, not an arbitrary virtualized row.
  const blank = new MouseEvent('contextmenu', { bubbles: true, cancelable: true })
  all.element().dispatchEvent(blank)
  expect(blank.defaultPrevented).toBe(true)
  await all.getByText('Core', { exact: true }).click({ button: 'right' })
  expect(page.getByRole('menu').elements()).toHaveLength(0)
  expect(set).not.toHaveBeenCalled()
})

it('opens the source and order menus and updates the expanded tree', async () => {
  const { panel } = setup()
  const getButton = (name: string) => page.getByRole('button', { name, exact: true })
  const readTreeLabels = () => [...panel.querySelectorAll('[role="treeitem"] .truncate')].map(el => el.textContent?.trim())
  await expect.poll(readTreeLabels).toEqual(['Folder', 'Core', 'Tools'])
  await page.getByText('Core', { exact: true }).click()
  await expect.poll(readTreeLabels).toEqual(['Folder', 'Core', 'Zulu', 'Alpha', 'Tools'])
  await getButton('Filter').click()
  await page.getByRole('menu').getByText('Core').click()
  await expect.poll(readTreeLabels).toEqual(['Core', 'Zulu', 'Alpha'])
  await userEvent.keyboard('{Escape}')
  await getButton('Sort').click()
  await page.getByText('Name', { exact: true }).click()
  await expect.poll(readTreeLabels).toEqual(['Core', 'Alpha', 'Zulu'])
  await userEvent.keyboard('{Escape}')
  await getButton('Sort').click()
  await page.getByText('Original order').click()
  await expect.poll(readTreeLabels).toEqual(['Core', 'Zulu', 'Alpha'])
})

it('shares one page scroll between large favorites and catalog windows', async () => {
  const { panel } = setup(500)
  const body = panel.querySelector<HTMLElement>('#tabpanel-nodes')!
  const saved = page.getByRole('tree', { name: 'Bookmarked nodes' })
  const all = page.getByRole('tree', { name: 'All nodes' })
  await expect.element(saved.getByText('Extra 0', { exact: true })).toBeVisible()
  body.scrollTop = body.scrollHeight
  await expect.element(saved.getByText('Extra 499', { exact: true })).toBeVisible()
  await all.getByText('Core', { exact: true }).click()
  body.scrollTop = body.scrollHeight
  const last = all.getByText('Extra 499', { exact: true })
  await expect.element(last).toBeVisible()
  expect(last.element().getBoundingClientRect().bottom).toBeLessThanOrEqual(body.getBoundingClientRect().bottom)
  expect(body.querySelectorAll('[role="treeitem"]').length).toBeLessThan(100)
  await page.getByRole('tab', { name: 'Assets' }).click()
  await page.getByRole('tab', { name: 'Nodes' }).click()
  await expect.element(last).toBeVisible()
  expect(body.scrollTop).toBeGreaterThan(30000)
  body.scrollTop = 0
  await expect.element(saved.getByText('Extra 0', { exact: true })).toBeVisible()
})

it('omits the source menu when only one category is registered', async () => {
  setup(0, catalog.slice(0, 2))
  await expect.element(page.getByText('Core', { exact: true })).toBeVisible()
  expect(page.getByRole('button', { name: 'Filter' }).query()).toBeNull()
})
