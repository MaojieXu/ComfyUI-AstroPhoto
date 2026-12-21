import { catalogSource } from '@/host/nodeCatalog'
import { afterEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createApiClient } from '@/api/client'
import '@/styles/index.css'
import { mountSidebar } from './mountSidebar'
import { RuntimeEventApi } from '../../../tests/support/runtimeFixtures'

let dispose: (() => void) | undefined
afterEach(() => {
  dispose?.()
  dispose = undefined
})

function render(width: number, locale: string, capabilities: Record<string, { available: boolean }> = { equipment: { available: true } }) {
  const panel = document.createElement('aside')
  // Standalone Vitest does not load ComfyUI's utility stylesheet.
  const utilities = document.createElement('style')
  utilities.textContent = '.z-overlay{z-index:1700}.size-8{height:2rem;width:2rem}.h-6{height:1.5rem}.h-8{height:2rem}.h-10{height:2.5rem}aside *{box-sizing:border-box}'
  panel.append(utilities)
  panel.style.cssText = 'width: ' + width + 'px; height: 580px;'
  document.body.append(panel)
  const requests: string[] = []
  const events = new RuntimeEventApi()
  const headers: Headers[] = []
  const client = createApiClient(async (route, init) => {
    headers.push(new Headers(init.headers))
    requests.push(route)
    if (route.includes('/software')) return Response.json({
      revision: init.method === 'PUT' ? 1 : 0,
      items: [{ id: 'demo', enabled: init.method !== 'PUT', node_ids: ['node-18'],
        name: { en: 'Test Bundle', zh: 'Test' }, description: { en: 'Sample', zh: 'Sample' },
        groups: [{ name: { en: 'Tools', zh: 'Tools' }, count: 1 }] }],
    })
    if (route.endsWith('/mcp')) return Response.json({
      status: 'running', url: 'http://127.0.0.1:8765/mcp', error: null,
      recent_clients: [], transport: 'streamable_http',
    })
    if (route.endsWith('/status')) return Response.json({
      runtime_id: 'runtime', mcp: { status: 'running' }, status: 'ready',
      storage: { status: 'ready', instance_id: 'library' }, capabilities,
    })
    if (route.split('?')[0].endsWith('/projects')) return Response.json({
      items: [{ id: 1, name: 'M31', notes: null, row_version: 1, asset_count: 0,
        created_at_utc: '2026-12-19T00:00:00.000000Z', updated_at_utc: '2026-12-19T00:00:00.000000Z' }],
      total: 1, next_cursor: null,
    })
    return Response.json({ items: [], total: 0, next_cursor: null })
  })
  const load = vi.fn(async () => Array.from({ length: 50 }, (_, i) => ({
    id: 'node-' + i, title: 'Node ' + i, aliases: ['item' + i], categories: ['Tools'],
  })))
  const destroy = mountSidebar(panel, {
    events, settings: new EventTarget(), getLocale: () => locale, client, confirm: async () => true, catalog: catalogSource(load),
  })
  dispose = () => { destroy(); panel.remove() }
  return { panel, requests, load, headers, events }
}

it('keeps missing storage capabilities idle and binds MCP to the runtime only', async () => {
  const { requests, headers, events } = render(360, 'en', {})
  await page.getByRole('tab', { name: 'Gear' }).click()
  await expect.element(page.getByText('This feature is not available yet.')).toBeVisible()
  await page.getByRole('button', { name: 'Connect AI' }).click()
  const address = page.getByText('http://127.0.0.1:8765/mcp')
  await expect.element(address).toBeVisible()
  expect(getComputedStyle(document.querySelector('.astrophoto-mcp-popover')!).scrollbarWidth).toBe('thin')
  expect(requests).toEqual(['/astrophoto/v1/status', '/astrophoto/v1/mcp'])
  expect(headers[1].get('X-AstroPhoto-Runtime-ID')).toBe('runtime')
  expect(headers[1].has('X-AstroPhoto-Instance-ID')).toBe(false)
  events.dispatchEvent(new Event('reconnecting'))
  await expect.element(page.getByText('Disconnected. Data will reload when the connection returns.').last()).toBeVisible()
  expect(address.elements()).toHaveLength(0)
  expect(page.getByRole('button', { name: 'Check again' }).elements()).toHaveLength(0)
  events.dispatchEvent(new Event('reconnected'))
  await expect.element(address).toBeVisible()
  expect(requests).toEqual(['/astrophoto/v1/status', '/astrophoto/v1/mcp', '/astrophoto/v1/status', '/astrophoto/v1/mcp'])
})

it.each([220, 320, 480])('preserves navigation, toolbar sizing and scrolling at %ipx', async width => {
  for (const locale of ['zh', 'en']) {
    const { panel, requests, load } = render(width, locale, {
      equipment: { available: true }, projects: { available: true }, assets: { available: true },
      asset_statistics: { available: true },
    })
    const tabs = panel.querySelectorAll<HTMLButtonElement>('[role="tab"]')
    expect(tabs).toHaveLength(4)
    await expect.poll(() => panel.querySelectorAll('[role="treeitem"]').length).toBeGreaterThan(0)
    await page.getByText('Tools', { exact: true }).click()
    await expect.poll(() => panel.querySelectorAll('[role="treeitem"]').length).toBeGreaterThan(1)
    expect(load).toHaveBeenCalledOnce()
    expect(requests.filter(route => route.endsWith('/status'))).toHaveLength(1)
    const nodePanel = panel.querySelector<HTMLElement>('#tabpanel-nodes')!
    expect(getComputedStyle(nodePanel).scrollbarWidth).toBe('thin')
    expect(getComputedStyle(document.body).scrollbarWidth).toBe('auto')
    const header = panel.querySelector('h2')!
    const footer = panel.querySelector('footer')!
    const sidebar = panel.querySelector<HTMLElement>('.ap-sidebar')!
    expect(sidebar.scrollWidth).toBe(sidebar.clientWidth)
    const top = header.getBoundingClientRect().top
    const bottom = footer.getBoundingClientRect().bottom
    const toolbar = nodePanel.querySelector('.ap-toolbar')!
    const toolbarTop = toolbar.getBoundingClientRect().top
    const nodeSearch = toolbar.querySelector('input')!.parentElement!.getBoundingClientRect()
    const nodeLeft = nodePanel.getBoundingClientRect().left
    const nodeFolder = nodePanel.querySelector('[role="treeitem"]')!.getBoundingClientRect()
    nodePanel.scrollTop = 180
    expect(nodePanel.scrollTop).toBeGreaterThan(0)
    expect(toolbar.getBoundingClientRect().top).toBeCloseTo(toolbarTop)
    for (const tab of tabs) {
      await page.elementLocator(tab).click()
      const target = panel.querySelector<HTMLElement>('#' + tab.getAttribute('aria-controls'))!
      await expect.element(page.elementLocator(target)).toBeVisible()
      expect(panel.querySelectorAll('[role="tab"][aria-selected="true"]')).toHaveLength(1)
      expect([...tabs].filter(el => el.getAttribute('aria-selected') === 'true')).toEqual([tab])
      expect([...panel.querySelectorAll('[role="tabpanel"]')].filter(el => el.checkVisibility())).toEqual([target])
      expect(target.scrollWidth, target.id).toBe(target.clientWidth)
      expect(header.getBoundingClientRect().top).toBe(top)
      expect(footer.getBoundingClientRect().bottom).toBeCloseTo(bottom)
      if (target.id === 'tabpanel-projects') {
        const search = target.querySelector('input')!.parentElement!.getBoundingClientRect()
        const projectLeft = target.getBoundingClientRect().left
        expect(search.left - projectLeft).toBeCloseTo(nodeSearch.left - nodeLeft)
        expect(search.height).toBeCloseTo(nodeSearch.height)
        await expect.poll(() => target.querySelector('[role="treeitem"]')?.getBoundingClientRect().left)
          .toBeCloseTo(projectLeft + nodeFolder.left - nodeLeft)
      }
      if (target.id === 'tabpanel-assets' || target.id === 'tabpanel-devices') {
        if (target.id === 'tabpanel-assets') {
          expect(target.querySelector('.views')).toBeNull()
          expect(target.querySelector('.ap-toolbar input')).not.toBeNull()
        }
        const controls = [...target.querySelectorAll('.ap-toolbar button, .ap-toolbar input')].filter(el => el.checkVisibility())
        expect(controls.length).toBe(4)
        for (const control of controls) {
          const surface = control.tagName === 'INPUT' ? control.parentElement! : control
          expect(surface.getBoundingClientRect().height, surface.outerHTML.slice(0, 150)).toBe(32)
        }
      }
    }
    expect(requests.filter(route => route.endsWith('/status'))).toHaveLength(1)
    await page.elementLocator(tabs[0]).click()
    await expect.element(page.elementLocator(nodePanel)).toBeVisible()
    expect(nodePanel.scrollTop).toBeGreaterThan(0)
    expect(load).toHaveBeenCalledOnce()
    dispose?.()
    dispose = undefined
  }
})

it('lets the toolbar scroll away in short panels while keeping the header fixed', async () => {
  const { panel } = render(360, 'en')
  panel.style.height = '360px'
  await page.getByText('Tools', { exact: true }).click()
  const header = panel.querySelector('header')!
  const top = header.getBoundingClientRect().top
  const body = panel.querySelector<HTMLElement>('#tabpanel-nodes')!
  const toolbar = body.querySelector('.ap-toolbar')!
  expect(getComputedStyle(toolbar).position).toBe('static')
  await expect.poll(() => body.scrollHeight).toBeGreaterThan(body.clientHeight)
  body.scrollTop = 90
  expect(body.scrollTop).toBeGreaterThan(0)
  expect(header.getBoundingClientRect().top).toBeCloseTo(top)
})

it('opens software only from settings and restores searches on return', async () => {
  const { requests } = render(420, 'en')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await page.getByPlaceholder('Search nodes…').fill('item18')
  await expect.element(page.getByText('Node 18', { exact: true })).toBeVisible()
  expect(page.getByRole('button', { name: 'Software' }).elements()).toHaveLength(0)
  await button('Settings').click()
  await button('Back').click()
  await expect.element(page.getByPlaceholder('Search nodes…')).toHaveValue('item18')
  await page.getByRole('tab', { name: 'Gear' }).click()
  await page.getByPlaceholder('Search equipment…').fill('ASI')
  await expect.poll(() => requests.at(-1)).toContain('q=ASI')
  await button('Settings').click()
  await page.getByRole('button', { name: /Software/ }).click()
  await page.getByRole('button', { name: /Test Bundle/ }).click()
  await expect.element(page.getByText('Base nodes')).toBeVisible()
  await button('Back').click()
  await page.getByRole('switch', { name: 'Test Bundle' }).click()
  await expect.element(page.getByText(/Disabled · 1/)).toBeVisible()
  expect(requests.at(-1)).toContain('/software/demo/enabled')
  await button('Back').click()
  await button('Back').click()
  await expect.element(page.getByPlaceholder('Search equipment…')).toHaveValue('ASI')
  expect(requests.filter(route => route.endsWith('/status'))).toHaveLength(1)
  await button('Connect AI').click()
  await expect.element(page.getByText('http://127.0.0.1:8765/mcp')).toBeVisible()
  await expect.element(page.getByText('No recent activity')).toBeVisible()
  await button('Show prompt').click()
  expect(document.querySelector('textarea')?.value).toContain('http://127.0.0.1:8765/mcp')
  await button('Refresh').click()
  await expect.element(button('Copy prompt')).toBeVisible()
  await userEvent.keyboard('{Escape}')
  await expect.element(button('Connect AI')).toHaveFocus()
  await expect.element(page.getByPlaceholder('Search equipment…')).toHaveValue('ASI')
})
