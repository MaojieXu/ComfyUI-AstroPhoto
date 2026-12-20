import { catalogSource } from '@/host/nodeCatalog'
import { afterEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createApiClient } from '@/api/client'
import { mountSidebar } from '../sidebar/mountSidebar'
import { bookmarkSetting } from '@/host/nodeBookmarks'
import '@/styles/index.css'

const catalog = [
  { id: 'Z', categories: ['Core'], title: 'Zulu', aliases: [] },
  { id: 'A', categories: ['Core'], title: 'Alpha', aliases: [] },
  { id: 'S', categories: ['Tools', 'Group'], title: 'Sample', aliases: [] },
]
const sortKey = 'AstroPhoto.NodeLibrary.SortBy'
let dispose: (() => void) | undefined
afterEach(() => {
  dispose?.()
  dispose = undefined
})

function setup(extra = 0, items = catalog) {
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
  const events = new EventTarget()
  let paths = ['Foreign', 'Folder/', 'Folder/S', 'Folder/Other']
  const extraRows = Array.from({ length: extra }, (_, i) => ({
    id: 'Extra' + i, title: 'Extra ' + i, aliases: [], categories: ['Core'],
  }))
  paths.push(...extraRows.map(node => node.id))
  const set = vi.fn((key: string, next: unknown) => {
    expect(key).toBe(bookmarkSetting)
    paths = next as string[]
  })
  const client = createApiClient(async () => Response.json({ operations: [] }))
  const destroy = mountSidebar(panel, {
    settings: events, getLocale: () => 'en', client, confirm: async () => false,
    catalog: catalogSource(async () => [...items, ...extraRows]), setting: { get: <T,>() => paths as T, set },
  })
  dispose = () => {
    destroy()
    panel.remove()
    if (oldDirection === null) localStorage.removeItem(sortKey + '.direction')
    else localStorage.setItem(sortKey + '.direction', oldDirection)
    if (oldOrder === null) localStorage.removeItem(sortKey)
    else localStorage.setItem(sortKey, oldOrder)
  }
  return { set, panel, external(next: string[]) {
    paths = next
    events.dispatchEvent(new CustomEvent(bookmarkSetting + '.change', { detail: { value: next } }))
  } }
}

it('bookmarks a node and reflects external changes in the favorites panel', async () => {
  const { set, external, panel } = setup()
  await page.getByText('Core', { exact: true }).click()
  const row = page.getByRole('treeitem', { name: /Alpha/ })
  const bookmark = row.getByRole('button', { name: 'Bookmark node' })
  ;(row.element() as HTMLElement).focus()
  await userEvent.keyboard('{Tab}')
  await expect.element(bookmark).toHaveFocus()
  await expect.element(bookmark).toHaveStyle({ opacity: '1' })
  await row.hover()
  await row.getByRole('button', { name: 'Bookmark node' }).click()
  await expect.poll(() => page.getByText('Alpha', { exact: true }).elements().length).toBe(2)
  await page.getByRole('treeitem', { name: /Zulu/ }).click({ button: 'right' })
  await expect.element(page.getByRole('menu').getByText('Bookmark node')).toBeVisible()
  await userEvent.keyboard('{Escape}')
  external(['Foreign'])
  await expect.element(page.getByText('No bookmarks')).toBeVisible()
  const heading = panel.querySelector('#tabpanel-nodes h3')!
  const empty = page.getByText('No bookmarks').element()
  const style = (el: Element) => [getComputedStyle(el).fontSize, getComputedStyle(el).lineHeight]
  expect(style(heading)).toEqual(style(empty))
  expect(style(heading)).toEqual(['12px', '16px'])
  expect(style(panel.querySelector('h2')!)).toEqual(['16px', '24px'])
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
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const labels = () => [...panel.querySelectorAll('[role="treeitem"] .truncate')].map(el => el.textContent?.trim())
  await expect.poll(labels).toEqual(['Folder', 'Core', 'Tools'])
  await page.getByText('Core', { exact: true }).click()
  await expect.poll(labels).toEqual(['Folder', 'Core', 'Zulu', 'Alpha', 'Tools'])
  await button('Filter').click()
  await page.getByRole('menu').getByText('Core').click()
  await expect.poll(labels).toEqual(['Core', 'Zulu', 'Alpha'])
  await userEvent.keyboard('{Escape}')
  await button('Sort').click()
  await page.getByText('Name', { exact: true }).click()
  await expect.poll(labels).toEqual(['Core', 'Alpha', 'Zulu'])
  await userEvent.keyboard('{Escape}')
  await button('Sort').click()
  await page.getByText('Original order').click()
  await expect.poll(labels).toEqual(['Core', 'Zulu', 'Alpha'])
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
  await page.getByRole('tab', { name: 'Projects' }).click()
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
